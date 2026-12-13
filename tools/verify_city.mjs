#!/usr/bin/env node
// Visual + behavioural verification for a built Zion city.
//
//   node tools/verify_city.mjs --city out --out .verify-shots [--port 8799]
//                              [--budget 180000] [--only 03,07] [--skip-selftest]
//                              [--shots all|red|none|03,15]
//
// --shots decides which screenshots are taken (default all). Each costs ~5-6 s
// under SwiftShader, about half a full run, so `--shots red` (pictures only for
// what failed) or a list of the states a change touches is the fast form; the
// assertions and the self-test are identical in every mode. The report's
// `timing` block says where the wall time went.
//
// Serves the built city over loopback, drives it with Playwright, writes one
// screenshot per state into --out, and prints a single JSON report on stdout.
//
// This harness is the completion gate for `?selftest=1`: it polls
// `ZION_SELFTEST` on a wall clock until `complete` or --budget expires, so it
// proves `complete:true` + `ok:true` + `total` == derived. A raw
// `--virtual-time-budget --dump-dom` run truncates mid-run by design
// (`complete:false`, `stoppedAt` set) and is only a smoke, never a pass/fail
// gate -- see CLAUDE.md/README.md. Needs Node >= 20 on PATH and Playwright via
// ZION_PLAYWRIGHT (a playwright index.js path or module specifier).
//
// A state is green only when its own assertion passes AND it produced no
// console error. Absence of output is not a verdict here: each state names the
// surface it exercised and the value it read back, so a city that rendered
// nothing cannot pass. Playwright is resolved from the global @playwright/mcp
// install and this harness never writes into node_modules.

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import process from 'node:process';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.bin': 'application/octet-stream',
  '.src': 'text/plain; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.map': 'application/json; charset=utf-8',
};

function arg(name, fallback) {
  const i = process.argv.indexOf('--' + name);
  return i === -1 ? fallback : process.argv[i + 1];
}
const has = (name) => process.argv.includes('--' + name);

const CITY = path.resolve(arg('city', 'out'));
const SHOTS = path.resolve(arg('out', path.join(process.cwd(), '.verify-shots')));
const PORT = Number(arg('port', 8799));
const BUDGET_MS = Number(arg('budget', 180000));
const ONLY = arg('only', '') ? new Set(arg('only').split(',').map((s) => s.trim())) : null;

// Which screenshots to take. Under SwiftShader one capture costs ~5-6 s whatever
// its format, size or clip (it waits on a composited frame, not on encoding), so
// on a full run the pictures were half the wall time. The assertions are the
// verdict either way; this only decides which pictures exist to be looked at.
//   all (default)  every state, plus 00-selftest -- the behaviour before this flag
//   red            only a state (or the self-test) whose assertion failed
//   none           no pictures at all
//   03,07,15       those states (00 = the self-test), plus anything red
const SHOTS_MODE = String(arg('shots', 'all'));
const SHOT_LIST = /^[0-9,\s]+$/.test(SHOTS_MODE) ? new Set(SHOTS_MODE.split(',').map((s) => s.trim()).filter(Boolean)) : null;
if (!SHOT_LIST && !['all', 'red', 'none'].includes(SHOTS_MODE)) {
  process.stderr.write(`--shots must be all, red, none or a list of state numbers like 03,15; got ${SHOTS_MODE}\n`);
  process.exit(2);
}
function wantShot(id, ok) {
  if (SHOTS_MODE === 'all') return true;
  if (SHOTS_MODE === 'none') return false;
  if (!ok) return true;
  return SHOT_LIST ? SHOT_LIST.has(id) : false;
}

async function loadPlaywright() {
  const candidates = [
    process.env.ZION_PLAYWRIGHT,
    'playwright',
  ].filter(Boolean);
  for (const c of candidates) {
    try {
      const mod = await import(c);
      return (mod.default || mod).chromium;
    } catch {
      /* try the next candidate */
    }
  }
  throw new Error('no usable playwright; set ZION_PLAYWRIGHT to a playwright index.js');
}

