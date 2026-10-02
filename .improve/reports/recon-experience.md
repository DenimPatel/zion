# Recon — Experience Auditor

**Scope:** the human-facing surface of `zion`: the 3D code-city viewer, `README.md`,
and the `zion.py` CLI. Baseline evidence only. No source file was modified; nothing
was committed or pushed. All artifacts are under `.improve/artifacts/`.

**Date:** 2026-10-02 · **Repo HEAD:** `ca6db55435` · **Python:** 3.9.6 · **Platform:** darwin

---

## 0. Headline

1. **Visual verification was achieved.** Playwright is installable here
   (`pip3 install --user playwright`, browsers already cached under
   `~/Library/Caches/ms-playwright`). **44 baseline screenshots** were captured from
   a real city build served over loopback, at 1280x900, 390x844 and 420x800, with
   console/network/error capture per page. The viewer's own self-test returned
   **153/153, `ok:true`, `complete:true`** under this harness. The visual-verification
   debt that `tools/verify_city.mjs` leaves behind (it needs node) is therefore *not*
   a blocker for later work — a python-only harness is now proven to work.
2. **The app itself is in unusually good shape.** 44 pages captured, **zero console
   errors, zero failed network requests, zero page errors** on every real state. The
   one warning in the whole set is self-inflicted by the self-test's own
   `getImageData` call. The HUD has a real tablist, a blanket focus rule, a working
   900px breakpoint (0px overflow at both 390 and 420), and a real
   `prefers-reduced-motion` blanket. This is not a project that needs rescuing.
3. **The documentation is the weak surface, not the product.** `sample-zion.png`
   shows a UI that **no longer exists**. The README states a prerequisite
   (Python version) that it never states. The legend renders **18 group headings for
   7 groups**. `detail.html` shows the literal string **`NaN`** to a user and gets
   its `<h1>` stuck on `loading…` forever. The CLI prints **raw Python tracebacks**
   for the two most likely newcomer mistakes.
4. **A newcomer's first 5 seconds are not good.** There is no onboarding, the
   default camera does not frame the city, and on a phone the HUD leaves the city
   about 4% of the screen.

---

## 1. Onboarding clarity

### Verdict: **a newcomer cannot get running in 5 minutes from this README, and cannot
### self-orient in the viewer without already understanding the model.**

The README is extremely well written *about the system* and almost silent about
*getting started*. It reads as an essay that happens to end with commands, not as a
quickstart. Specifically:

| # | Friction | Evidence | Cost to a newcomer |
|---|---|---|---|
| **O1** | **No prerequisites section exists.** The words "Python 3" never appear in `README.md`, `CLAUDE.md`, `zion.py` or `.github/workflows/pages-vllm.yml`. The only hint is `Pure standard library. No npm, no node_modules…` (README:42-44), which tells you what is *absent* and never what is *required*. | `grep -n "3\.9\|Python 3"` over `README.md CLAUDE.md zion.py .github/workflows/pages-vllm.yml` → **0 hits** | A reader on Python 3.7 has no way to know the floor. The code uses `list[str] \| None` in a signature (zion.py:738), which is a **3.10+ syntax** in an annotation context — see R1. |
| **O2** | **The fastest path to a city is not stated as the fastest path.** README:20-28 is a flat block of seven commands with no ordering, no indication of which to run first, and no "run this one". The block mixes "text report", "write a city", "serve", "report", "selftest" and two `--compare` examples at equal visual weight. | README:20-28 | The reader cannot tell that `serve` is the one-liner that gets them to a city, nor that `stats` is the safe no-artifacts first step. |
| **O3** | **`serve` does not do what the README says it does.** README:23 says `python3 zion.py serve /path/to/repo # build if needed, serve, open a browser`. `--open` is `action="store_true"` (zion.py:707) and is only honoured at zion.py:433-434, so **no browser opens unless you pass `--open`**, which is not in the README's command list. | README:23 vs zion.py:707, 433 | The single documented "just show me" command ends with the user staring at a terminal and no browser. This is the highest-cost onboarding defect in the project. |
| **O4** | **The 9.5MB of media sits above the tagline.** `sample-zion.gif` (6.6MB) and `sample-zion.png` (2.9MB) are README lines 3 and 5, *above* `**Turn any repository into an explorable 3D city.**` on line 6. On GitHub both render in full, autoplaying, before a single word of prose. | README:3-6 | The first thing on the page is 9.5MB of download. |
| **O5** | **Both demo images are stale — the PNG shows a UI that no longer exists.** See §2, item R2. | README:3, 5 | The first impression is a screenshot of a different application. |
| **O6** | **There is no first-run onboarding in the viewer at all.** No welcome, no hint sequence, no `localStorage` "seen" flag. The only persisted state is the colour lens (`main.js:3446-3457`), the minimap fold (`minimap.js:48-59`) and notes (`notes.js:207`). A user who has never seen the tool gets the same first frame as a user who has. | `grep -n "first-run\|firstRun\|onboard\|welcome" viewer/js/*.js` → **0 hits** | Nothing tells a first-time visitor what a building is, that height = lines, or that they should press a key. |
| **O7** | **The default camera does not frame the city.** On a fresh 1280x900 load the camera sits low and close: sky fills the top ~30%, a single tower is cropped by the top-right corner, and the ground plan is unreadable. Compare `01-default-desktop.png`. The `R` key (`main.js:4910-4918`) *does* frame the whole plan, and that is the view a newcomer needs first. | `01-default-desktop.png`; `main.js:4910-4918` | The first frame communicates "a wall of boxes", not "a map of a repository". |
| **O8** | **The key reference is a wall in the footer, not a discoverable help surface.** 14 `<span>`s of `<kbd>` pairs permanently occupy the bottom of every viewport, including phones. There is no `?`/`H` help overlay and no help button anywhere (audit: `anyHelpButton: []`). | `viewer/index.html:262-277`; audit `anyHelpButton: []` | On a 390x844 phone the key list is ~10 lines of small chips taking a quarter of the screen, while the city is a sliver. |
| **O9** | **`E` is documented twice with two different meanings in the same README table.** README:646 `Q / E → fly down / up` and README:653 `E → enter the building you are facing`. The HUD footer merges them into one chip: `Q down · E up, or enter` (index.html:264). The disambiguation is *only* in the code: `main.js:4952-4955` (`if (state.mode !== 'top') await handleEnter()`). | README:646 & 653; index.html:264; main.js:4952 | A reader following the README cannot predict what `E` does. |
| **O10** | **The README key table is out of sync with the in-app key list.** The table (README:643-664) omits `R` re-frame, `Shift`/`Alt` speed modifiers and `K` tour-pause, all of which are in the footer (`index.html:265, 270, 272`). It also omits the `Esc` behaviour that the footer advertises as `release` but which actually *also* closes City Hall, stops the tour and exits an interior (`main.js:4962-4971`). | README:643-664 vs index.html:262-277 | Two sources of truth, neither generated. `index.html` is hand-written HTML; the README table is hand-written Markdown. |
| **O11** | **The "ignoring the repo you're standing in" behaviour is only explained in prose, and the number is alarming.** The subtitle reads `23272 ignored files hidden` on this repo, with no meaning attached. | `main.js:2521-2529`; `01-default-desktop.png` | A newcomer reads "23272" as a count of things they are missing. |
| **O12** | **On a phone the city is nearly invisible.** At 390x844 the guide occupies ~62% of the height and the footer ~25%, leaving a ~4%-tall sliver of city at the top. The Map pill floats over the guide's content. | `19-mobile-default.png`; `42-narrow-420.png` | The product is a 3D city; on mobile the 3D city gets a letterbox. |

