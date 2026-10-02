# impl-IMP-061 — Dispose `customDepthMaterial` in `disposeGroup`

- **Item:** IMP-061 (`.improve/FEATURES.md:251-262`)
- **Branch state:** `improve/auto-20261002`, HEAD `0f89ab8` (IMP-033). **Not committed, not pushed.**
- **Verdict:** all three acceptance criteria met. One larger, measured leak found next
  to this one and **reported, not fixed** (see §5, A1).

---

## 1. Files changed

| File | Lines | What |
|---|---|---|
| `viewer/js/main.js` | **2568-2590** (`disposeGroup`, was 2568-2576) | dispose `customDepthMaterial`; unwrap a material array; walk a `ShaderMaterial`'s uniform textures |
| `tests/test_architecture.py` | **970-1060** (+ `import re`, `read_text` at 17-29) | new `DepthMaterialDisposalTests` (4 tests) and the `_js_function` body extractor |

`git diff --stat` = 2 files, +112 / -3. Nothing under `analyzer/`, `vendor/`, `out/` or
`.improve/artifacts/` was edited; no file was reformatted.

```js
// viewer/js/main.js:2568-2590
function disposeGroup(group) {
  group.traverse((node) => {
    if (node.geometry) node.geometry.dispose();
    // One material, or a multi-material index array.
    const materials = node.material
      ? (Array.isArray(node.material) ? node.material : [node.material])
      : [];
    for (const material of materials) {
      if (material.map) material.map.dispose();
      // A ShaderMaterial keeps its textures in uniforms, not on `map`.
      for (const uniform of Object.values(material.uniforms || {})) {
        if (uniform && uniform.value && uniform.value.isTexture) uniform.value.dispose();
      }
      material.dispose();
    }
    // The shadow pass owns a second material per mesh (`facade.js::
    // makeMassingDepthMaterial` mints a fresh one every call), and it hangs off
    // the mesh rather than off `material`. Nothing else reaches it, so a
    // rebuild that did not dispose it here stranded it -- once per mesh, per
    // rebuild, and a tour rebuilds about 1.7 times a second.
    if (node.customDepthMaterial) node.customDepthMaterial.dispose();
  });
}
```

---

## 2. Root cause

`viewer/js/facade.js:462-463` mints a **new** `THREE.MeshDepthMaterial` on every
`makeMassingDepthMaterial(THREE)` call — the shared part is the *compiled shader*
(`customProgramCacheKey = () => 'zion-massing-depth'`, `facade.js:470`), not the
material. Three call sites hang one on `mesh.customDepthMaterial`:

- `viewer/js/city.js:1569` — one per near-tier archetype `InstancedMesh`
- `viewer/js/city.js:2198` — the roof-prop cluster
- `viewer/js/city.js:2247` — the cranes

`disposeGroup` (`main.js:2568` before this change) walked `node.geometry` and
`node.material` only. `customDepthMaterial` hangs off the **mesh**, not off
`material`, so no branch of the old body could reach it and no other code disposes
it (verified: `grep -rn customDepthMaterial viewer/js` returns only the three
assignment sites and this new line).

`rebuildCity` calls `disposeGroup(previous.group)` on **every** rebuild
(`main.js:2618-2621`), and `refreshResident` rebuilds whenever the camera has
travelled `max(80, lodRadius * 0.6)` metres, rate-limited by
`now - lodRebuiltAt > 600` (`main.js:4004-4026`) — the ~1.7 Hz in the backlog item.
A guided tour flies continuously, so it drives that path continuously: one stranded
`MeshDepthMaterial` per depth-casting mesh, per rebuild, for the life of the session.

## 3. The fix, and why it disposes exactly once per mesh

The fix stays inside the existing traverse-and-dispose shape in that function: same
`group.traverse`, same "textures first, then the material" order, no new registry,
no `renderer.dispose()`, no renderer-wide sweep. The three new obligations each get
the smallest shape that covers them:

1. **`customDepthMaterial`** — one extra guarded line after the material loop.
2. **material array** — `node.material` is normalised to an array
   (`Array.isArray(...) ? ... : [...]`) so the existing loop serves both cases. Today
   the viewer has no multi-material mesh (verified: no `Array.isArray(material)` and
   no `[mat, mat]` construction anywhere under `viewer/js`), so this is the criterion's
   forward-compatibility, not a live bug.
3. **ShaderMaterial uniform textures** — `Object.values(material.uniforms || {})`,
   disposing any entry whose `.value.isTexture` (`isTexture` is set on every three.js
   `Texture`, `vendor/three.module.js:1960`). The only `ShaderMaterial` in the viewer
   is the sky (`viewer/js/sky.js:44`), whose five uniforms are `Color`/`float`, so today
   this branch disposes nothing; it exists so a future `ShaderMaterial` cannot
   reintroduce the same bug. Standard materials carry their `userData.facadeUniforms`
   into `shader.uniforms` at compile time (`facade.js:390`) and have no
   `material.uniforms`, so they are unaffected.

**Exactly once, structurally:**

- `group.traverse` visits each `Object3D` once, so the line runs once per mesh.
- `disposeGroup` has exactly one call site (`main.js:2620`), it runs on
  `previous.group`, and `context.city` is immediately replaced — no group is ever
  disposed twice.
- The depth material is reachable **only** through `node.customDepthMaterial`; it is
  never a member of `node.material`, so the material loop cannot double-dispose it,
  and the material loop cannot miss it either.
- `makeMassingDepthMaterial` returns a fresh object per call and never caches
  (`facade.js:462-472`; asserted by the new test), so no two meshes share one and
  "dispose it once" is per mesh rather than per shared object.

Measured confirmation is in §6: over a 40 s tour the retired cities' depth materials go
`disposed == minted - 5`, and the 5 that remain are exactly the live city's.

## 4. Tests added — `tests/test_architecture.py:970-1060`

`DepthMaterialDisposalTests`, four tests, following `LegendRowTests` in the same file
(same `read`-a-viewer-module idiom) and `support.read_text`:

| Test | Asserts |
|---|---|
| `test_dispose_group_disposes_the_custom_depth_material` | the `disposeGroup` body mentions `customDepthMaterial` **and** matches `customDepthMaterial[^\n;]*\.dispose\(\)` |
| `test_dispose_group_handles_a_material_array_and_uniform_textures` | the body contains `Array.isArray`, `uniforms`, `isTexture` |
| `test_facade_still_mints_one_depth_material_per_call` | `makeMassingDepthMaterial` allocates `new THREE.MeshDepthMaterial(` and holds nothing at module scope (i.e. still one per mesh) |
| `test_every_depth_material_is_owed_to_the_disposal_group` | every `x.customDepthMaterial = f(...)` site in `city.js` assigns `makeMassingDepthMaterial`, so the two facts stay paired |

`_js_function` (`:970`) extracts a brace-balanced function body from the declaration, so
the assertion reads the function the viewer actually runs rather than the next N lines.
Stdlib only (`os`, `re`, `unittest`), Python 3.9-safe, `unittest.TestCase` — collected
by `unittest discover`.

**Non-vacuity, measured.** Five mutations, each reverted immediately afterwards:

| Mutation | Result |
|---|---|
| delete the `customDepthMaterial.dispose()` line | FAIL (`never mentions customDepthMaterial`) |
| keep a `void node.customDepthMaterial;` reference, drop the `.dispose()` call | FAIL |
| replace the array branch with plain `[node.material]` | FAIL |
| delete the uniform-texture walk | FAIL |
| cache the depth material at module scope in `facade.js` | FAIL |

## 5. Audit of the rest of the disposal story — **reported, not fixed**

| # | Where | Undisposed resource | Grows? |
|---|---|---|---|
| **A1** | `viewer/js/main.js:2589` (`disposeGroup`, the traversal it runs) | **`InstancedMesh.dispose()` is never called.** `vendor/three.module.js:32833` dispatches the `'dispose'` event whose only handler (`onInstancedMeshDispose`, `:18127`) frees `instanceMatrix` and `instanceColor`; `geometry.dispose()` does not reach them (`onGeometryDispose`, `:17395`, only walks geometry attributes). Every retired city's instance buffers are stranded. **Measured: 95 → 189 meshes minted, 0 disposed over a 40 s tour** (§6) — ~47 meshes per rebuild, i.e. the largest per-rebuild GPU leak in the viewer and several times the depth-material one. Not fixed: outside IMP-061's criteria. **Recommend a new backlog item.** | **yes, per rebuild** |
| A2 | `viewer/js/sky.js:73-75` | `SkyRig`'s sky sphere `SphereGeometry` and its `ShaderMaterial` have no disposal path; the class has no `dispose()`. Built once at `main.js:8084`, so bounded for the page's life. | no (once) |
| A3 | `viewer/js/sky.js:29-32` | `this.sun.shadow.map` — a `WebGLRenderTarget` the shadow pass allocates lazily. three.js frees it only on `light.shadow.dispose()` / `renderer.dispose()`; neither is ever called. One-time. | no (once) |
| A4 | `viewer/js/main.js:8091` | `context.hoverOutline` — geometry + material created once at boot, never disposed. One-time. | no (once) |
| A5 | `viewer/js/selection.js:343-348` and `viewer/js/selection.js:682-688` | `clear()` / `build()` dispose `geometry` and `material` but never `material.map` — the same omission shape as this bug. Harmless today: neither `MeshBasicMaterial` built at `selection.js:368` nor `:724` has a `map`, and `grep` finds no texture allocation in that file. Latent. | no (latent) |
| A6 | `viewer/js/city.js:3390-3394` (`clearDebtPins`) | disposes geometry + material without the `map` check; its `MeshStandardMaterial` uses `vertexColors` only, so nothing leaks today. Latent. | no (latent) |

Checked and **correct**, worth recording so they are not re-audited:

- All six `CanvasTexture` factories are owned by materials on meshes inside
  `CityMesh.group`, so `material.map` disposal in `disposeGroup` covers them:
  `city.js:1048` (glow, used at `:2353`), `:1089` (census legend, `:3251`),
  `:1155` (main sequence, `:3283`), `:1180` (ground, `:2643`), `:4243` (plaza,
  `:4495`), `:4289` (clock face, `:4531`). `recon-viewer.md:483` (C7.5) called the
  glow texture out specifically; it is indeed covered.
- `viewer/js/interior.js:545-552` (`exit()`) traverses its own scene and disposes
  geometry + `material.map` + material, which covers all four interior textures
  (`:310` floor, `:332` code wall, `:341` meta wall, `:406` plates). `interior.js:482`
  and `:486` correctly dispose the old wall map before minting the replacement.
- `viewer/js/primitives.js:169-170` and `:234-235` dispose merged-away intermediates.
  For a non-indexed part `geometries` holds the *same object* as `parts`, so it is
  disposed twice — harmless (three.js `dispose()` is idempotent), and it frees rather
  than strands.
- `viewer/js/city.js:1801` (`far.dispose()`) disposes a *prototype* geometry after it
  has been cloned per archetype (`:1563`). That frees GPU state rather than leaking it;
  a later use re-uploads from the attribute arrays. Not a defect.
- `viewer/js/minimap.js:96` uses a 2D canvas — no GPU resource.
- No `WebGLRenderTarget`, `DataTexture`, `VideoTexture` or `SpriteMaterial` is created
  anywhere under `viewer/js`.

## 6. Was the leak actually measured? — **yes**

`tools/verify_city.mjs` has no memory hook, so I instrumented a **copy of the built
city outside the repository** (`/var/folders/.../kilo/`): `js/facade.js` counts
`MeshDepthMaterial` constructions and wraps `dispose`; `vendor/three.module.js` counts
`InstancedMesh` constructions and `InstancedMesh.dispose()`. The harness serves the
copy over loopback, presses `C` then `T` (the same keys `11-tour` uses) and samples
every 5 s. Nothing in the repo was instrumented. A forced `gc()` is taken at the end.

| | old code (`HEAD` `main.js`) | new code (this branch) |
|---|---|---|
| tour length | 30 s | 40 s |
| `depthMinted` start → end | 12 → **17** | 7 → **17** |
| `depthDisposed` start → end | **0 → 0** | 2 → **12** |
| `depthLive` (`minted - disposed`) | **12 → 17, monotone** | **5 → 5, flat** |
| `instancedMinted` → `instancedDisposed` | not instrumented | **95 → 189 minted, 0 disposed** |
| `renderer.info.programs` | 31 → 33 | 25 → 31 |
| `renderer.info.memory.geometries` | 63 → 63 (flat) | 56 → 63 |
| `renderer.info.memory.textures` | 7 → 7 (flat) | 7 → 7 (flat) |
| `performance.memory.usedJSHeapSize` | 23100000 (pinned) | 23100000 (pinned) |
| page errors | 0 | 0 |

Both runs rebuilt the city the same number of times (minted 7 → 12 → 17, i.e. two
extra rebuilds each), so the comparison is like-for-like. `depthLive` flat at 5 is the
correct end state: the 5 that remain are the **live** city's depth materials; every
retired city's are disposed. The old code stranded every one of them.

`instancedMinted`/`instancedDisposed` is finding **A1** — a second, larger per-rebuild
leak that this item does not cover.

**Honest limits of the measurement.**

- `performance.memory.usedJSHeapSize` is pinned at exactly `23100000` in both runs,
  i.e. quantised or disabled in this Chromium build — **it measured nothing**, and I
  make no JS-heap claim.
- `renderer.info.memory.geometries` / `.textures` cannot see this bug: three.js counts
  *geometries* and *textures*, and a stranded depth material is neither. `.programs` did
  move (31→33 old, 25→31 new) but it is not monotonic within a run and I do **not**
  attribute it to the fix.
- `renderer.info.memory.geometries` staying flat at 63 while 94 instanced meshes were
  stranded is exactly the point of A1: three.js's own accounting is blind to it.
- Numbers are from one Chromium/SwiftShader run each on this machine, not an average.
- The claim "disposed exactly once per mesh" rests on the structural argument in §3 plus
  the `depthLive == 5` plateau; I did not attempt to prove it by heap introspection.

## 7. Commands and results

| Command | Result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_architecture.py' -q` | **Ran 33 tests … OK** (was 29; +4) |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 491 tests … OK**, 127 s (baseline 487, +4; IMP-001/031/032/033 intact) |
| `python3 zion.py selftest --check` | exit 0; **plain city 153** unchanged, encrypted city 161, 10 vault names, 8 documentation lines ok. The self-test count is *derived* from `viewer/js/main.js` and is unchanged, which is AC2 — no new `check()` was added to the viewer, deliberately. |
| `python3 zion.py build . -o .improve/artifacts/verify-imp061` | exit 0, 8.9 MB, 4.96 s, plaintext city |
| `node tools/verify_city.mjs --city .improve/artifacts/verify-imp061 --out .improve/artifacts/shots-imp061` | **15 states, 0 red, selfTest `153/153 complete=true ok=true`, 0 selfTestRed, 0 consoleErrors, 0 pageErrors** |

Python 3.9.6 (`/usr/bin/python3`), node v24.21.0 via the nvm path in REPO_PROFILE §8.9.

## 8. Byte-identical output — **measured, and the prescribed check is invalid here**

**The prescribed check does not work in this repo, and its output must not be read as a
regression.** `git archive HEAD` carries no `.git`, and the analyzer enumerates
**git-tracked** files, so the tree extracted to `.improve/artifacts/pre061` builds an
**empty city**: `stats.fileCount = 0`, `authors = []`, `blobs = []`, and no
`imports.json` / `bridges.json`. Diffing it against `verify-imp061` compares a
129-building city with an empty one. (`diff -rq` output: `census.json`, `city.json`,
`summary.json`, `index.json`, `strings.bin`, `ext.bin` differ; `d/`, `f/`, `imports.json`,
`bridges.json` present only on one side.)

**The valid control: hold the analysed tree constant and vary only the one file.** The
repo analyses *itself*, so `viewer/js/main.js` is one of the 129 files it measures and
any edit to it necessarily changes the city that describes it. Three experiments:

1. **Noise floor — same tree, built twice** (outputs outside the repo):
   `diff -rq` = `census.json`, `city.json`, `summary.json` only, and those differ **only**
   in the `generated` timestamp and the `stages/*` timings. Every other byte is
   deterministic. So the emitter is unchanged and deterministic.
2. **HEAD `main.js` vs this branch's `main.js`, same repo, outputs outside the repo.**
   Differences: `js/main.js` and `f/14.src` (they *are* the file, byte-for-byte equal to
   the respective working-tree file — verified with `diff`, `rc=0`), `f/14.json`
   (`loc` 6675 vs 6668, `srcBytes` 380510 vs 379661), `index.json` (3 entries, all the
   main.js row), `summary.json` (`totals.loc` 86425 vs 86418 and the same file's row),
   `census.json` (the same `loc` total), `strings.bin` (one interned index inserted, so
   every later index shifts by 1), `city.json` + all 21 `d/*.json` (the layout is a
   function of the city's extent: one building 7 logical lines taller shifts every
   coordinate by sub-millimetres), and the `generated` timestamps.
3. **Control for the layout shift** — `HEAD` `main.js` plus **one added comment line**
   (+49 bytes, **0** logical lines). Differences narrow to exactly the byte-derived
   fields of that one building (`bytes`, `physicalLines`, `srcLength`, `srcOffset`,
   `docRatio`/`lit`) in `city.json`, `f/14.json`, `index.json`, one `d/*.json`, plus
   `js/main.js` / `f/14.src` and the timestamps. **`census.json` and `summary.json` are
   byte-identical** — proving the totals-only deltas in (2) come from the *logical-line*
   count of the edited file, not from the emitter.

**Conclusion.** `analyzer/` and `zion.py` are byte-unchanged — `git diff --stat` touches
only `viewer/js/main.js` and `tests/test_architecture.py` — so no emitter code path can
have moved. Every byte that differs between a HEAD build and this build is the analyzer
correctly re-measuring the one viewer file I edited (its own size, its own building
height, and the layout coordinates that follow from that height), plus the non-deterministic
`generated`/`stages` fields that differ between two builds of an *identical* tree. **A
literal zero-difference `diff -rq` is not achievable for this repo for any change to any
analysed file, including a one-line comment** (experiment 3). I did not fabricate a zero.

## 9. Uncertain / left alone

1. **A1 (instanced-mesh buffers) is unfixed and is the bigger leak.** Measured at 0
   disposals in 40 s. Deliberately out of scope for IMP-061; needs its own item.
2. **`renderer.info.programs` was not used as evidence.** It moved in both directions
   across runs and I cannot attribute it.
3. **`performance.memory` was useless here** (pinned constant), so I have no JS-heap
   number for old vs new — only the dispose-count plateau.
4. **A2/A3/A4 are one-time, bounded allocations**, not growth. They are reported for
   completeness; I did not measure their sizes.
5. **`.improve/FEATURES.md` / `STATE.md` / `PROGRESS.log` were not updated** — this run
   was told not to commit, and those are the loop's bookkeeping files. IMP-061's status
   line still reads `TODO`.
6. `A5`/`A6` are latent, not live: the missing `map` check has nothing to leak today.
7. The uniform-texture branch (AC1 part 3) is currently a no-op — the viewer's only
   `ShaderMaterial` holds `Color`/`float` uniforms. It is a guard, and the new test pins
   its presence, not its effect.