function serve(root) {
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent((req.url || '/').split('?')[0]);
    const file = path.join(root, url === '/' ? 'index.html' : url);
    if (!file.startsWith(root)) return void res.writeHead(403).end('forbidden');
    fs.readFile(file, (err, buf) => {
      if (err) return void res.writeHead(404, { 'content-type': 'text/plain' }).end('not found');
      res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
      res.end(buf);
    });
  });
  return new Promise((resolve, reject) => {
    server.on('error', reject);
    server.listen(PORT, '127.0.0.1', () => resolve(server));
  });
}

const wait = (page, ms) => page.waitForTimeout(ms);
const text = (page, sel) => page.locator(sel).first().textContent().catch(() => null);
const count = (page, sel) => page.locator(sel).count().catch(() => 0);

// Screenshotting a WebGL canvas goes through CDP and gets slower as the city
// grows, so the default 30s is not a budget but a guess. One place owns it.
const SHOT_TIMEOUT = 90_000;
async function shot(page, name) {
  await page.screenshot({ path: path.join(SHOTS, name + '.png'), timeout: SHOT_TIMEOUT });
}

// A state that hangs is worse than a state that fails. A blocked renderer makes
// `page.keyboard.press` never resolve, so an awaited state with no deadline
// wedges the whole run and reports nothing at all -- indistinguishable from a
// box that is merely slow. Every state gets a deadline and becomes a red with a
// reason, because a red is information and a silent hang is not.
function withDeadline(promise, ms, message) {
  let timer;
  const deadline = new Promise((_resolve, reject) => {
    timer = setTimeout(() => reject(new Error(message)), ms);
  });
  return Promise.race([promise, deadline]).finally(() => clearTimeout(timer));
}

// Pick the first resident building through the viewer's own accessors so the
// interior and inspector states exercise a real building, not a fixture.
const PICK = `(() => {
  const z = window.zion;
  if (!z) return null;
  const resident = z.context.resident || [];
  const b = resident.find((r) => r && r.floors && r.floors.length) || resident[0];
  if (!b) return null;
  return { rel: b.rel, floors: (b.floors || []).length, loc: b.loc, height: b.height };
})()`;

