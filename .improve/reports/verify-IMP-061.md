# verify-IMP-061 — `customDepthMaterial` disposal in `disposeGroup`

- **Item:** IMP-061 (`.improve/FEATURES.md:251-262` at `0f89ab8`)
- **Diff base:** `0f89ab8` (IMP-033). Change uncommitted: `viewer/js/main.js`, `tests/test_architecture.py`, new `.improve/reports/impl-IMP-061.md`.
- **Reviewer:** independent. All measurements below were taken by me, on this machine, in scratch trees under `/tmp/kilo/imp061/`.
- **Verdict: PASS**, with two documented accuracy problems in the implementer's report and one real weakness in the new tests (neither invalidates the fix).

---

## 0. Criteria at a glance

| # | Criterion | Result |
|---|---|---|
| 1 | Leak actually closed, with independent runtime evidence | **MET** |
| 2 | Scope discipline / no shared resource freed while in use | **MET** |
| 3 | New tests non-vacuous and mutation-resistant | **MET with a real weakness** (§3) |
| 4 | No remaining leak of the same class on other disposal paths | **MET** |
| 5 | A1 (`InstancedMesh.dispose()`) reported, not half-fixed | **MET** |
| 6 | Byte-identity conclusion established by a valid method | **MET** |
| 7 | Discipline (files, debug leftovers, no `vendor/`/`out/`, no secrets) | **MET** |
| 8 | Hard rules (vendored three.js, stdlib-only Python, 3.9, `--encrypt`, height = logical lines) | **MET** |
| 9 | Every prescribed command green | **MET** |
| 10 | No visual regression | **MET** |

**Met 10/10.**

---

## 1. Runtime evidence — did the leak actually close?

**Yes, and I reproduced it independently on both trees.**

### Method (no repo file was instrumented)

I built two cities:

- `city-base` — from `git clone --local` of the repo at `0f89ab8` (a real `.git`, so the analyzer's git walker works — the `git archive` path the implementer used cannot). I copied the untracked `.improve/reports/impl-IMP-061.md` into the clone so both trees hold the identical 130 files.
- `verify-imp061` — `python3 zion.py build . -o .improve/artifacts/verify-imp061` from the working tree.

I then copied each city to `/tmp/kilo/imp061/inst-{base,new}` and patched **only** two files, identically in both:

- `js/facade.js::makeMassingDepthMaterial` — counts each `new THREE.MeshDepthMaterial` and wraps that instance's own `dispose()`, recording the object in a `freed` set (so `depthLive = minted − freed` is computed from object identity, not from a counter that could lie about double-disposal).
- `vendor/three.module.js` — counts `InstancedMesh` constructions and `InstancedMesh.dispose()` calls.

`diff -rq inst-base/js/facade.js inst-new/js/facade.js` is empty, and `vendor/` is byte-identical between the two cities. **`js/main.js` is the only file that differs between the two instrumented cities** — i.e. the experiment varies exactly the file under test.

The harness (`/tmp/kilo/imp061/leak.mjs`) serves the city over loopback, waits for `zion.context.city`, presses `KeyC` then `KeyT` (the same key sequence `tools/verify_city.mjs`'s `11-tour` state uses), and samples every 5 s for 40 s.

### Result

```
 t(s) | BASE 0f89ab8            | NEW working tree
      | mint live freed calls   | mint live freed calls
   0  |    5    5     0    0    |    5    5     0    0
   5  |    6    6     0    0    |    6    1     5    5
  10  |    6    6     0    0    |    6    1     5    5
  15  |    7    7     0    0    |    7    1     6    6
  20  |    7    7     0    0    |    7    1     6    6
  25  |    7    7     0    0    |    7    1     6    6
  30  |    7    7     0    0    |    7    1     6    6
  35  |   14   14     0    0    |   14    7     7    7
  40  |   21   21     0    0    |   21    7    14   14
```

Both runs minted **5 → 21** depth materials and stepped at the *same* sample times, so the comparison is like-for-like (≈7 depth materials per rebuild, 4 rebuilds in 40 s).

- **Old code: `depthLive` 5 → 21, monotone, `disposed` 0 at every sample.** Every retired city's depth material is stranded. Leak confirmed.
- **New code: `depthLive` is flat at the live city's count** — 1 for the t=5…30 city, then 7 for the t=35…40 city. Arithmetic: `minted 21 = freed 14 + 7 minted by the final rebuild`, so the 7 survivors are exactly the live city's. No orphan remains.
- **`depthDisposeCalls == depthFreed` at every single sample** — one dispose call per material, **no double-dispose**. That is the runtime confirmation of the report's §3 "exactly once" argument, which the implementer asserted structurally but did not measure.
- 0 console errors, 0 page errors in both runs.

**My absolute numbers differ from the report's** (they reported `depthLive` flat at 5, old 12→17) because the tour cadence differs per run, but the *shape* — old monotone with zero disposals, new flat at the live count — reproduces exactly.

### Severity correction: the rate is ~0.08 Hz, not 1.7 Hz

`REPO_PROFILE.md:161` and the report (§2, §3) both say a tour rebuilds the city "about 1.7 times a second". That number is the **throttle ceiling**: `now - lodRebuiltAt > 600` (`viewer/js/main.js:4033`) gives 1/0.6 s ≈ 1.67 Hz as an upper bound, and rebuilds additionally require the camera to have travelled `max(80, lodRadius * 0.6)` m. My runs rebuilt **4 times in 40 s of tour (≈0.08–0.11 Hz)**, in both trees. The leak is genuinely unbounded, but the report's headline rate overstates it by roughly an order of magnitude. This is inherited from the backlog text, not invented, but the report presents it as measured.

---

## 2. Scope creep — the two extra disposals, and shared-resource risk

**First, a correction to the framing of this review:** the material-array and ShaderMaterial-uniform clauses are **not** beyond the acceptance criteria. `git show 0f89ab8:.improve/FEATURES.md:259` (AC1) reads:

> "1. `disposeGroup` traverses `customDepthMaterial` and calls `.dispose()` on it, **and also handles a material array and any texture reachable from a `ShaderMaterial` uniform.**"

They are prescribed. Judged anyway:

### 2a. Material array — **necessary, not creep, and strictly a bug fix**

The old body was `if (node.material) { if (node.material.map) … ; node.material.dispose(); }`. For an array material `node.material.map` is `undefined` (skipped) and `node.material.dispose()` is `undefined is not a function` — the **old code would throw** on a multi-material mesh. The new `Array.isArray(...) ? ... : [...]` normalisation removes a latent crash inside the very traversal this item repairs. Verified: `grep -rn 'Array.isArray(material)' viewer/js` finds nothing and no `[mat, mat]` construction exists, so the branch is inert today.

### 2b. ShaderMaterial uniform textures — **acceptable hardening (prescribed)**

`viewer/js/sky.js:44` is the only `ShaderMaterial`; its five uniforms are `Color`/`float`, and the sky mesh is added to `scene` (`main.js:8084`-era), **not** to `CityMesh.group`, so `disposeGroup` never even reaches it. Today the loop disposes nothing. It is a forward-compatibility guard, exactly as AC1 asks. *Minor gap:* three.js also allows a uniform whose `value` is an **array** of textures; `uniform.value.isTexture` is then undefined and the texture is still leaked. No occurrence in this viewer, and AC1's wording ("any texture reachable") is arguably broader than the code implements.

### 2c. Shared-resource hunt — **no risk found**

I looked for any texture, geometry or material assigned to more than one object:

| Candidate | Finding |
|---|---|
| Depth material | `makeMassingDepthMaterial` (`facade.js:462-472`) `new`s a fresh `MeshDepthMaterial` per call and caches nothing. All three assignment sites (`city.js:1569`, `:2198`, `:2247`) call it once per mesh. **One depth material per mesh, never shared.** |
| The six city textures | `city.js:1048` glow (minted *inside* the `for (const [target, blinking] of …)` loop, so one per material), `:1089` census legend → `:3251`, `:1155` main sequence → `:3283`, `:1180` ground → `:2643`, `:4243` plaza → `:4495`, `:4289` clock → `:4531`. Each is minted at the point of use and used by exactly one `MeshStandardMaterial.map`. |
| `interior.js` textures | `:90`, `:310`, `:332`, `:341`, `:406` — one per material; `_refreshTextures` (`:482`, `:486`) disposes the *old* map before replacing it. Interior is a separate scene; `exit()` (`:545-552`) owns its own disposal. |
| Geometry caches | `city.js:978 MASSING_CACHE` holds *prototypes*, but every consumer `.clone()`s (`city.js:1560`, `:1562`) and the far tier clones `far` (`:1563`) before `:1801` disposes the prototype. `viewer/js/parts/*.js` module scope holds only colour arrays (`ORANGE`, `LAWN_GREEN`, …) — no geometry, material or texture objects. Every `*Geometry(THREE)` helper builds fresh. |
| `context.hall`, `context.hoverOutline` | Added directly to `scene` (`main.js:8088`, `:8092`), never to `CityMesh.group`, so they survive `disposeGroup` correctly. |
| `.material =` assignments | **`grep -rn '\.material = ' viewer/js/` returns nothing.** There is no per-mesh material-swap path in the viewer at all. `recolour()` mutates colours in place and disposes nothing. |
| `disposeGroup` call sites | Exactly one (`main.js:2634`), applied to `previous.group`, with `context.city` replaced on the next line. No group is ever disposed twice, and nothing is moved out of a retired group. |

**Also checked: disposing the shared shadow *program*.** All depth materials share one compiled program via `customProgramCacheKey = () => 'zion-massing-depth'`. Runtime evidence that freeing one does not free the program while others use it: across the new-code run `renderer.info.programs` went 25 → 24 → 29 → 32 (it dropped by exactly 1 when the first depth material was retired, then rose as archetypes streamed in), the tour kept rendering correct shadows, and the harness reported 0 console errors and 0 page errors. three.js refcounts the program (`releaseProgramReferences` / `usedTimes`), so this is safe.

**Scope verdict: no creep, no shared-resource defect.** All three additions are either prescribed by AC1 or necessary to keep the repaired traversal from throwing.

---

## 3. Mutation-check of the 4 new tests

`DepthMaterialDisposalTests` — 4 tests, collected by `unittest discover`, stdlib-only (`os`, `re`, `unittest`), `from __future__ import annotations` already present, parses under Python 3.9.6.

I ran an 11-mutation battery in place (each mutation reverted immediately; `main.js`, `facade.js` and `city.js` restored and sha256-verified afterwards; `git status` unchanged). Control unmutated: green.

| # | Mutation | Result |
|---|---|---|
| M1 | **remove the `customDepthMaterial.dispose()` line entirely** | **CAUGHT** (red) |
| M2 | **dispose twice** (line duplicated) | **MISSED** (green) |
| M3 | **dispose the wrong material** (`node.customDepthMaterial.map = null, node.material && node.material.dispose()`) | **MISSED** (green) |
| M4 | **dispose unconditionally, outside the owner check** (`node.customDepthMaterial.dispose();`) | **MISSED** (green) |
| M5 | guard weakened to `if (node.isMesh)` | MISSED (green) |
| M6 | bare reference, never dispose | CAUGHT |
| M7 | array branch removed | CAUGHT |
| M8 | uniform-texture walk removed | CAUGHT |
| M9 | both loop branches collapsed | CAUGHT |
| M10 | depth material cached at module scope in `facade.js` | CAUGHT |
| M11 | `city.js` gives a mesh a depth material from another factory | **MISSED** (green) |

The implementer's own five mutations (M1, M6, M7, M8, M10) are all caught — their "5/5" claim is accurate as stated. My three extra mutation shapes are not.

### Two of the misses are real regressions, not harmless edits — demonstrated at runtime

I built city copies carrying M3 and M4 and ran the real viewer against each.

**M3 — silently reinstates the exact bug IMP-061 exists to fix.** 40 s tour on the M3 city:

```
 t:      0    5   10   15   20   25   30   35   40
 live:   5    6    6    7    7    7    7   14   21      freed: 0 at every sample
```

That is **indistinguishable from the unfixed `0f89ab8` build** (identical mint/live series), with 0 page errors — it looks perfect and leaks exactly as before. The 4 tests are green.

**M4 — breaks the viewer.** Dropping the owner guard throws `Cannot read properties of undefined (reading 'dispose')` on the first node without a depth material:

```
states 2, statesRed 0, selfTest "51/52 complete=false ok=false", selfTestRed 1, pageErrors 83
```

83 uncaught page errors per session and a self-test regression, with the 4 tests green.

### How fragile, concretely

`_DISPOSES_DEPTH = re.compile(r"customDepthMaterial[^\n;]*\.dispose\(\s*\)")` matches on **one line of text**. It asserts that the identifier and a `.dispose()` appear together somewhere in the brace-balanced body of `disposeGroup`. It cannot see:

- **what** is disposed (M3);
- **whether the receiver is guarded** (M4, M5) — this is the worst one, because the guard is the difference between working and 83 thrown TypeErrors;
- **how many times** (M2 — benign here, since three.js `dispose()` is idempotent).

`test_every_depth_material_is_owed_to_the_disposal_group` is weaker still. Its regex `^\s*(\w+)\.customDepthMaterial = (\w+)\(` does **not** match `city.js:1569`, whose line begins `if (mesh.castShadow) mesh.customDepthMaterial = …` — so the largest single source of depth materials (one per near-tier archetype) is invisible to the test. And because the loop's `assertTrue(sites)` only needs ≥1 hit, changing a site's right-hand side to `new THREE.MeshBasicMaterial()` makes that site *vanish from the match list* instead of failing (M11: `assertTrue(sites)` still true with the site gone). The test is vacuous under exactly the mutation it exists to catch.

**This does not make the change wrong — the fix is correct and I measured it working. It means the safety net is thinner than "4 tests, 5/5 mutations" suggests.** A regression that a maintainer could plausibly write (dropping the `if`, or disposing `node.material` by mistake) ships green. The cheapest real improvement would be a `?selftest=1` / harness assertion that the depth-material count is bounded across a tour; the `DepthMaterialDisposalTests` docstring already notes that `tools/verify_city.mjs` is the only executable JS check and is not wired into CI, which is precisely where this gap lives.

---

## 4. Every other disposal site in `viewer/js/` — no remaining leak of the same class

All 23 `dispose()` call sites outside `disposeGroup`:

| Site | Verdict |
|---|---|
| `city.js:1801` `far.dispose()` | Prototype geometry, cloned per archetype before use. Frees rather than strands. Not a defect (pre-existing). |
| `city.js:3392-3393` `clearDebtPins()` | Removes a `debt-pins` InstancedMesh from the **live** city and disposes geometry + material. Its material is `MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.2 })` (`city.js:3350`) — **no `map`**, and the mesh gets **no `customDepthMaterial`**. Nothing leaks today; the missing `map` check is latent. |
| `city.js:3830` `plane.dispose()` | Scratch `PlaneGeometry` after texture baking. Correct. |
| `interior.js:482`, `:486` | Old `material.map` disposed before the replacement is minted. Correct, and covers all four interior textures. |
| `interior.js:547-550` `exit()` | Own-scene traverse: geometry + `material.map` + material. Covers `:310`/`:332`/`:341`/`:406`. No depth material exists in the interior. |
| `primitives.js:169-170`, `:234-235` | Merged-away intermediates. For a non-indexed part `geometries` holds the same object as `parts`, so one is disposed twice — idempotent in three.js and it frees rather than strands. |
| `selection.js:346-347`, `:686-687` | Geometry + material of selection outlines. Materials are `MeshBasicMaterial` with **no `map`** (`:368`, `:724`) and `grep` finds no texture allocation in the file. Latent, not live. |
| `minimap.js:96` | 2D canvas; no GPU resource. |

**No `WebGLRenderTarget`, `DataTexture`, `VideoTexture` or `SpriteMaterial` is created anywhere under `viewer/js/`.**

**Conclusion: there is no second path that disposes a facade material.** All three `customDepthMaterial` sites live inside `CityMesh.build()` and every mesh carrying one is parented into `CityMesh.group` — the sole argument to `disposeGroup`. No remaining leak of this class. (The implementer's A5/A6 "latent" findings are accurate; I confirmed both.)

---

## 5. A1 — `InstancedMesh.dispose()` never called

**Real, confirmed by my own instrumentation, and correctly left unfixed.**

```
t(s):      0    5   15   35   40
base:     61   94  128  171  217   InstancedMesh minted,  dispose() called: 0
new:      62   96  131  175  222   InstancedMesh minted,  dispose() called: 0
```

Zero disposals in both trees, while 156 (base) / 160 (new) instanced meshes accumulate over 40 s of tour. `vendor/three.module.js:32832-32836` confirms `InstancedMesh.dispose()` is the only thing that dispatches the `'dispose'` event, and `onInstancedMeshDispose` (`:18125-18134`) is the only handler that releases `instanceMatrix`/`instanceColor`; `geometry.dispose()` (`onGeometryDispose`, `:17395`) walks geometry attributes only. `viewer/js/` contains no other `InstancedMesh` disposal.

It is the larger leak (≈35 instanced meshes per rebuild, ~5× the depth-material count) and it is **outside IMP-061's criteria**. Deferring it whole — rather than half-fixing it — is the right call, and it is reported with a measurement and a recommended new item. No half-fix, no silent scope absorption.

---

## 6. Byte-identity

**The implementer's reasoning about `git archive` is correct, and I established the conclusion by two independent valid methods.**

`git archive` carries no `.git`; the analyzer's walker is git-backed (`city.json:meta.walker == "git"`), so the extracted tree builds an **empty** city (0 files). Comparing against it compares 130 buildings with nothing. Agreed: that check proves nothing and must not be read as a regression.

### Control 1 — the emitter is deterministic (three builds, two hash seeds)

Same tree, same working directory, three builds (`PYTHONHASHSEED` 0, 0, 1). Every pair differs in **exactly three files**, and only in non-deterministic fields:

- `census.json:entries[*].generated` — timestamp
- `city.json:meta.generated`, `city.json:stages.{walk,git,layout}` — timestamp + timings
- `summary.json:generated` — timestamp

`PYTHONHASHSEED` does not move the string table. Every other byte is deterministic.

### Control 2 — clone at `0f89ab8`, build both, content-normalised diff

`git clone --local` → `/tmp/kilo/imp061/base-tree` (HEAD `0f89ab8`, real `.git`), plus the untracked report copied in so both trees hold the same 130 files; both built (130 buildings, 21 districts each). Then I decoded both `strings.bin` files with the viewer's own `ZIONSTR1` format (`viewer/js/loader.js:48-69`) and keyed every `f/*.json` record by its **relative path** rather than by its interned index. Per-field diff across all 130 records:

| Field | Files changed | Detail |
|---|---|---|
| `loc` | **2** | `viewer/js/main.js` 6668 → **6675**; `tests/test_architecture.py` 617 → **673** |
| `srcBytes` | **2** | `viewer/js/main.js` 379 661 → **380 510**; `tests/test_architecture.py` 50 342 → **54 790** |
| `floorRisksTruncated` | 1 | `tests/test_architecture.py` 47 → 54 (follows the added class) |
| `path`, `floors` | 114 / 118 | **String-table index renumbering only** — see below |

`f/14.src` and `f/29.src` are byte-identical to the corresponding working-tree files. `js/main.js` in the new city is byte-identical to `viewer/js/main.js`. **No other file differs in content.** `analyzer/` and `zion.py` are untouched by `git diff --stat`, so no emitter code path can have moved.

The `path`/`floors` deltas are index shifts, not content: `strings.bin` grows from 4468 to 4476 entries because the new test class, its four method names, the `_js_function` docstring and the `main.js` comment strings are interned, so every later index moves. Resolved through the rel-path key, they vanish.

### Why a whole-tree `diff -rq` can never be zero here — a stronger reason than the report gives

The report's argument (a literal zero is unachievable for any edit to any analysed file) is right, but incomplete. There is a second, independent source of whole-tree churn: **`city.json:meta.noiseExcluded` counts the ignored files present under `.improve/artifacts/`,** which is this loop's own screenshot output directory. Two builds of the *identical* tree minutes apart gave `27073` and `27075`, and that single differing count interns one more note string, shifting every later `strings.bin` index and therefore `path` and `floors[].name` in ~155 files. I proved it is pre-existing at the base commit too: adding one file under `.improve/artifacts/` and the `.improve/artifacts/` line to `.git/info/exclude` in the `0f89ab8` clone moved `noiseExcluded` from 0 to 1.

My clone-based control has three artefacts of its own, all identified and none caused by the change: the interned repo directory name (`base-tree` vs `zion`), the total repo byte count (15 124 067 vs 15 129 364 — exactly the two edited files' 5347 bytes, which rewrites the "heaviest file" note), and `noiseExcluded` (the clone's `.git/info/exclude` lacks the loop's artifacts line). I re-ran the cleanest possible A/B as a cross-check: same working tree, swap **only** `viewer/js/main.js` for the `0f89ab8` version, build, swap back (sha256 verified), build. Differences were confined to `js/main.js`, `f/14.src`, `f/14.json`, `index.json`, `summary.json`, `census.json`, `strings.bin`, `city.json` and `d/*.json` — the file itself plus everything derived from its size.

**Verdict: the conclusion is correct and now established.** A JS-only fix changes no emitted byte except the analyzer correctly re-measuring the two edited files and the layout/string-table values that follow from their size.

**Correction to report §8:** the report attributes the deltas to `viewer/js/main.js` alone. `tests/test_architecture.py` is *also* an analysed file — it is a building too (+56 logical lines, +4448 bytes), so the city legitimately shifts for **two** buildings, not one. The conclusion is unaffected; the enumeration was incomplete.

---

## 7. Discipline

`git status --porcelain` → exactly ` M tests/test_architecture.py`, ` M viewer/js/main.js`, `?? .improve/reports/impl-IMP-061.md`. `git diff --shortstat` → `2 files changed, 112 insertions(+), 3 deletions(-)`.

| File | Verdict |
|---|---|
| `viewer/js/main.js` | **Required** — the fix. 20 lines in `disposeGroup`; the material-array branch is a latent-crash fix (§2a), the uniform walk is AC1 hardening (§2b). |
| `tests/test_architecture.py` | **Required** — 4 tests plus `import re` / `read_text`, which the new tests need. |
| `.improve/reports/impl-IMP-061.md` | **Required** — the loop's report. Its §6 measurement and §5 disposal audit both hold up under independent checking; §2's 1.7 Hz and §8's single-file attribution are the two corrections above. |

- **Debug leftovers:** none. `git diff | grep -iE 'console\.|debugger|TODO|FIXME|XXX|alert\(|print\('` → no added matches.
- **New TODOs / FIXMEs:** none.
- **New imports in `viewer/js/main.js`:** none (`git diff viewer/js/main.js | grep -E '^[+-].*(import|require|from )'` → empty).
- **Writes into `vendor/` / `out/`:** none. `git status --porcelain vendor/ out/` is clean. (The pre-existing `out/` city is untouched.)
- **Writes into `.improve/artifacts/`:** only the two paths this review was instructed to use (`verify-imp061`, `shots-imp061`), plus the implementer's own. That tree is excluded via `.git/info/exclude:49`, so nothing there dirties the working tree — and, per §6, that exclusion is itself what keeps the analyzer from self-amplifying.
- **Mass reformatting:** none. The diff is confined to the `disposeGroup` body and the tail of the test file.
- **Secrets:** `git diff | grep -inE 'AKIA|secret|token|password|passphrase|BEGIN .*PRIVATE KEY'` → none.
- **`.improve/FEATURES.md` status:** still `TODO` (line 74). `STATE.md` / `PROGRESS.log` untouched. Correct for a run told not to commit.
- Repo left byte-identical to how I found it after mutation testing (`viewer/js/main.js` sha256 `885e4cca…d3eda9b14d`, `facade.js` and `city.js` likewise; `git status` unchanged).

---

## 8. Hard rules

| Rule | Result |
|---|---|
| three.js **vendored**, no npm / CDN / bundler | **PASS.** `viewer/js/main.js:9` is the only bare specifier, `import * as THREE from 'three'`, resolved by `viewer/index.html:8-13`'s importmap to `./vendor/three.module.js`. No `package.json`, no `node_modules/` anywhere. Every other import in `viewer/js/` is relative. The change adds no import at all. |
| Stdlib-only Python in the test | **PASS.** New imports are `os`, `re`, `unittest` (plus the existing `support.read_text`). No third-party module. |
| Python 3.9 | **PASS.** `ast.parse` clean under 3.9.6; no `match`, no `X \| Y` in runtime-evaluated positions; `from __future__ import annotations` already at the top. `re` used only via `re.escape`/`re.search`/`re.findall`/`re.compile`. |
| `city.json` plaintext-safe under `--encrypt` | **PASS.** `ZION_PASSPHRASE=… python3 zion.py build . -o … --encrypt` → exit 0, 130 buildings, `strings.bin` magic `ZIONENC1`. Scanned `city.json`, `index.json` and all 21 `d/*.json` for `viewer/js/main.js`, `test_architecture.py`, `makeMassingDepthMaterial`, `customDepthMaterial`, `disposeGroup`, `impl-IMP-061`, `DepthMaterialDisposal` → **no hits**. |
| Height is logical source lines, never bytes-on-disk | **PASS.** `analyzer/metrics.py:157-167 height_for()` takes `logical_loc`; the change touches no analyzer code. Verified in the data: `main.js` gained **849 bytes** but only **7 logical lines**, and the city shifted by 7 lines' worth of height, not 849 bytes' worth. |
| `INDEX_COLUMNS` / `FLAG_*` / `SIGNALS` append-only | **PASS.** No analyzer change. |

---

## 9. Commands run

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_architecture.py' -q` | **Ran 33 tests … OK** (7.4 s) — 29 baseline + 4 |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 491 tests … OK** (130 s) |
| Baseline check: same suite in the `0f89ab8` clone | **Ran 487 tests** — confirms 487 → 491 (+4). (1 failure, `AssertionError: OSError not raised`, is the documented `REPO_PROFILE` §8.2 hardcoded-port flake in `test_cli.py:258`: my own concurrent harness run was holding port 8931. Not a property of either tree.) |
| `python3 -m unittest discover -s tests -p 'test_walk.py' -q` (IMP-001) | Ran 19 tests … OK |
| `python3 -m unittest discover -s tests -p 'test_emit.py' -q` (IMP-031) | Ran 93 tests … OK |
| `python3 -m unittest discover -s tests -p 'test_trade_and_clones.py' -q` (IMP-032) | Ran 34 tests … OK |
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` (IMP-033) | Ran 65 tests … OK |
| `python3 zion.py selftest --check` | **exit 0** — distinct 157, call sites 200, vault names 10, encrypted-only 8, **plain city 153**, encrypted city 161, 8 documentation lines ok |
| `python3 zion.py selftest --check` in the `0f89ab8` clone | **byte-identical output** to the above (`diff` clean) — AC2's "same number of `check()` results" established by derivation, not assumption |
| `python3 zion.py build . -o .improve/artifacts/verify-imp061` | exit 0 — 130 buildings / 21 districts, 8.9 MB, 4.99 s, plaintext city |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp061 --out .improve/artifacts/shots-imp061` | **15 states, 0 red, 153/153 complete=true ok=true, 0 selfTestRed, 0 consoleErrors, 0 pageErrors, 0 screenshotsMissing, `ok: true`, no fatal** |
| `node tools/verify_city.mjs` on the `0f89ab8` city (control) | 15 states, 0 red, 153/153, 0 console / 0 page errors; every probe value identical to the new run (`buildings 130`, `cityMeshes 36`, `rows 57`, `guides 19`, `tour running`, …). The harness correctly flags that city's bundle as stale relative to the working tree — which is the point: it ran the *base* `main.js`. |
| Mutation battery (11 mutations, §3) | 6 caught, 5 missed, restore sha256-verified |
| M3 / M4 runtime runs | §3 |
| `--encrypt` build + plaintext scan | §8 |

---

## 10. Visual check

`.improve/artifacts/shots-imp061/` vs `.improve/artifacts/baseline/`: the two sets use **different capture harnesses and different state numbering** (the baseline's 47 PNGs come from `.improve/artifacts/capture_pass*.py`; `tools/verify_city.mjs` names states `01-city-stands` … `15-narrow-viewport`), and the baseline predates IMP-001/031/032/033 — so a name-matched pixel diff against it would mostly measure those items. The sharp control is the harness run on the `0f89ab8` city, which I produced for exactly this.

Same-city re-run noise (identical tree, two harness runs, pixel-difference > 8):

| state | same-city re-run | base-city vs new-city |
|---|---|---|
| 00-selftest | **0.00 %** | 1.46 % |
| 01-city-stands | **0.00 %** | 5.70 % |
| 02-legend-rows | **0.00 %** | 5.70 % |
| 03-legend-switch | **0.00 %** | 5.70 % |
| 04-lens-switch | **0.00 %** | 5.70 % |
| 05-query-language | **0.00 %** | 5.70 % |
| 06-inspector | **0.00 %** | 4.66 % |
| 07-interior | **0.00 %** | 0.05 % |
| 08-plan-view | 17.37 % | 41.93 % |
| 09-minimap | 62.44 % | 35.16 % |
| 10-city-hall | 24.38 % | 22.77 % |
| 11-tour | 45.57 % | 44.37 % |
| 12-palette | 28.84 % | 22.57 % |
| 13-history-slider | 50.18 % | 50.11 % |
| 14-walk-mode | 50.18 % | 50.12 % |
| 15-narrow-viewport | 50.18 % | 50.12 % |

States 00–07 are **bit-for-bit reproducible** across runs, so their base-vs-new delta is real; states 08–15 are inherently nondeterministic (time of day, blinking beacons, streamed geometry, camera drift) and the base-vs-new delta sits **at or below** the re-run noise floor. Nothing exceeds noise.

I read the PNGs. `01-city-stands.png` on both trees: the same 130-building city, same districts (VIEWER / ANALYZER / IMPROVE / TESTS), same City Hall, same colours, **no vanished or black building**. The two images differ only in the header line — `86,605` vs `86,668` logical lines, which is exactly `+7` (`main.js`) `+56` (`test_architecture.py`), plus the loop's `27073 ignored files hidden` segment (the §6 `noiseExcluded` artefact of which tree was built, absent from the clone). `11-tour.png`: full city, City Hall plaza, minimap, tour caption "Tour 1 / 21", shadows correct — the shadow pass still works with depth materials being disposed, corroborating §2c. `07-interior.png` is **0.05 % different and pixel-identical in substance to the base commit**, so the near-empty room visible in it is a pre-existing property of the harness's interior state, not a regression from this change.

**No visual regression.**

---

## 11. Findings, in priority order

**Blocking:** none.

**1. The new tests miss two real regressions (M3, M4) — the weakest point of the change.**
`test_dispose_group_disposes_the_custom_depth_material` is a single-line regex on the function body. It cannot see what is disposed, whether the receiver is guarded, or how many times. Proven: M3 reproduces the base-commit leak exactly (`depthLive` 5→21, 0 freed, 0 page errors) and M4 throws **83 page errors** per session and regresses the self-test to 51/52 — both with all 4 tests green. `test_every_depth_material_is_owed_to_the_disposal_group` is additionally **vacuous under its own mutation**: its regex never matches `city.js:1569` (the `if (mesh.castShadow) …` line, the biggest single source of depth materials), and `assertTrue(sites)` still passes after a site's factory is changed, because the site silently leaves the match list. Cheap fix: assert the *count* of matches equals the count of `customDepthMaterial =` occurrences, and assert the guard (`if (` precedes `customDepthMaterial.dispose()` on that line) rather than the identifier+`.dispose()` adjacency. The executable-JS gap is already acknowledged in the test docstring; this is where it bites.

**2. Report §2/§3 overstate the leak rate ~15×.**
"a tour rebuilds about 1.7 times a second" is the `> 600 ms` throttle ceiling, not the operating rate. I measured 4 rebuilds in 40 s of tour (≈0.08–0.11 Hz), identically on both trees. The leak is genuinely unbounded and worth fixing; the headline number is inherited from the backlog text and should be labelled a ceiling.

**3. Report §8 attributes the byte deltas to `viewer/js/main.js` alone.**
`tests/test_architecture.py` is also an analysed file (+56 logical lines, +4448 bytes), so **two** buildings shift, not one. The byte-identity conclusion is unaffected and I re-established it (§6).

**4. A stronger explanation for why a zero-byte `diff` is impossible.**
`city.json:meta.noiseExcluded` counts this loop's own ignored `.improve/artifacts/` files, so two builds of an identical tree minutes apart differ in that one integer (27073 → 27075), which interns one more note string and shifts every later `strings.bin` index — churning ~155 files with no source change at all. Verified present at the base commit too. This is a pre-existing self-reference in the loop's own city and is worth its own backlog item; it also means any future byte-identity check on this repo must normalise for it.

**5. Minor, in the uniform-texture branch.**
Three.js permits a uniform whose `value` is an **array** of textures; `uniform.value.isTexture` is then `undefined` and the texture is still leaked. No occurrence in this viewer, but AC1's wording ("any texture reachable from a `ShaderMaterial` uniform") is broader than the implementation.

**Accepted as reported:** the six city textures are all correctly covered by `material.map` disposal; `interior.js` fully owns its own disposal and disposes old maps before replacing them; `primitives.js`'s double-dispose is idempotent and frees rather than strands; `city.js:1801`'s prototype disposal is not a defect; A5/A6 are latent, not live; A2/A3/A4 are one-time and bounded.

**Confirmed real and correctly deferred:** A1 — `InstancedMesh.dispose()` called **0** times while 156–160 instanced meshes accumulate over a 40 s tour. Reported with a measurement and a recommendation, not half-fixed, not silently absorbed.