### What a newcomer *does* get, and it is real

- The `orientation brief` is excellent and is the first thing in *Read the city*:
  what the repo appears to be, four entry points each with a reason
  ("reached by the most files" / "the biggest file here"), who to ask with shares,
  and the risks worst-first. (audit: `orientationText`, `01-default-desktop.png`)
- The **"what this city cannot tell you"** card is a genuinely novel honesty device
  and is rendered with 6 concrete signals.
- Hover tooltips name the thing *and* its numbers and *and* what the click will do:
  `City Hall / the repository report card / click, or press C, to open` (22-hover-tooltip.png).
- Colour is a lens with a counted key, and the key's denominator is stated
  ("the buildings **in view** — not the filter, and not the whole repository").
- The query language is complete, generated from the parser's own tables, and
  self-tested for completeness (`filter-help-complete`).
- The filter/lens/history/notes state is all reachable by URL fragment, so a view is
  shareable.

So the model itself is well taught. The problem is that **the first three minutes are
not sequenced**, and the entry point (`serve` + `open`) is broken.

---

## 2. README / docs accuracy problems (claim vs reality)

| id | Location | Claim | Reality | Sev |
|---|---|---|---|---|
| **R1** | README:42-44, and the absence of any version statement | "Pure standard library. No `npm`… no install step." | Never says **which Python**. `grep -n "3\.9\|Python 3" README.md CLAUDE.md zion.py .github/workflows/pages-vllm.yml` → **0 hits**. The floor is real and non-obvious: `zion.py:738` is `def main(argv: list[str] \| None = None) -> int:`, a PEP 604 `X \| None` annotation, which only parses on 3.10+ *unless* the future import is present — and `zion.py:17` **is** `from __future__ import annotations`, so the tree runs on 3.9.6. The floor is therefore "whatever supports the future import plus everything else", i.e. 3.7+, and **nothing says so anywhere**. A reader on 3.6 or on 2.x gets a `SyntaxError` with no explanation. | high |
| **R2** | README:5 `![Zion-city-shot](sample-zion.png)` | "Zion flythrough / Zion-city-shot" — the project's demo image | **The PNG shows a UI that does not exist.** It has a `LEGEND` panel bottom-left and a `KEYS` panel top-right. The current viewer has neither: it has a `CITY GUIDE` panel with a *Read the city / Health / Filter* tablist on the left and a `MAP` minimap bottom-right. The image's footer key list is the *old* one (`Q E down/up · … E enter · T tour · N next stop · C city hall · O orbit city · U unlock · Esc release`) with **no** `[] floor`, no `K pause`, no `P plan`, no `M map`, no `R re-frame`, no `L guide`, no `Ctrl K`. The image's titlebar has **no** *Plan view* / *Copy view link* / *Hide guide* buttons. It predates the entire City Guide redesign. | **high** |
| **R3** | README:3 `![Zion flythrough](sample-zion.gif)` | demo animation | 6.6MB, and by the same evidence **also stale** (the PNG and GIF are the same generation). It autoplays above the tagline. | med |
| **R4** | README:23 | `serve` … "open a browser" | `--open` is opt-in (zion.py:707); default is closed. | **high** |
| **R5** | README:31, 32-34 and CLAUDE.md:30-31 | cache dir is `~/.cache/zion/<slug>-<sha10>` | `zion.py:40-47` computes `digest = hashlib.sha256(os.path.abspath(root))[:10]` — a hash of the **absolute path**, not a git commit. Verified: abspath `/Users/pvrun/Desktop/Denim/git/zion` → `6207b7f708`; `git rev-parse --short=10 HEAD` → `ca6db55435`. So `<sha10>` is a misleading name: two clones at different paths get different cache dirs, and one checkout moving between commits keeps the same dir. | med |
| **R6** | README:167-170 | legend is "grouped as *Size & shape*, *Ground*, *Construction & time*, *People*, *Civic*, *Health* and *Forms*" — 7 groups | The panel renders **18 group headings for those 7 groups**. `city.json`'s `legend` is not group-contiguous, and `renderGuide` (main.js:617-624) emits a heading whenever the group *changes*. Measured sequence: `Size & shape, Ground, Construction & time, People, Civic, Health, Structure, People, Construction & time, Structure, Health, Structure, Construction & time, Structure, People, Health, Structure, Construction & time` — "Structure" appears as a header **7 times**, "Health" 4, "People" 3. | **high** |
| **R7** | README:1429-1433 | "**Six** self-test checks hold this down rather than trusting it:" then lists **eight** — `scene-has-accessible-name`, `scene-description-resolves`, `every-control-has-an-accessible-name`, `focus-rings-visible`, `live-regions-wired`, `hud-has-a-responsive-breakpoint`, `reduced-motion-has-a-blanket-rule`, `panel**s**-sized-by-layout` | Eight, not six. (The eighth name also appears as `panels-sized-by-layout` in the prose.) | low |
| **R8** | README:1440 | "The `15-narrow-viewport` Playwright state is what proves the 420 px claim." | The state exists (`tools/verify_city.mjs:406`) and `verify_city.mjs` does run green, but only with node. **I re-proved the 420px claim without node**: 0px document overflow and 0 clipped panels at 420x800 (`capture-log-3.json` → `narrow-420`). The claim is true; the *only* cited proof requires a dependency the README calls optional. | low |
| **R9** | README:1199, 1203 | "The **reference repositories**, whose numbers are cited throughout this README" — reproduce with `python3 zion.py stats /Users/denimpatel/Desktop/git/HARNESS/macro-harness` and `… /Users/denimpatel/Desktop/git/interactive-courses` | **Hardcoded absolute paths on the maintainer's machine.** Every cited number in the README (`2,562 logical / 3,066 physical`, `155,157 logical / 152,491 physical`, `11.3 MB of source for an 11.8 MB repository`, README:1515-1516 and 1536-1537) is therefore **unreproducible by any reader**, and README:1196 introduces them as the things to reproduce. Combined with README:1523-1525 ("Nothing is committed as a generated demo city… analyzed by path on demand"), the whole numeric spine of the document is unverifiable. | **high** |
| **R10** | README:1220-1222, 1232-1234 | verify with `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"` | macOS-only absolute path, presented as *the* reproduction command. A Linux reader following it verbatim gets "no such file". | med |
| **R11** | README:1303 | `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH"` | A personal nvm path for a specific node patch version, in the README's copy-paste block. Works on exactly one machine. | med |
| **R12** | README:1182 | "The suite is **458 tests across 20 modules** as of this revision, all green." | **Verified true.** `Ran 458 tests`, 20 `tests/test_*.py` modules, green. (One failure appeared in my run and was caused by *my own* `http.server` holding port 8931; with it stopped, `discover -p 'test_cli.py'` → `Ran 14 tests … OK`. No README defect; recorded so the next agent does not chase it.) | none |
| **R13** | README:1225 | "**153 results on a plain city**, every step name distinct and none red" | **Verified true** by my own capture: `ZION_SELFTEST {"passed":153,"total":153,"ok":true,"complete":true,…}`. | none |
| **R14** | CLAUDE.md:23, README:1447 | "Six subcommands: `stats`, `build`, `serve`, `report`, `bench`, `selftest`" | **Verified true** — `zion.py --help` lists exactly those six. | none |
| **R15** | README:31 | `$ZION_CACHE` else `~/.cache/zion/<slug>-<sha10>` | `zion.py:42-44` confirmed (apart from R5's `<sha10>` naming). | none |
| **R16** | README:1130-1147, 1110-1126 | the `--single-file` sizes (`2.1 MB`, `19.2 MB`, `refused at 50k`) and the URL-parameter table | The URL table is complete and accurate — I confirmed unknown params are genuinely inert (`?city=…`, `?max=0` were both ignored with no error, matching README:1113-1114). The single-file sizes are tied to the unreproducible reference repos of R9. | low |
| **R17** | `docs/FEATURE_IMPROVEMENTS.md:1623, 1635, 1699` | three `cd /Users/pvrun/Desktop/Denim/git/zion` | Personal absolute paths in a shipped doc, alongside the 80 shipped-history items a newcomer is most likely to read. | low |
| **R18** | `docs/FEATURES.md:1853` | `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH"` | Same personal path as R11. | low |
| **R19** | README:43-44 | "`three.js` is vendored as a single file so the viewer works with no network at all." | **Verified true.** The built output carries `vendor/three.module.js` and every one of my 44 pages loaded with **zero failed network requests**. | none |
| **R20** | README:8-10 | "Live demo: [the vLLM city](https://denimpatel.github.io/zion/)" | Not verified — requires network. Left unchecked deliberately. | — |

---

## 3. Broken links and missing files

**Markdown link targets: 0 broken of 5 local + 2 external.**

| Link | Target | Status |
|---|---|---|
| README:3 | `sample-zion.gif` | **exists** (6.6 MB) but stale (R3) |
| README:5 | `sample-zion.png` | **exists** (2.9 MB) but stale (R2) |
| README:586 | `docs/FEATURES.md` | exists (2 074 lines) |
| README:590 | `docs/FEATURE_IMPROVEMENTS.md` | exists (1 963 lines) |
| README:594 | `docs/VISUALIZATION_ROADMAP.md` | exists (901 lines) |
| README:8 | `https://denimpatel.github.io/zion/` | unverified (network) |
| README:9 | `https://github.com/vllm-project/vllm` | unverified (network) |

There are **no intra-document anchor links** in README.md at all, so the usual
rotting-`#anchor` class of bug cannot occur here. Every one of the 20+ `file.py` /
`module.js` references in the prose (README:117-119, 1450-1487, 1498-1509) resolves
to a file that exists; I checked the whole `Repository layout` block and all of
`analyzer/`, `viewer/js/`, `viewer/js/parts/`, `vendor/`, `bench/`, `tools/`, `docs/`
and `.github/workflows/`. `bench/results.md` (README:1511) exists.

**Missing files referenced as if they were present: 0.**

**Referenced-but-machine-specific: 6** — R9 (×2 paths), R10 (Chrome path, ×2 in
the same block), R11, R17 (×3), R18. These are the "broken" links in substance: six
documented commands that cannot run on the reader's machine.

**Dead links inside the *shipped product***, which is worse because a user hits them:

| Where | Problem |
|---|---|
| `viewer/detail.html?b=does-not-exist` | renders the literal text **`Building NaN was not found in this city.`** and the `<h1>` stays on **`loading…` forever**. `detail.js:536-537` does `Number(params.get('b'))`, so any non-numeric id becomes `NaN`, and `detail.js:145` interpolates it. `title` is never set on the not-found path. Captured: `38-detail-page-bogus-id.png`. |
| `viewer/detail.html?d=analyzer` | **silently does nothing**: `<h1>` stays `loading…`, body is 47 chars. The README (line 855) advertises `?d=<id>`; only a *numeric* district id works (`?d=3` → "analyzer", 6 203 chars, captured `46-detail-page-district.png`). |
| `viewer/detail.html` (no params) | **correct**: `Nothing selected` + "Open this page from a building or district in the main city view." (README:855's promise holds for the happy path only.) |
| `detail.html` generally | it has **no boot-error handler**, unlike `index.html:295-326`. Any module-graph failure leaves `loading…` on screen with no message at all. |

---

## 4. UI/UX findings in `viewer/`

Ordered by user impact. Every item names the responsible code.

### 4.1 First-run comprehension

| id | Finding | Where |
|---|---|---|
| **U1** | **Legend group headings are duplicated 18 times for 7 groups.** `renderGuide` emits a heading only when `entry.group` differs from the *previous* entry's group, but `city.json`'s legend is not group-contiguous, so a reader scrolling the legend sees "STRUCTURE" as a heading seven separate times. A legend that repeats its own headings reads as a rendering bug, and it makes the list unnavigable — there is no way to jump to "Health" because "Health" is four different places. | `viewer/js/main.js:617-624`; ordering originates in `analyzer/emit.py::LEGEND_SPEC`; observed in `32-legend-row-open.png` |
| **U2** | **The default camera is not a framing camera.** A fresh load shows a low, close, non-legible view with a tower cropped at the top-right and ~30% sky. The `R` key frames the plan correctly; nothing does that for you at load. | `viewer/js/main.js` boot path; `cameras.js` default; `01-default-desktop.png` |
| **U3** | **No onboarding surface of any kind.** No first-run hint, no `?` help, no "press T for a tour" nudge, no seen-flag. The 14-span key wall in the footer is the only instruction surface and it is a static reference, not a sequence. | `viewer/index.html:262-277`; audit `anyHelpButton: []` |
| **U4** | **On mobile the city is letterboxed to ~4% of the height** while the footer key reference takes a quarter of the screen. The single-column breakpoint stacks *everything*, so the panels and the chrome together bury the one thing the product is. | `viewer/css/hud.css:1538-1637`; `19-mobile-default.png`, `42-narrow-420.png` |
| **U5** | **`23272 ignored files hidden`** appears in the titlebar subtitle with no meaning, no tooltip, and no link to `--include-noise`. It reads as a count of missing content. | `viewer/js/main.js:2521-2529` |

### 4.2 Legend and controls

| id | Finding | Where |
|---|---|---|
| **U6** | **The "always" badge is illegible and looks like a dead checkbox.** `.g-badge` is `7.5px` uppercase in `grid-column: 1` of a 4-column row; the word "always" wraps inside a ~14px box and renders as a small pale square. It is a non-interactive `<span>`, so a user who reads it as an unchecked toggle will click it and nothing will happen. Six legend rows ship this way on a plain city. | `viewer/js/main.js:426-431`; `viewer/css/hud.css:315-324`; `32-legend-row-open.png` |
| **U7** | **"off" rows are the least readable text in the panel.** `.key-row.off` sets `color: #64748b`, which is **3.93:1** on `--panel-solid` — below WCAG AA 4.5:1 for body text. The dimmed rows are exactly the ones carrying "not drawn for this repository", i.e. the most important thing to read. | `viewer/css/hud.css:326`; measured 3.93:1 |
| **U8** | **The colour-lens key uses near-identical pale swatches for most languages.** On this city: `markdown 10`, `text 3`, `binary 2`, `notebook 1`, `2 more 2` are all essentially the same off-white. README:700-701 claims "fixed, clearly different colours for the common languages" — true for python/js/css, false for the tail, and the tail is where the legend becomes useless. | `viewer/js/palette.js`; audit `firstRows`/lens key; `32-legend-row-open.png` |
| **U9** | **A legend row's expand/collapse has no persistent affordance.** The `.g-name` button toggles `.g-more` and flips `aria-expanded`, but nothing in the resting row says "clickable" — no chevron, no underline — and the expanded state does not change the row's own appearance. The one hint is the panel-level sentence at index.html:65-66, which is 4 lines above the first row. | `viewer/js/main.js:437-441, 459-461, 746-754` |
| **U10** | **`.g-name` sets `aria-expanded` with no `aria-controls`.** Every legend row's expander points at nothing, so a screen reader announces "collapsed" with no target. Measured: 58 elements with `aria-expanded` and no `aria-controls` (57 `.g-name` rows + `.minimap-toggle`). | `viewer/js/main.js:437-441`; audit `expandedNoControls` |

### 4.3 Layout, labels, panels

| id | Finding | Where |
|---|---|---|
| **U11** | **District name labels are occluded by the HUD panels.** `#map-labels` is `position: fixed; inset: 0; z-index: -1` — the label layer spans the full viewport and is painted *behind* the HUD's stacking context, so a district name positioned under the guide panel is cut in half. Captured: the `viewer` label renders as `ER` with the `F` of the neighbouring marker, clipped exactly at the panel edge. | `viewer/css/hud.css:382-388`; `01-default-desktop.png`, `32-legend-row-open.png` |
| **U12** | **`Escape` does not dismiss the inspector.** The handler closes City Hall, stops the tour, exits an interior and clears the prompt — but an open `#inspector` needs its own × button. Measured: `Escape` pressed with the inspector open left `hidden === false`. | `viewer/js/main.js:4962-4971` vs `main.js:2512`-era inspector close wiring |
| **U13** | **`Escape` also does not close the detail overlay or the vault**, both of which are full-cell panels on narrow viewports with a visible × / Unlock affordance. On a 390px screen the only escape routes are the × buttons. | `viewer/js/main.js:4962-4971`; `viewer/index.html:169, 230-244` |
| **U14** | **The detail overlay does not take focus.** On a real click the viewer moves focus to `#inspector-close` (good, verified), but opening `#detail-overlay` leaves focus on `#inspector-open-detail` — behind the overlay. A keyboard user is left tabbing through the panel they cannot see, on top of a full-cell overlay. No focus trap and no restore-on-close either. | measured: `focus: "inspector-open-detail"` while `open: true`; `24-detail-overlay.png`; wiring at `viewer/index.html:168-178` |
| **U15** | **The `always`/`off` badge and the switch are in the same visual slot** (`grid-column: 1`), so the two most semantically different things in a row — "this has no layer" and "this is on" — are drawn identically. | `viewer/css/hud.css:315-325` |
| **U16** | **`--accent-dim` (#7c5a2a) is used as a 1px control border in two places at 2.99:1**, just under the 3:1 non-text minimum. | `viewer/css/hud.css:726, 770`; measured 2.99:1 |
| **U17** | **The subtitle's "in view" denominator note is 4 lines of prose inside a 340px panel** and sits between the lens key and the first legend row — the densest explanatory text in the UI is placed in the most-read position. | `viewer/index.html:74-76`; `32-legend-row-open.png` |
| **U18** | **The minimap leaves ~25% of its square empty** because the camera is outside the city and the view cone is pinned to the edge. Correct per the design note, but it means the map reads as half-empty on a fresh load, compounding U2. | `viewer/js/minimap.js`; `01-default-desktop.png` |
| **U19** | **`K` is silently overloaded.** Plain `K` pauses the tour; `Ctrl`/`Cmd`+`K` opens the palette; the footer advertises both in different chips. Nothing says the bare key is tour-only, and `K` with no tour running falls through to `default: break` silently. | `viewer/js/main.js:4877, 4923-4925`; `viewer/index.html:270, 274` |
| **U20** | **The tour's own Pause button claims `K` in its `title`** ("Pause the tour (K)") while the footer groups `K pause` with `T tour · N next stop` — two places to keep in step, both hand-written. | `viewer/index.html:183, 270` |

### 4.4 States

| id | Finding | Where |
|---|---|---|
| **U21** | **The boot/loading state is a bare spinner with a fixed sentence and no progress.** No percentage, no district count, no "streaming" indication, no skeleton. On a 50k-file city this is the whole first impression and it says nothing. | `viewer/index.html:293`; `43-boot-loading.png` |
| **U22** | **`index.html` has an excellent boot-error reporter** (inline script, index.html:295-326) that catches import/script/promise failures and shows a red box **and** dismisses the spinner. **`detail.html` has none** — it is 848 bytes with no error handling at all. Asymmetric, and the page with the worse failure mode is the one that got less care. | `viewer/index.html:295-326` vs `viewer/detail.html` (whole file) |
| **U23** | **There is no empty-city state.** I probed `?max=0` and a bad `?city=`; both were ignored as unknown params (correct per README:1113) so I could not reach a zero-building city through the viewer. But nothing in `main.js` or `city.js` distinguishes "0 buildings" from "still loading", so a legitimately empty repository would show an empty ground plane with a full legend of zero counts and no explanation. | `viewer/js/main.js:2524-2529` (subtitle would read `0 buildings · 0 districts`) |
| **U24** | **The unknown-parameter path is safe and silent**, which is the right call, but there is no `?` help URL: a reader who guesses `?help` or `?shortcuts` gets a normal page and no indication they were wrong. | README:1112-1116 |
| **U25** | **`sample-zion.png`'s existence proves a screenshot pipeline once existed** (`tests/capture.py`, CDP-based) — and it is what produced the stale hero image. There is no check that the README's images are current, and no CI workflow runs pytest or the capture at all. | `tests/capture.py`; `.github/workflows/pages-vllm.yml` (single job, pages deploy only) |

### 4.5 Verified-good (so the backlog does not waste effort re-litigating these)

- **Self-test: 153/153, `ok:true`, `complete:true`** — reproduced independently.
- **Zero console errors, zero page errors, zero failed network requests** across all 44 captures, including 390px, 420px, the tour, the plan view, the interior, City Hall, the palette, the detail overlay, all three guide tabs, four filters, four colour lenses and the History slider.
- **Focus is visible everywhere**: the blanket rule at `hud.css:1500-1509` fires; measured `solid 2px rgb(255, 179, 71)` on `#plan-toggle`.
- **No unnamed controls.** The audit found 0 focusable elements without an accessible name and 0 invisible focusables, on both desktop and mobile.
- **No duplicate ids.**
- **The 900px breakpoint holds**: 0px document overflow and 0 clipped panels at 390x844 *and* 420x800.
- **`prefers-reduced-motion` works**: spinner `animation-duration` computes to `1e-06s` under `reduce`, `matchMedia` true.
- **The narrow-viewport `:has()` rule is real**: at ≤900px the guide is `display: none` when the inspector/cityhall/detail/vault is up, so Tab cannot walk a reader through an invisible legend (hud.css:1577-1583).
- **Selection is announced**: `#hud-live` received `"metrics.py, analyzer/metrics.py"` on click, and focus moved to `#inspector-close`.
- **A real tablist**: only the selected tab is in the tab order (`tabindex="-1"`, hud.css:1483-1484).
- **The tour respects reduced motion**: `main.js:4930-4933` holds on the first stop and `N` cuts rather than eases.
- **Unknown URL params are inert**, exactly as documented.

---

## 5. Screenshot inventory

Playwright **worked**. `pip3 install --user playwright` succeeded; `python3 -m playwright install chromium` reported
`Chrome Headless Shell 148.0.7778.96 … downloaded`. Browser already present at
`~/Library/Caches/ms-playwright/chromium-1223`.

**Method.** `python3 zion.py build . -o .improve/artifacts/city` (109 buildings, 20 districts, 7.8 MB, 8.2s) →
`python3 -m http.server 8931 --bind 127.0.0.1` in `.improve/artifacts/` → four Playwright passes driven through the
real UI (real mouse moves and clicks, real key events) with per-page `console` / `requestfailed` / `pageerror` /
`#boot-error` capture. Launch flags: `--enable-unsafe-swiftshader --no-sandbox --use-gl=angle --ignore-gpu-blocklist`.
Scripts: `.improve/artifacts/capture_baseline.py`, `capture_pass2.py`, `capture_pass3.py`, `capture_pass4.py`.
Machine-readable logs: `.improve/artifacts/baseline/capture-log{,-2,-3,-4}.json`.

**All 44 files are under `.improve/artifacts/baseline/` (13 MB).**

| state | file | viewport | console errors | failed requests | page errors |
|---|---|---|---|---|---|
| fresh load, default camera | `01-default-desktop.png` | 1280x900 | 0 | 0 | 0 |
| City guide, *Read the city* | `02-guide-read-tab.png` | 1280x900 | 0 | 0 | 0 |
| Filter tab, `ext:py` | `03-filter-ext-py.png` | 1280x900 | 0 | 0 | 0 |
| Filter tab, `is:hotspot OR is:oversized` | `04-filter-health.png` | 1280x900 | 0 | 0 | 0 |
| colour lens = `health` | `05-lens-health.png` | 1280x900 | 0 | 0 | 0 |
| City guide, *Health* tab | `06-guide-health-tab.png` | 1280x900 | 0 | 0 | 0 |
| go-to palette, typed `inspector` | `07-palette.png` | 1280x900 | 0 | 0 | 0 |
| inspector (synthetic click — **did not open**, see note) | `08-inspector.png` | 1280x900 | 0 | 0 | 0 |
| City Hall (`C`) | `10-city-hall.png` | 1280x900 | 0 | 0 | 0 |
| guided tour, first stop | `11-tour.png` | 1280x900 | 0 | 0 | 0 |
| plan view (`P`) | `12-plan-view.png` | 1280x900 | 0 | 0 | 0 |
| walk mode (`V`) | `13-walk-mode.png` | 1280x900 | 0 | 0 | 0 |
| after `E` (interior not reached this way) | `14-interior-or-not.png` | 1280x900 | 0 | 0 | 0 |
| time slider at 20:30 (dusk) | `15-dusk.png` | 1280x900 | 0 | 0 | 0 |
| guide hidden (`L`) | `16-guide-hidden.png` | 1280x900 | 0 | 0 | 0 |
| `?city=nope.json` (unknown param) | `17-missing-manifest.png` | 1280x900 | 0 | 0 | 0 |
| `detail.html` with no params | `18-detail-page-bare.png` | 1280x900 | 0 | 0 | 0 |
| **mobile fresh load** | `19-mobile-default.png` | 390x844 | 0 | 0 | 0 |
| mobile Filter tab | `20-mobile-filter.png` | 390x844 | 0 | 0 | 0 |
| mobile City Hall | `21-mobile-city-hall.png` | 390x844 | 0 | 0 | 0 |
| hover tooltip on City Hall | `22-hover-tooltip.png` | 1280x900 | 0 | 0 | 0 |
| **inspector after a real click** (`metrics.py`) | `23-inspector-selected.png` | 1280x900 | 0 | 0 | 0 |
| **in-page detail overlay** | `24-detail-overlay.png` | 1280x900 | 0 | 0 | 0 |
| legend row expanded (first attempt, wrong selector) | `27-legend-row-expanded.png` | 1280x900 | 0 | 0 | 0 |
| filter `is:zombie` | `28-filter-zero-matches.png` | 1280x900 | 0 | 0 | 0 |
| filter `loc>1500` | `29-filter-loc.png` | 1280x900 | 0 | 0 | 0 |
| History slider at 35% | `30-history.png` | 1280x900 | 0 | 0 | 0 |
| **legend row expanded** (`Height`) | `32-legend-row-open.png` | 1280x900 | 0 | 0 | 0 |
| **interior, first floor** | `33-interior.png` | 1280x900 | 0 | 0 | 0 |
| **interior, one floor up** (`]`) | `34-interior-floor2.png` | 1280x900 | 0 | 0 | 0 |
| focus ring on a titlebar button | `35-focus-ring.png` | 1280x900 | 0 | 0 | 0 |
| `detail.html?b=0` (standalone page) | `36-detail-page-building.png` | 1280x900 | 0 | 0 | 0 |
| **`detail.html?d=analyzer` — broken** | `37-detail-page-folder.png` | 1280x900 | 0 | 0 | 0 |
| **`detail.html?b=does-not-exist` — shows `NaN`** | `38-detail-page-bogus-id.png` | 1280x900 | 0 | 0 | 0 |
| mobile go-to palette | `39-mobile-palette.png` | 390x844 | 0 | 0 | 0 |
| mobile Health tab | `40-mobile-health-tab.png` | 390x844 | 0 | 0 | 0 |
| mobile tour | `41-mobile-tour.png` | 390x844 | 0 | 0 | 0 |
| **420px — the width README:1424 claims** | `42-narrow-420.png` | 420x800 | 0 | 0 | 0 |
| **boot / loading overlay at ~120 ms** | `43-boot-loading.png` | 1280x900 | 0 | 0 | 0 |
| guide, scrolled to top | `44-guide-top.png` | 1280x900 | 0 | 0 | 0 |
| guide, scrolled 45% into the legend | `45-guide-scrolled.png` | 1280x900 | 0 | 0 | 0 |
| `detail.html?d=3` (numeric district, works) | `46-detail-page-district.png` | 1280x900 | 0 | 0 | 0 |
| `?city=../README.md` (not a manifest; inert) | `47-broken-manifest.png` | 1280x900 | 0 | 0 | 0 |
| `?max=0` (inert) | `48-max-zero.png` | 1280x900 | 0 | 0 | 0 |

**The only console message in the entire set**, on the `?selftest=1` page:

```
[warning] Canvas2D: Multiple readback operations using getImageData are faster with
the willReadFrequently attribute set to true.
```

That is the self-test's own pixel probe at `viewer/js/main.js:5872` — a self-inflicted
warning, not a user-facing one.

**Captures that did not reach their intended state** (recorded so nobody reads them as
evidence of a working feature): `08-inspector.png` and `14-interior-or-not.png` used
synthetic `MouseEvent`s and a bare `E`, which the viewer correctly ignored; the real
states are `23-inspector-selected.png` and `33-interior.png`, driven by
`page.mouse` and by the exposed `window.zion.enterInterior`. `27-legend-row-expanded.png`
used a wrong selector; `32-legend-row-open.png` is the real one.

**Not captured:** encrypted city (`--encrypt`), `--single-file` build opened over
`file://`, `?bench=1`, `?rawkey=`, `?shadows=0`, an interior reached by walking (only by
API), and the 50 000-file synthetic city. These are follow-ups, not gaps in the baseline.

---

## 6. Accessibility observations

**Better than most projects of this kind, and the README's §"Accessibility, and what it
is not" is honest about its own limits.** Measured, not assumed:

**Keyboard**
- Focus is visible everywhere via the blanket rule at `hud.css:1500-1509`; the two
  accent-on-accent exceptions are handled at `:1513-1514`. Measured on `#plan-toggle`:
  `solid 2px rgb(255, 179, 71)`.
- **0 focusable elements without an accessible name**, and **0 focusable elements that
  are invisible**, on both 1280x900 and 390x844. The audit's `unnamed` and
  `invisibleFocusables` sets are both empty.
- The guide is a real `role="tablist"` with roving `tabindex` (`hud.css:1483-1484`) and
  arrow/Home/End handling (`main.js:2447-2450`).
- Selection moves focus into the panel (`#inspector-close`) and announces via
  `#hud-live` (`"metrics.py, analyzer/metrics.py"`). This is the pattern most WebGL
  viewers omit entirely.
- **Gaps:** (a) the detail overlay does not take focus and has no focus trap
  (`24-detail-overlay.png`, U14); (b) `Escape` does not close the inspector, the detail
  overlay or the vault (U12, U13); (c) the canvas has no `tabindex`, so the one thing
  the app is *about* is not a tab stop and a keyboard user can never put the cursor in
  the scene (audit: `canvas.tabindex: null`); (d) the 3D city has no keyboard route to a
  building — the README admits this at line 1435, but `Ctrl+K` is the workaround and it
  is not discoverable from the canvas.

**Screen reader / ARIA**
- The canvas is `role="img"` with a label and `aria-describedby="scene-description city-subtitle"`
  pointing at visually-hidden prose that `main.js` keeps current — so the description
  cannot drift from the numbers on screen. Good, and the self-test enforces it.
- `role="switch"` + `aria-checked` on legend switches (not a div with a pressed state) —
  `main.js:417-424`. Good.
- Live regions: `role="status"`/`aria-live="polite"` on `#filter-summary` (with
  `aria-atomic="true"`, correctly reasoned at `index.html:98-101`), `#tour-caption`,
  `#vault-status`, and one `#hud-live` for everything else. Correctly reasoned, including
  the note at `index.html:281-291` about why the selection needed a *separate* region
  (a live region inside a `hidden` subtree does not announce).
- **Gap:** every legend row's `.g-name` sets `aria-expanded` with **no `aria-controls`**
  (U10). Measured: **58** elements carry `aria-expanded` without `aria-controls` —
  all 57 `.g-name` legend rows plus `.minimap-toggle` (`index.html:198`).
- The `.visually-hidden` implementation is the correct one (`clip-path: inset(50%)` plus
  `overflow: hidden`, not `display: none`) — `hud.css:49-60`, with the reasoning inline.
- Heading order is sane: one `h1` (`#city-name`) and `h2`s for each panel, though the
  guide's own cards render as `h3` with the count glued to the title
  (`"Rising hotspots3"`, `"Hubs3"`) — the count has no separator or `aria` treatment.

**Contrast** (measured against `--panel-solid` `#0b1220`)

| pair | ratio | verdict |
|---|---|---|
| `--ink` `#e8ecf4` | 15.81:1 | pass AAA |
| `--accent` `#ffb347` | 10.51:1 | pass AAA |
| `--ink-dim` `#a8b4c8` | 8.94:1 | pass AAA |
| `.g-badge` `#7c8799` | 5.16:1 | pass AA — but at **7.5px**, which is the real problem (U6) |
| `#64748b` (`.key-row.off`) | **3.93:1** | **fail AA** for body text (U7) |
| `--accent-dim` `#7c5a2a` | **2.99:1** | **fail the 3:1 non-text minimum** where used as a 1px control border (U16) |

`--ink` on `--accent` is **1.5:1**, so any text drawn on an accent fill must not be
`--ink`. The CSS already handles the two known cases (`.chip-dim.active` and
`.g-highlight.active` get a light ring at `hud.css:1513-1514`); the risk is a future
control that does not.

**Responsive / motion**
- One `@media (max-width: 900px)` and one `@media (prefers-reduced-motion: reduce)` —
  README:1423-1427's "two media queries" claim is **accurate**.
- The narrow-viewport rule is the good kind: the guide is removed from the tab order with
  `display: none` (not `opacity`) when another full-cell panel is up, with the reason
  written down at `hud.css:1572-1576`. That is a real accessibility decision, not a
  layout patch.
- Reduced motion is enforced by a blanket `*` rule, deliberately using `0.001ms` rather
  than `none` so `animationend`/`transitionend` still fire — reasoned at `hud.css:1639-1653`.
  Measured: spinner `animation-duration: 1e-06s`. Correct.
- The camera is also gated on `reducedMotion` in JS (`main.js:4930-4933`), not just CSS.
- 0px horizontal overflow and 0 clipped panels at 390x844 and 420x800 — README:1423-1425's
  420px claim **verified without node**.

**Not fixed, and honestly declared** (README:1435-1440): no keyboard equivalent for
flying a camera, no per-building accessible object, no route from a screen-reader query
into the 3D selection. Given the domain that is a defensible position, and the README
says so instead of implying otherwise.

---

## 7. Concrete, independently verifiable UX improvements (backlog seed)

Each is one line, and each is checkable by a named test or by diffing a screenshot.
Numbering is for reference only; **no deduplication against `docs/FEATURES.md` track T6
has been attempted** — that file already holds 133 items across 7 tracks, and T6
("Finding, comparing, teaching, HUD & accessibility", 20 items, Z-293…Z-312) is the
natural home for items 4-20 below. Items 1-3 and 21-24 are documentation/CLI and belong
to T7.

1. Add a **Prerequisites** block to README.md stating the minimum Python version, verified by a test that asserts the string exists and matches the code's real floor.
2. Make `zion.py serve` **open a browser by default** (or amend README:23 to say `--open`); assert with a test that the printed line and the README agree.
3. Move `sample-zion.png` and `sample-zion.gif` **below the tagline**, and add a `docs`-level check that no image in the README is older than the viewer it depicts.
4. Replace `sample-zion.png` and `sample-zion.gif` with captures from the current HUD, generated by a script in the tree so they cannot rot again.
5. Order the README's command block as an explicit **quickstart** (`stats` → `serve` → `report`) with a one-line "if you only read one thing, read this" above it.
6. Give the viewer a **first-run hint** (a dismissible line: "press `T` for a tour · `Ctrl K` to jump to a file") gated on a `localStorage` seen-flag; assert it appears once and not twice.
7. Frame the whole plan as the **default camera** on first load, or hold free-flight for the second load; assert via a `check()` on `camera.position` after boot.
8. Fix the **legend group headings** by bucketing `manifest.legend` by group in `renderGuide` instead of emitting a heading on every change; assert the rendered heading count equals the distinct group count.
9. Replace the `.g-badge` `always`/`off` text with a legible badge (or a dashed, non-interactive switch drawn to look inert) at ≥11px; assert the rendered width of the badge is ≥ its text width.
10. Raise `.key-row.off` text from `#64748b` to a ≥4.5:1 colour; assert the computed ratio in a `check()`.
11. Raise `--accent-dim` to ≥3:1 for its two 1px control borders at `hud.css:726,770`; assert in a `check()`.
12. Add `aria-controls` to every legend row's `.g-name` (and to `.minimap-toggle`); assert 0 `[aria-expanded]` without `[aria-controls]`.
13. Make `Escape` close the inspector, the detail overlay and the vault; assert each of the three is `hidden` after `Escape`.
14. Move focus into `#detail-overlay` on open, trap it while open, and restore it to the opener on close; assert `document.activeElement` is inside the overlay.
15. Clip `#map-labels` to the area between the guide and inspector columns (or raise its z-index below `#hud`) so district names are never cut by a panel; assert no `.map-label` rect intersects a panel rect.
16. Give legend rows a persistent **expand affordance** (a chevron that rotates) and an `aria-controls` target; assert the chevron's `transform` changes on toggle.
17. Differentiate the colour-lens key swatches for low-count languages, or collapse the tail into "12 more languages" with a hover list; assert ≥4:1 perceptual separation between adjacent key chips.
18. Make the **mobile HUD collapsible**: default the footer key list to a `Keys` disclosure and shrink the guide to ~45% height, so the city gets the majority of a 390x844 screen; assert the canvas's visible area at 390x844 exceeds 50% of the viewport height.
19. Add **progress to the loading overlay** (districts streamed / total) instead of a fixed sentence; assert the text changes at least twice on a city with >4 district chunks.
20. Give `detail.html` the same boot-error reporter `index.html` has, and never leave `<h1>` on `loading…`: set the title on every exit path including the not-found path.
21. Stop printing `NaN` — validate `?b=`/`?d=` in `detail.js:536-537` and say `Building id "analyzer" is not a number` instead; assert the rendered body contains no `NaN` for a bad id.
22. Make `detail.html?d=<folder name>` work (or document that ids are numeric only); assert `?d=analyzer` and `?d=3` both render a non-empty body.
23. Wrap the CLI's filesystem boundary so `build`/`stats`/`bench` on a bad path print one actionable line instead of a traceback; assert `NotADirectoryError` never reaches stderr.
24. Add `help=` to the flags that have none — `--port`, `--format`, `-o/--output`, `--files`, `--dir`, and the `bench` positional — and show defaults (`8765`, `md`, `50000`); assert `--help` output contains no bare `PORT`/`FILE`/`DIR` metavar without a description.
25. Resolve the `E` collision in the README's key table (one row, two modes, stated) and generate the table from the same source as the footer chip list, so the two cannot drift.
26. Add the four missing keys to the README's table (`R`, `Shift`, `Alt`, `K`) or state that the table is partial; assert the README table and the footer chip list cover the same key set.
27. Give the tour's `N` key and the bare `K` key a hint when no tour is running, or scope them so they do not silently fall through; assert a visible prompt after pressing `N` with no tour.
28. Change the subtitle's `N ignored files hidden` to a labelled, hoverable phrase that links to `--include-noise`; assert the substring `ignored files hidden` is inside an element with a `title`.
29. Rename the cache-dir suffix from `<slug>-<sha10>` to something honest like `<slug>-<path10>` in README:31 and CLAUDE.md:30-31, and document that the digest is of the absolute path, not HEAD.
30. Replace the six machine-specific commands in README/CLAUDE.md/docs (`/Users/denimpatel/…` ×2, `/Applications/Google Chrome.app` ×2, `/Users/pvrun/.nvm/…` ×2, `cd /Users/pvrun/Desktop/Denim/git/zion` ×3) with placeholders or `$CHROME`; add a test that greps the docs for `/Users/` and fails.
31. Fix README:1429 "Six self-test checks" → eight, and add a test that the count in the sentence equals the number of check names in the list that follows it.
32. Add a python-only screenshot/audit harness (the four scripts in `.improve/artifacts/` are the working prototype) so the README's visual claims can be proven without node, and wire it into CI — `.github/workflows/pages-vllm.yml` currently runs no tests at all.
33. Add an empty-city state: when `stats.fileCount === 0`, say so in the subtitle and replace the legend's 57 zero-count rows with an explanation; assert the message for a city with 0 buildings.
34. Set `willReadFrequently: true` on the self-test's readback canvas so the viewer's own test run is warning-free; assert zero console warnings on `?selftest=1`.
35. Make `zion.py serve` pick a free ephemeral port when the requested one is taken, and say which port it bound; assert the printed URL matches the listening socket.

---

## 8. Method, honesty, and what I did not do

**Artifacts written** (nothing outside `.improve/`):

```
.improve/artifacts/city/                    built city, 7.8 MB, 109 buildings / 20 districts
.improve/artifacts/capture_baseline.py      pass 1: 21 states
.improve/artifacts/capture_pass2.py         pass 2: states needing a real mouse
.improve/artifacts/capture_pass3.py         pass 3: legend, interiors, detail.html, a11y audit
.improve/artifacts/capture_pass4.py         pass 4: boot state, clean tab order, newcomer inventory
.improve/artifacts/baseline/*.png           44 screenshots, 13 MB
.improve/artifacts/baseline/capture-log*.json   per-state console/network/error records
```

**Side effects I caused and cleaned up:** I ran `http.server` on **127.0.0.1:8931** for
the captures and it collided with `tests/test_cli.py::ServeTests::test_a_failed_build_stops_before_the_server_binds`,
producing **one false test failure**. I stopped the server and re-ran
`discover -p 'test_cli.py'` → `Ran 14 tests … OK`. The README's "458 tests, all green"
claim stands. I notified the runbook agent on the board. I also installed `playwright`
into the user site-packages (`--user`), which is outside the repo and reversible with
`pip3 uninstall playwright`.

**Corrections to the brief I was given:**
- `node`/`npm` **are** available in this environment, just not on the default `PATH`
  (`/Users/pvrun/.nvm/versions/node/v24.21.0/bin`). `tools/verify_city.mjs` therefore
  *can* run. That does not change anything above — my baseline does not depend on node.
- The runbook convention I was given (`python3 zion.py <path> -o <file>.city.html`) is
  **wrong on two counts**: `zion.py` has no bare positional-only form (`repo` is a
  subcommand argument, so it is `zion.py build <path> -o DIR`), and `-o` takes a
  **directory**, not a `.city.html` file. A single file is `--single-file`. Confirmed from
  `zion.py:685` and `zion.py --help`.
- `out/` being gitignored is irrelevant to capture: `-o` puts the city wherever you say.

**Not verified, and therefore not claimed:**
- The GitHub Pages demo URL (README:8) — needs network.
- The encrypted path end-to-end (`--encrypt`, `?rawkey=`, the vault panel) beyond the
  README's own description.
- A `--single-file` build opened over `file://`, and the `?bench=1` output.
- The 50 000-file synthetic city.
- The `2.1 MB` / `19.2 MB` single-file size claims and every number in the *reference
  repositories* section — all of them depend on repositories that do not exist on this
  machine (R9), so they are **unverifiable here in principle**, not merely unchecked.