// Each state drives one surface and reads a value back. `expect` is evaluated on
// that value; a false expectation is a red state with the reason attached.
// `cleanup` runs AFTER the screenshot, so a state that opens a panel and then
// dismisses it can still leave that panel in its picture. A state that pressed
// Escape inside `run` produced a screenshot of an empty viewport and quietly
// looked like it had verified nothing.
const STATES = [
  {
    name: '01-city-stands',
    run: async (page) => {
      await wait(page, 2500);
      const p = await page.evaluate(`(() => {
        const z = window.zion;
        if (!z) return { booted: false };
        return {
          booted: true,
          buildings: z.context.resident.length,
          meshGroups: z.scene.children.length,
          districts: z.state.source.manifest.districts.length,
          cityMeshes: z.context.city ? z.context.city.group.children.length : 0,
          mode: z.state.mode,
        };
      })()`);
      return {
        probe: p,
        expect: (v) => v.booted && v.buildings > 0 && v.districts > 0 && v.cityMeshes > 0,
        why: 'the city never built',
      };
    },
  },
  {
    name: '02-legend-rows',
    run: async (page) => {
      const p = await page.evaluate(`(() => {
        const rows = [...document.querySelectorAll('#guide-list .key-row')];
        return {
          rows: rows.length,
          switches: rows.filter((r) => r.dataset.kind).length,
          always: rows.filter((r) => !r.dataset.kind).length,
          counted: rows.filter((r) => r.querySelector('.g-count[data-query]')).length,
          sample: rows.slice(0, 3).map((r) => r.dataset.legend || r.textContent.trim().slice(0, 24)),
        };
      })()`);
      return {
        probe: p,
        expect: (v) => v.rows > 30 && v.switches > 20 && v.counted > 20,
        why: 'the City Guide has no switchable, countable legend rows',
      };
    },
  },
  {
    name: '03-legend-switch-drives-geometry',
    run: async (page) => {
      // Read the geometry itself, not the switch's own bookkeeping: a switch that
      // records "hidden" while its mesh stays visible is a switch that lies.
      const p = await page.evaluate(`(async () => {
        const z = window.zion;
        const rows = [...document.querySelectorAll('#guide-list .key-row')]
          .filter((r) => r.dataset.kind === 'mesh' && r.dataset.target);
        const seen = [];
        for (const row of rows) {
          const target = row.dataset.target;
          const mesh = z.context.city.group.getObjectByName(target);
          if (!mesh) continue;
          const sw = row.querySelector('.g-switch');
          const wasOn = !z.state.hiddenLayers.has(row.dataset.legend);
          const before = mesh.visible;
          sw.click();
          await new Promise((r) => setTimeout(r, 1400));
          const off = mesh.visible;
          sw.click();
          await new Promise((r) => setTimeout(r, 1400));
          const back = mesh.visible;
          if (before === off || before !== back) {
            seen.push({ id: row.dataset.legend, target, before, off, back });
          }
        }
        return { candidates: rows.length, togglesThatDidNotMoveGeometry: seen.length, sample: seen.slice(0, 4) };
      })()`);
      // A row whose layer is legitimately empty is a row with no mesh to hide, so
      // a red here means a switch that flips its own flag and leaves the geometry
      // exactly as it was, or that cannot be put back.
      return {
        probe: p,
        expect: (v) => v.candidates > 0 && v.togglesThatDidNotMoveGeometry === 0,
        why: 'a legend switch flipped without hiding the mesh it claims to own, or would not restore it',
      };
    },
  },
  {
    name: '04-lens-switch',
    run: async (page) => {
      const p = await page.evaluate(`(async () => {
        const s = document.getElementById('lens-select');
        const opts = [...s.options].map((o) => o.value);
        const seen = [];
        for (const v of opts) {
          s.value = v;
          s.dispatchEvent(new Event('change', { bubbles: true }));
          await new Promise((r) => setTimeout(r, 250));
          seen.push(v);
        }
        return { lenses: opts.length, applied: seen.length, guideLens: document.getElementById('guide-lens')?.value || null };
      })()`);
      return {
        probe: p,
        expect: (v) => v.lenses >= 10 && v.applied === v.lenses,
        why: 'fewer than ten lenses, or the lens select did not take',
      };
    },
  },
  {
    name: '05-query-language',
    run: async (page) => {
      const p = await page.evaluate(`(async () => {
        const i = document.getElementById('filter-input');
        const run = async (q) => {
          i.value = q;
          i.dispatchEvent(new Event('input', { bubbles: true }));
          await new Promise((r) => setTimeout(r, 900));
          return (document.getElementById('filter-summary')?.textContent || '').trim();
        };
        const words = ['is:hotspot', 'is:debt', 'is:zombie', 'is:codeviolation', 'is:revertheavy',
                       'is:warming', 'loc>200', 'debt>0', 'zone:pain', 'grade:A', 'under:10'];
        const out = {};
        for (const w of words) out[w] = (await run(w)).slice(0, 60);
        await run('');
        return out;
      })()`);
      const matched = Object.values(p).filter((v) => v && v !== '—' && v.length > 0).length;
      return {
        probe: p,
        expect: (v) => Object.keys(v).length === 11 && matched >= 8,
        why: `only ${matched}/11 query words produced a result`,
      };
    },
  },
  {
    name: '06-inspector-building',
    run: async (page) => {
      const p = await page.evaluate(`(async () => {
        const z = window.zion;
        const resident = z.context.resident || [];
        const b = resident.find((r) => r && r.floors && r.floors.length) || resident[0];
        if (!b) return { error: 'no resident building' };
        z.context.inspector.showBuilding(b);
        await new Promise((r) => setTimeout(r, 2500));
        return {
          rel: b.rel,
          title: document.getElementById('inspector-title')?.textContent?.trim() || null,
          path: document.getElementById('inspector-path')?.textContent?.trim() || null,
          sections: document.querySelectorAll('#inspector-metrics .i-section, #inspector-metrics section, #inspector-metrics h3').length,
          text: (document.getElementById('inspector-metrics')?.textContent || '').length,
        };
      })()`);
      return {
        probe: p,
        expect: (v) => !v.error && v.title && v.text > 400,
        why: 'the inspector showed no building, or rendered almost nothing',
      };
    },
    // `showBuilding` (wireInspectorAccessibility) moves focus to
    // #inspector-close on open and `inspector.hide()` restores the opener's
    // focus. State 06 opens the inspector and never closes it, so without
    // this teardown focus sits on a BUTTON when the next state starts --
    // and since #20 a keystroke aimed at a button is the button's, not the
    // camera's, so state 08's P was correctly swallowed. Hiding in cleanup
    // (which runs after the screenshot) restores the pre-state focus; the
    // screenshot and the assertion above are untouched.
    cleanup: async (page) => {
      await page.evaluate(`(() => { window.zion?.context?.inspector?.hide?.(); })()`);
    },
  },
  {
    name: '07-interior',
    run: async (page) => {
      const p = await page.evaluate(`(async () => {
        const z = window.zion;
        const resident = z.context.resident || [];
        const b = resident.find((r) => r && r.floors && r.floors.length) || resident[0];
        if (!b) return { error: 'no resident building' };
        await z.enterInterior(b);
        await new Promise((r) => setTimeout(r, 2500));
        const mode = z.state.mode;
        document.dispatchEvent(new KeyboardEvent('keydown', { code: 'BracketRight', bubbles: true }));
        await new Promise((r) => setTimeout(r, 1200));
        return { mode, rel: b.rel, floor: z.context.interior ? 'present' : 'absent' };
      })()`);
      await page.keyboard.press('Escape');
      await wait(page, 1200);
      return { probe: p, expect: (v) => !v.error && v.mode === 'interior', why: 'the interior never opened' };
    },
    // `enterInterior` calls `showBuilding`, which focuses #inspector-close;
    // the Escape above exits the interior (one layer, #13) but leaves that
    // inspector open with focus still on its close BUTTON, so it leaks into
    // state 08 exactly as state 06 did. Hiding here (after the screenshot)
    // restores the opener's focus via the same wrapper gate as 06. The
    // assertion and picture above are untouched.
    cleanup: async (page) => {
      await page.evaluate(`(() => { window.zion?.context?.inspector?.hide?.(); })()`);
    },
  },
  {
    name: '08-plan-view',
    run: async (page) => {
      const focusBefore = await page.evaluate(
        `(() => { const a = document.activeElement; return a ? a.tagName.toLowerCase() + (a.id ? '#' + a.id : '') : null; })()`,
      );
      await page.keyboard.press('KeyP');
      await wait(page, 2200);
      const p = await page.evaluate(
        `(() => ({ mode: window.zion?.state?.mode, flows: document.querySelectorAll('#scene canvas').length }))()`,
      );
      // Where the keyboard was when P went in: a red here with focus on a
      // control means P was (correctly) eaten by the typing gate, not ignored.
      p.focusBefore = focusBefore;
      return { probe: p, expect: (v) => v.mode === 'top', why: 'P did not enter the plan view' };
    },
  },
  {
    name: '09-minimap',
    run: async (page) => {
      const p = await page.evaluate(`(async () => {
        const c = document.getElementById('minimap-canvas');
        const ctx = c.getContext('2d');
        const d = ctx.getImageData(0, 0, c.width, c.height).data;
        let painted = 0;
        for (let i = 3; i < d.length; i += 4 * 97) if (d[i] > 8) painted++;
        return { w: c.width, h: c.height, painted };
      })()`);
      return { probe: p, expect: (v) => v.w > 0 && v.painted > 0, why: 'the minimap canvas is blank' };
    },
  },
  {
    name: '10-city-hall',
    run: async (page) => {
      await page.keyboard.press('KeyP');
      await wait(page, 800);
      await page.keyboard.press('KeyC');
      await wait(page, 2500);
      const p = await page.evaluate(`(() => ({
        open: !document.getElementById('cityhall')?.hidden,
        text: (document.getElementById('cityhall-body')?.textContent || '').length,
        rows: document.querySelectorAll('#cityhall-body tr, #cityhall-body .hall-row').length,
      }))()`);
      return { probe: p, expect: (v) => v.open && v.text > 300, why: 'City Hall did not open with content' };
    },
    // `CityHall.show()` (#84) moves focus to #cityhall-close on open, and
    // state 10 never closes the hall, so focus sits on a BUTTON when state
    // 11 starts -- and since #20 a keystroke aimed at a button is the
    // button's, not the camera's, so state 11's T was correctly swallowed.
    // Hiding in cleanup (after the screenshot) restores the pre-state
    // focus through the same invoker path. The assertion and picture
    // above are untouched; this is the state-06/07 pattern.
    cleanup: async (page) => {
      await page.evaluate(`(() => { window.zion?.context?.cityHall?.hide?.(); })()`);
    },
  },
  {
    name: '11-tour',
    run: async (page) => {
      await page.keyboard.press('KeyC');
      await wait(page, 500);
      // #84: KeyC above toggled City Hall open and moved focus to its close
      // button, so the KeyT below would be correctly swallowed by the #20
      // typing gate (a keystroke aimed at a BUTTON is the button's). Blur
      // that button first: `document.body.focus()` does not steal focus
      // from a focused button, so this is explicit. The keyboard-is-on-
      // the-city precondition is the same one states 06/07's cleanup
      // establishes for state 08.
      await page.evaluate(`(() => { const a = document.activeElement; if (a && a.blur) a.blur(); })()`);
      await page.keyboard.press('KeyT');
      await wait(page, 6000);
      const p = await page.evaluate(`(() => ({
        running: Boolean(window.zion?.context?.tour?.running),
        label: (document.getElementById('tour-label')?.textContent || '').trim().slice(0, 60),
        caption: (document.getElementById('tour-caption')?.textContent || '').trim().slice(0, 80),
        progress: document.getElementById('tour-progress')?.textContent?.trim() || null,
      }))()`);
      return {
        probe: p,
        expect: (v) => v.running && v.caption.length > 10,
        why: 'the tour did not start, or its caption is empty',
      };
    },
    cleanup: async (page) => {
      await page.keyboard.press('Escape');
      await wait(page, 600);
    },
  },
  {
    name: '12-palette',
    run: async (page) => {
      await page.keyboard.press('Control+KeyK');
      await wait(page, 600);
      await page.keyboard.type('a', { delay: 25 });
      await wait(page, 900);
      const p = await page.evaluate(`(() => ({
        open: !document.getElementById('palette')?.hidden,
        rows: document.querySelectorAll('#palette-results li, #palette-results button').length,
        first: (document.querySelector('#palette-results')?.textContent || '').trim().slice(0, 50),
      }))()`);
      return { probe: p, expect: (v) => v.open && v.rows > 0, why: 'the go-to palette found nothing' };
    },
    cleanup: async (page) => {
      await page.keyboard.press('Escape');
      await wait(page, 400);
    },
  },
  {
    name: '13-history-slider',
    run: async (page) => {
      const p = await page.evaluate(`(async () => {
        const t = document.getElementById('time');
        const before = t.value;
        t.value = String(Math.max(0, Number(t.max) - 1));
        t.dispatchEvent(new Event('input', { bubbles: true }));
        await new Promise((r) => setTimeout(r, 2000));
        return { before, after: t.value, max: t.max, out: (document.getElementById('time-out')?.textContent || '').trim() };
      })()`);
      return { probe: p, expect: (v) => v.max > 0 && v.after !== v.before, why: 'the history slider did not move' };
    },
  },
  {
    name: '14-walk-mode',
    run: async (page) => {
      await page.keyboard.press('KeyV');
      await wait(page, 1500);
      const p = await page.evaluate(`(() => ({ mode: window.zion?.state?.mode, y: window.zion?.camera?.position?.y }))()`);
      await page.keyboard.press('KeyV');
      await wait(page, 600);
      return { probe: p, expect: (v) => v.mode === 'walk' || v.mode === 'fly', why: 'V did not change camera mode' };
    },
  },
  {
    name: '15-narrow-viewport',
    // This state's picture has to be taken at 420 px, inside `run`, before the
    // viewport is restored. The loop used to take a second one afterwards under
    // the same file name, at 1600 px, overwriting the only narrow picture.
    ownShot: true,
    run: async (page) => {
      await page.setViewportSize({ width: 420, height: 780 });
      await wait(page, 2000);
      const p = await page.evaluate(`(() => {
        const hud = document.getElementById('hud');
        const r = hud ? hud.getBoundingClientRect() : null;
        return { w: innerWidth, hudW: r ? Math.round(r.width) : 0, overflowX: document.documentElement.scrollWidth > innerWidth + 2 };
      })()`);
      if (wantShot('15', !p.overflowX)) await shot(page, '15-narrow-viewport');
      await page.setViewportSize({ width: 1600, height: 1000 });
      await wait(page, 800);
      return { probe: p, expect: (v) => !v.overflowX, why: 'the HUD overflows a 420px viewport horizontally' };
    },
  },
];

async function collectSelfTest(page) {
  await page.waitForFunction(
    () => (document.getElementById('selftest')?.textContent || '').includes('ZION_SELFTEST'),
    undefined,
    { timeout: BUDGET_MS },
  );
  const read = () =>
    page.evaluate(() => {
      const t = document.getElementById('selftest')?.textContent || '';
      const i = t.indexOf('ZION_SELFTEST ');
      if (i === -1) return null;
      try {
        return JSON.parse(t.slice(i + 'ZION_SELFTEST '.length));
      } catch {
        return null;
      }
    });
  let data = await read();
  const deadline = Date.now() + BUDGET_MS;
  while (data && !data.complete && Date.now() < deadline) {
    await page.waitForTimeout(2000);
    data = await read();
  }
  return data;
}

const report = {
  city: CITY,
  port: PORT,
  startedAt: new Date().toISOString(),
  viewerBundleStale: null,
  states: [],
  selfTest: null,
  consoleErrors: [],
  pageErrors: [],
  // Wall-clock milliseconds per phase, so a slow run says where its time went
  // instead of only how long it took. Each state also carries its own `ms`
  // (assertion run) and `shotMs` (its screenshot).
  timing: { selfTestMs: null, bootMs: null, statesMs: null, shotsMs: 0, totalMs: null },
  ok: false,
};
const T0 = Date.now();

// `zion.py build` COPIES viewer/ into the city, so this harness serves a
// bundle, not the working tree. Editing a viewer file and re-running without
// rebuilding silently re-verifies the previous bundle -- which has cost agents
// a six-minute run reporting a stale red. So before anything else, say whether
// what we are about to test is what is on disk.
function bundleIsStale(cityDir, repoRoot) {
  const served = path.join(cityDir, "js", "main.js");
  const source = path.join(repoRoot, "viewer", "js", "main.js");
  try {
    return fs.readFileSync(served, "utf-8") !== fs.readFileSync(source, "utf-8");
  } catch {
    return null; // cannot tell; do not claim either way
  }
}

const chromium = await loadPlaywright();
report.viewerBundleStale = bundleIsStale(CITY, path.resolve(path.dirname(new URL(import.meta.url).pathname), '..'));
if (report.viewerBundleStale === true) {
  report.fatal =
    'the city being verified holds an OLD viewer/js/main.js -- `zion.py build` copies viewer/ into the city, ' +
    'so rebuild before trusting any result from this run';
}
const server = await serve(CITY);
fs.mkdirSync(SHOTS, { recursive: true });

const browser = await chromium.launch({
  args: ['--no-sandbox', '--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader'],
});
const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
const page = await context.newPage();

let consoleBuf = [];
page.on('console', (m) => {
  if (m.type() === 'error') consoleBuf.push(m.text().slice(0, 300));
});
page.on('pageerror', (e) => report.pageErrors.push(String(e && e.message ? e.message : e).slice(0, 300)));

const base = `http://127.0.0.1:${PORT}/`;
try {
  if (!has('skip-selftest')) {
    const selfTestStarted = Date.now();
    await page.goto(base + '?selftest=1', { waitUntil: 'load', timeout: 60000 });
    const st = await collectSelfTest(page);
    report.selfTest = st
      ? {
          passed: st.passed,
          total: st.total,
          ok: st.ok,
          complete: st.complete,
          stoppedAt: st.stoppedAt ?? null,
          red: (st.results || []).filter((r) => !r.ok).map((r) => ({ step: r.step, detail: (r.detail || '').slice(0, 160) })),
        }
      : { error: 'ZION_SELFTEST never appeared' };
    if (wantShot('00', Boolean(st && st.ok && st.complete))) await shot(page, '00-selftest');
    report.timing.selfTestMs = Date.now() - selfTestStarted;
    report.consoleErrors = consoleBuf.slice();
    consoleBuf = [];
  }
  const bootStarted = Date.now();
  await page.goto(base, { waitUntil: 'load', timeout: 60000 });
  // The entry point is a top-level `await boot()`, so window.zion appears after
  // the load event. Every state below reads it, so wait for it rather than
  // guessing a settle time. The budget is generous because this is the one
  // place a loaded machine looks like a broken city: SwiftShader rendering plus
  // a concurrent build can push a cold boot past a minute, and a timeout here
  // says nothing about the city at all.
  const BOOT_TIMEOUT = Number(arg('boot-budget', 240000));
  try {
    await page.waitForFunction(() => Boolean(window.zion), undefined, { timeout: BOOT_TIMEOUT });
  } catch (e) {
    throw new Error(
      `the viewer never finished booting (window.zion absent after ${BOOT_TIMEOUT}ms) -- ` +
        `this is a machine-load symptom, not a verdict on the city; re-run when the box is quiet, ` +
        `or raise --boot-budget. page errors so far: ${report.pageErrors.length}`,
    );
  }
  await page.waitForTimeout(3000);
  report.timing.bootMs = Date.now() - bootStarted;

  const statesStarted = Date.now();
  for (const state of STATES) {
    if (ONLY && !ONLY.has(state.name.slice(0, 2))) continue;
    const before = consoleBuf.length;
    const stateStarted = Date.now();
    const entry = { name: state.name, ok: true, why: null, probe: null, shotFailed: null, shotSkipped: false, consoleErrors: [], ms: null, shotMs: null };
    try {
      const { probe, expect, why } = await withDeadline(
        state.run(page),
        Number(arg('state-budget', 120000)),
        `${state.name} did not finish`,
      );
      entry.probe = probe;
      if (!expect(probe)) {
        entry.ok = false;
        entry.why = why;
      }
      const shotStarted = Date.now();
      try {
        // A state that takes its own picture inside `run` (at a viewport it
        // then restores) is not photographed again here.
        if (state.ownShot || !wantShot(state.name.slice(0, 2), entry.ok)) {
          entry.shotSkipped = !state.ownShot;
        } else {
          await shot(page, state.name);
          entry.shotMs = Date.now() - shotStarted;
          report.timing.shotsMs += entry.shotMs;
        }
      } catch (e) {
        // A screenshot that times out is not a verdict about the city. The
        // assertion above already ran and already had its answer; this only
        // means the picture was not taken, usually because the box is busy.
        // Reporting it as a red state conflates "this city is broken" with
        // "this machine was slow", and the first reading of that is wrong.
        entry.shotFailed = String(e && e.message ? e.message : e).split('\n')[0];
      }
    } catch (e) {
      entry.ok = false;
      entry.why = String(e && e.message ? e.message : e).split('\n')[0];
      try {
        if (wantShot(state.name.slice(0, 2), false)) await shot(page, state.name + '-FAILED');
      } catch {
        /* the page may be gone */
      }
    }
    if (state.cleanup) {
      try {
        await state.cleanup(page);
      } catch (e) {
        entry.ok = false;
        entry.why = entry.why || `cleanup: ${String(e && e.message ? e.message : e).split('\n')[0]}`;
      }
    }
    entry.consoleErrors = consoleBuf.slice(before);
    if (entry.consoleErrors.length) {
      entry.ok = false;
      entry.why = entry.why || 'console errors: ' + entry.consoleErrors[0];
    }
    entry.ms = Date.now() - stateStarted;
    report.states.push(entry);
  }
  report.timing.statesMs = Date.now() - statesStarted;
} catch (e) {
  report.fatal = String(e && e.message ? e.message : e);
} finally {
  await browser.close();
  server.close();
}

report.consoleErrors = [...report.consoleErrors, ...consoleBuf];
report.finishedAt = new Date().toISOString();
report.timing.totalMs = Date.now() - T0;
const selfTestOk = has('skip-selftest') ? true : Boolean(report.selfTest && report.selfTest.ok && report.selfTest.complete);
const redStates = report.states.filter((s) => !s.ok);
// A state whose assertion passed but whose screenshot did not is reported
// apart from a red state: it is a fact about the machine, not the city.
const noShot = report.states.filter((s) => s.ok && s.shotFailed);
report.summary = {
  states: report.states.length,
  statesRed: redStates.length,
  red: redStates.map((s) => `${s.name}: ${s.why}`),
  screenshotsMissing: noShot.length,
  screenshotsMissingIn: noShot.map((s) => s.name),
  // Not taken because --shots did not ask for them -- a choice, never a failure.
  shots: SHOTS_MODE,
  screenshotsSkipped: report.states.filter((s) => s.shotSkipped).length,
  selfTest: report.selfTest
    ? `${report.selfTest.passed}/${report.selfTest.total} complete=${report.selfTest.complete} ok=${report.selfTest.ok}`
    : 'skipped',
  selfTestRed: report.selfTest?.red?.length || 0,
  consoleErrors: report.consoleErrors.length,
  pageErrors: report.pageErrors.length,
  timing: report.timing,
};
// A missing screenshot does not make the run red: the assertions are the
// verdict. It is surfaced so nobody reads a green run as "and every picture
// was taken" when it was not.
report.ok =
  !report.fatal && selfTestOk && report.pageErrors.length === 0 && redStates.length === 0;

fs.writeFileSync(path.join(SHOTS, 'verify-report.json'), JSON.stringify(report, null, 2));
process.stdout.write(JSON.stringify(report.summary, null, 2) + '\n');
if (redStates.length) {
  for (const s of redStates) process.stdout.write(`RED ${s.name}: ${s.why}\n  probe: ${JSON.stringify(s.probe).slice(0, 400)}\n`);
}
if (report.selfTest?.red?.length) {
  for (const r of report.selfTest.red) process.stdout.write(`RED selftest ${r.step}: ${r.detail}\n`);
}
process.exit(report.ok ? 0 : 1);
