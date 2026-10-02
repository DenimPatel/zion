# Recon — the Zion viewer (`viewer/`)

Read-only survey of `viewer/index.html`, `viewer/detail.html`, `viewer/js/*.js`,
`viewer/js/parts/*.js`, `vendor/`, and the viewer-relevant paragraphs of
`docs/FEATURES.md` / `docs/VISUALIZATION_ROADMAP.md`. No source file was modified.

**Shape of the thing.** 30 ES modules (23 in `viewer/js`, 7 in `viewer/js/parts`),
30 400 lines. One entry point (`main.js`, 8237 lines, `await boot()` at the bottom),
one secondary page (`detail.js`, 559 lines). `vendor/` is `three.module.js`
(1.27 MB, r1xx) plus a hand-written `aes_gcm.py` and a `PROVENANCE.md`; nothing in
`vendor/` is imported by the viewer except the three.js module (`index.html:11`).
`viewer/css/hud.css` is out of scope but is load-bearing for eight HUD ids (see
A.6).

`main.js` reaches into `facets.js` and `city.js` for 60+ named exports, and every
module in `viewer/js/` is imported by exactly one of `main.js`, `detail.js`, or
another `viewer/js` module — there is **no** unreferenced module (see D).

---

## A. Feature inventory

52 user-visible features. Status key: **IMPLEMENTED** / **PARTIAL** (works, with a
named gap) / **STUB** (markup or export exists, no behaviour) /
**WIRED-BUT-UNREACHABLE** (code is correct and connected, but no path in the
shipped tree can reach it).

### A.1 Cameras and movement

| # | Feature | file:line | What the user can do | Status |
|---|---|---|---|---|
| 1 | Fly camera | `cameras.js:14`, `main.js:4618` | WASD/QE/Shift/Alt, wheel-dolly, drag-look, envelope clamp | IMPLEMENTED |
| 2 | Walk mode | `collision.js:161`, `main.js:4898` | `V`; gravity, jump on Space, grid AABB collision, roof standing | IMPLEMENTED |
| 3 | Walk-mode entry prompts | `main.js:5259` | contextual "E to enter `<file>`" / "E to enter City Hall" | IMPLEMENTED |
| 4 | Orbit mode | `cameras.js:188`, `main.js:4901` | `O`; auto-lap, Space toggle, own WASD/QE bindings (`main.js:4539`) | IMPLEMENTED |
| 5 | Orbit prompt | `main.js:4522` | tells the reader the camera is moving on its own | IMPLEMENTED |
| 6 | Plan / top view | `cameras.js:405`, `main.js:4714` | `P` or the titlebar button; pan, wheel-zoom, folder arrows, fog lift, fov ease | IMPLEMENTED |
| 7 | Plan-view re-frame | `main.js:4910` | `R` frames the whole plan without leaving orbit/top | IMPLEMENTED |
| 8 | Mouse capture | `main.js:4595` | `F` captures the pointer, crosshair HUD state, `Esc` releases | IMPLEMENTED |
| 9 | Interior mode | `interior.js:157`, `main.js:4718` | `E` on a building; walk a room scaled to that building, read source on the wall | **PARTIAL** — see note 1 |
| 10 | Interior floor stepping | `main.js:4956`, `interior.js:474` | `[` / `]` change floor; plates re-tint, walls re-render | IMPLEMENTED |
| 11 | Flight transitions | `cameras.js:584`, `main.js:4835` | eased pose flights on every teleport; `adoptFlightArrival` hands the pose back | IMPLEMENTED |
| 12 | Reduced-motion hard switch | `main.js:66` | kills camera easing, beacon blink, auto-tour advance; tour starts paused | IMPLEMENTED |

> **Note 1 (interior).** `main.js:5235-5255` is an in-source MEASURED DEFECT that
> is explicitly *not* fixed: `driveInterior` calls `interior.look(walk.yaw,
> walk.pitch)` every frame, substituting the outside walk camera's aim for the
> interior camera's own framing. Entering mid-flight inherits the flight
> orientation, so the reader can be pointing at the ceiling. The comment names
> the fix (the interior needs its own yaw/pitch) and says it needs a decision
> about the input model. Until then interior mode is PARTIAL, not broken.

### A.2 Colour, lenses and the key

| # | Feature | file:line | What the user can do | Status |
|---|---|---|---|---|
| 13 | Colour lens dropdown | `index.html:106`, `main.js:3360` | 18 lenses in 5 optgroups; re-tints every instance and the minimap | IMPLEMENTED |
| 14 | Guide's mirrored lens | `index.html:71`, `main.js:3464` | the same 18 lenses inside "Read the city", kept in step | IMPLEMENTED |
| 15 | Territory author pickers | `index.html:137` + `index.html:72`, `main.js:3409` | two synced `<select>`s, shown only while the territory lens is active | IMPLEMENTED |
| 16 | Lens key with live counts | `main.js:2116` | per-band chips counted over the buildings **in view** | IMPLEMENTED |
| 17 | Ground lens key | `city.js:2512`, `main.js:2251` | the same bands printed as labels on the ground beside City Hall | PARTIAL — bands only; no scale bar, no north mark |
| 18 | Lens persistence | `main.js:3443` | last lens restored from `localStorage`, validated against the live `<option>` list | IMPLEMENTED |
| 19 | Filter ghosting | `city.js:2444` / `:2528` | non-matches go translucent; matches keep full colour and lit windows | IMPLEMENTED |

### A.3 Search, filters and the query language

| # | Feature | file:line | What the user can do | Status |
|---|---|---|---|---|
| 20 | Query language | `facets.js:666`, `main.js:2897` | 28 numeric words, 34 flag words across two bitmasks, 14 colon tokens, `grade:`, `under:`, `similar:`, `sort:`, `OR`, `-`, quoting | IMPLEMENTED |
| 21 | Column-drift guard | `facets.js:317` | a query word pointing at a column the build does not carry **throws** rather than answering "nothing matches" | IMPLEMENTED |
| 22 | Filter result list | `main.js:2698`, `index.html:104` | the *which*, ranked, ≤50, arrow-key navigable, Enter flies | IMPLEMENTED |
| 23 | Filter summary | `main.js:2660` / `:2679` | "N files · M lines · in K districts", 250 ms settle so a typist hears one sentence | IMPLEMENTED |
| 24 | Query warnings | `facets.js:467`, `main.js:2973` | "sort:bogus is not a word this build can order by" is appended, not substituted | IMPLEMENTED |
| 25 | Facet chips | `main.js:3141` | specials, archetypes, languages, grades, zones, named definitions, zombies | IMPLEMENTED |
| 26 | Histogram chips | `main.js:3090` | 9 dimensions × 3 repository-relative percentiles, each one click | IMPLEMENTED |
| 27 | Generated filter help | `main.js:3028` | `#filter-help-body` is built from `facets.js::HELP` + the bitmaps, so it cannot drift from the parser | IMPLEMENTED |
| 28 | Go-to palette | `palette.js:155`, `main.js:2264` | Ctrl+K or `/`; fuzzy subsequence match over every district and every `index.json` row | IMPLEMENTED |
| 29 | Palette row metadata | `palette.js:381` | each row says size, floors, folder grade, the signals that cost it points, recency | IMPLEMENTED |
| 30 | Palette two-rank debounce | `palette.js:238` | cheap rank per keystroke, full fuzzy walk 240 ms later | IMPLEMENTED |

### A.4 City guide, health and the legend

| # | Feature | file:line | What the user can do | Status |
|---|---|---|---|---|
| 31 | City guide, three tabs | `main.js:2393`, `main.js:2440` | Read the city / Health / Filter, with a real tablist, roving tabindex, ←→/Home/End | IMPLEMENTED |
| 32 | Legend rows and switches | `main.js:187` (32 rows), `main.js:727` | 53 legend entries + 4 form rows; three switch kinds (archetype / mesh / option / overlay) | PARTIAL — see note 2 |
| 33 | Legend row explanation | `main.js:747` | click the name/chip/short line to expand the analyzer's own description | IMPLEMENTED |
| 34 | Legend "Highlight" | `main.js:470` | one click filters to exactly the buildings the row names | IMPLEMENTED (but see D.3) |
| 35 | Guide reset | `main.js:837`, `index.html:79` | "Show every layer" reappears only when something is off | IMPLEMENTED |
| 36 | Orientation brief | `main.js:907` | what the repo is, where to start, who to ask, what to fear; clickable | IMPLEMENTED |
| 37 | Blind-spot card | `main.js:1014` | which measurements the analyzer switched off, and why, stated up front | IMPLEMENTED |
| 38 | Health tab: 18 signal cards | `main.js:1096`, `main.js:1244` | hotspots, oversized, cycles, knowledge, orphans, violations, untested, complexity, drift, impact, bug-prone, defects, rising, hubs, clones, hidden coupling, debt, codes | IMPLEMENTED |
| 39 | "Fix this first" worklist | `main.js:1895` | one ranked order for the whole repository, each row a sentence about *that* file | IMPLEMENTED |
| 40 | Health extra cards | `main.js:1501/1582/1642/1710/1936` | delta, folder dependencies, main-sequence A/I scatter, harbour, census | IMPLEMENTED |
| 41 | Filter-scoped recounts | `main.js:1451`, `main.js:1347` | delta + census recount over the current filter, labelled as such | PARTIAL — only 2 of 20 cards |
| 42 | LOD disclosure | `main.js:1231` | "N of these files stand outside the current view, so their potholes are not drawn" | IMPLEMENTED |
| 43 | CSV export | `main.js:1406` | every file in the repository, with flag bits spelled out, to a spreadsheet | IMPLEMENTED |
| 44 | "What was cut" caps audit | `main.js:514` | analyzer caps + viewer's per-cluster prop budgets, kept/dropped/in what order | PARTIAL — rendered in the guide list, not on the plaza (Z-285) |
| 45 | Guide show/hide | `main.js:2427`, `index.html:40` | `L` or the titlebar button folds the guide | IMPLEMENTED |

> **Note 2 (legend group headings) — ROOT CAUSE of a known sibling issue.**
> The legend renders **18 group headings for 7 groups**. The cause is
> `main.js:617-624`:
> ```js
> let group = null;
> for (const entry of manifest.legend || []) {
>   const heading = entry.group || 'Signals';
>   if (heading !== group) { list.append(groupHeading(heading)); group = heading; }
> ```
> `group` holds only the **previous** heading, so the guard is "changed since
> last row", not "not yet seen". `analyzer/emit.py:48` (`LEGEND_SPEC`) is **not
> group-sorted**: its 53 rows fall into 18 contiguous runs over 7 groups
> (`Size & shape, Ground, Construction & time, People, Civic, Health, Structure,
> People, Construction & time, Structure, Health, Structure, Construction & time,
> Structure, People, Health, Structure, Construction & time`). So the viewer
> emits a heading per run. The fix belongs in the viewer (a `Set` of seen
> headings, or one grouping pass) — re-sorting the emitter would be the wrong
> layer, since the viewer's loop must not depend on the order of an array it does
> not own.

### A.5 Selection, inspector, notes, City Hall, detail

| # | Feature | file:line | What the user can do | Status |
|---|---|---|---|---|
| 46 | Hover | `main.js:4260`, `main.js:4208` | outline + district/region ground marker + tooltip, rate-limited by city size | IMPLEMENTED |
| 47 | Click to inspect | `main.js:4452` | building, district, region, or City Hall; click-void clears | IMPLEMENTED |
| 48 | Selection overlay | `main.js:3562`, `selection.js` | import lines, co-change rings, flood map, hidden-coupling arcs, clone links, district/region arcs — for the selection only | IMPLEMENTED |
| 49 | Relationship key | `main.js:3675` | one row per relationship type, "N of M drawn" when a budget bit | IMPLEMENTED |
| 50 | Folder focus fade | `main.js:2953` | selecting a folder ghosts everything outside it, exactly as a filter ghosts non-matches | IMPLEMENTED |
| 51 | Inspector | `inspector.js:633` | 9 building sections, 6 district, 2 region; explains rather than lists | IMPLEMENTED |
| 52 | Inspector accessibility wiring | `main.js:3310`, `main.js:3268` | focus moves in on open and back on close; `#hud-live` announces the selection | IMPLEMENTED |
| 53 | Notes | `notes.js:49`, `main.js:7997` | per-file and per-folder notes, localStorage, 3D pink pins, JSON export/import | IMPLEMENTED |
| 54 | Notes card | `main.js:2007` | lists notes, resolves folder notes against districts, fly-to, import errors | IMPLEMENTED |
| 55 | City Hall panel | `tour.js:21`, `main.js:8136` | the repository report card: grades, folder tables, DSM, main sequence, risk lists | IMPLEMENTED |
| 56 | City Hall teleport | `tour.js:158/185/449/560/615` | every row flies the camera; the main-sequence chart's dots are buttons | IMPLEMENTED |
| 57 | City Hall landmark | `city.js:3183` | the plaza, the colonnade, the main-sequence plane, the census legend, the quay | IMPLEMENTED |
| 58 | Detail overlay (in-page) | `main.js:3224`, `detail.js:140` | "Open details ↗" reuses the already-loaded `CitySource`; no second fetch | IMPLEMENTED |
| 59 | Standalone `detail.html` | `detail.html:1`, `detail.js:529` | a shareable report page with its own unlock form and BroadcastChannel fly-to | **WIRED-BUT-UNREACHABLE** — see note 3 |
| 60 | BroadcastChannel fly-to | `main.js:3240`, `detail.js:22` | clicking a co-changed file in the overlay/detail page flies the main window | PARTIAL — the channel is never `close()`d, and both files hold separate instances |
| 61 | Grade badges + masts | `main.js:264`, `labels.js:240` | a folder's A–F letter on its map label, on its plate, and as ten masts in 3D | IMPLEMENTED |
| 62 | Debt pins on selection | `main.js:3550`, `city.js:3339` | marker-word plaques on the selected building's real footprint; taken away on every selection-ending path | IMPLEMENTED |
| 63 | Minimap | `minimap.js:65`, `main.js:2319` | the whole plan, lens-tinted, with matches, notes, selection, grades, City Hall, flow arrows, view cone | IMPLEMENTED |
| 64 | Minimap gestures | `minimap.js:346/356/400` | click flies, drag scrubs, Shift-click frames a folder, arrows pan, Enter flies, wheel zooms the map | IMPLEMENTED |
| 65 | Minimap zoom/collapse | `minimap.js:170/152` | 1×–8×, follows the camera near the edge; `M` or the button folds to a pill | IMPLEMENTED |
| 66 | Map labels | `labels.js:92`, `main.js:2207` | region/district/street names + grade badges, re-chosen at 10 Hz, re-projected every frame | IMPLEMENTED |
| 67 | Streamed districts | `stream.js:13`, `main.js:8065` | fetch on approach, release behind, 20 000-building cap, impostors beyond | IMPLEMENTED |
| 68 | Three LOD tiers | `shapes.js:72/112`, `city.js:1410` | near painted massing, mid reduced form, far box; per-district budget | IMPLEMENTED |
| 69 | Time of day / dusk | `sky.js:93`, `main.js:4850` | `#time` 0–24: moving sun, gradient sky, fog, and the lit-window switch that only matters at night | IMPLEMENTED |
| 70 | Lit windows slider | `main.js:4864`, `city.js:4064` | scales every building's window glow independently of the sun | IMPLEMENTED |
| 71 | History slider + playback | `main.js:3891`, `main.js:3863` | scrub the repository's history; ▶ replays 12 s; frame-coalesced so a drag is not 60 rebuilds/s | IMPLEMENTED |
| 72 | Saved view link | `views.js:35/52`, `main.js:3975` | camera, filter, lens, author, selection, History and plan mode in the URL hash; validated on read | IMPLEMENTED |
| 73 | Vault unlock | `main.js:5004`, `vault.js:222` | `U` opens the panel; PBKDF2 310k + AES-256-GCM; labels swap in place, geometry untouched | IMPLEMENTED |
| 74 | Locked-city addresses | `loader.js:92`, `vault.js:38` | deterministic procedural addresses while locked, stable across reloads | IMPLEMENTED |
| 75 | Vault disclosure | `vault.js:140` | "What the lock hides, and what it does not" — scope, cipher, AAD, what stays plaintext | IMPLEMENTED |
| 76 | Boot error reporter | `index.html:295-326` | a failed module graph, a failed fetch or an unhandled rejection becomes a red panel, not "loading…" forever | IMPLEMENTED |
| 77 | Self-test harness | `main.js:5377` | `?selftest=1` drives every interactive surface; `bounded()` per step; `complete`/`stoppedAt` so a short run is never green | IMPLEMENTED |
| 78 | Benchmark | `main.js:5098` | `?bench=1` 60-frame sweep, draw calls, triangles, hover instances, honest about virtual time | IMPLEMENTED |
| 79 | `window.zion` handle | `main.js:8192` | the debug/capture surface `tools/verify_city.mjs` reads | IMPLEMENTED |
| 80 | Canvas text digest | `index.html:22`, `inspector.js:260` | `role="img"` + `aria-label` + a visually-hidden description + a full document digest | IMPLEMENTED |
| 81 | Keyboard shortcuts | `main.js:4873`, `index.html:262` | 16 bindings; every `<select>` and text field in the HUD stops propagation so a picker never moves the camera | IMPLEMENTED |
| 82 | Tour | `tour.js:995`, `tour.js:1105` | `T` start/stop, `N` next stop, `K` pause, closed Catmull-Rom circuit, dwell/travel segments, district highlight, progress bar | PARTIAL — captions name the folder and its signals but never a file, and are not README captions (J5, Z-305) |
| 83 | Tour spotlight | `tour.js:1082`, `tour.js:1315` | per-district "the one to look at" sentence, composed on announce | IMPLEMENTED |
| 84 | Prompt line | `main.js:2532` | one contextual hint strip; tour hints live inside the tour panel so they cannot cover Pause | IMPLEMENTED |

> **Note 3 (`detail.html` reachability) — ROOT CAUSE of a known sibling issue.**
> `inspector.js:720-728`:
> ```js
> if (typeof this.onOpenDetail === 'function') { this.onOpenDetail(...); return; }
> const query = ... `?b=${id}` : `?d=${id}`;
> window.open(`detail.html${query}`, '_blank');
> ```
> `main.js:3229` assigns `context.inspector.onOpenDetail` unconditionally, so the
> `window.open` line **cannot run in the shipped tree**. The standalone page — a
> whole shipped document with its own unlock form, its own `BroadcastChannel` and
> its own `CitySource` — is reachable only by hand-typing a URL. The
> `?b=`/`?d=` string that never gets built is also the only place the *contract*
> for those parameters is written down, which is why the NaN handling below has
> no test.

### A.6 HUD markup with no JS handler / handlers with no HUD control

**Markup with no JS reference (all benign, none a broken control).** A
cross-check of all 47 `id=` values in `index.html` against every reference in
`viewer/js/` found these with no JS reference at all:

| id | index.html:line | Verdict |
|---|---|---|
| `scene-description` | `index.html:25` | referenced by `aria-describedby` at `index.html:24` — correct |
| `titlebar`, `titlebar-text` | `index.html:33/34` | CSS layout only |
| `guide-colour` | `index.html:69` | CSS layout only |
| `guide-filter` | `index.html:83` | CSS layout only |
| `tour-head`, `tour-progress` | `index.html:181/186` | CSS layout only |
| `crosshair` | `index.html:223` | CSS `pointer-lock` state only |
| `guide-tab-read/health/filter` | `index.html:53-55` | reached by template literal, `main.js:2395` |
| `minimap-canvas` | `index.html:204` | reached by `root.querySelector('canvas')`, `minimap.js:90` |
| `palette-results` | `index.html:216` | reached by `root.querySelector('ol')`, `palette.js:172` |
| `detail-passphrase` | `index.html:173` | read by `new FormData(vaultForm)`, `detail.js:512` |

**Handler with no HUD control:** `highlightQuery` (`main.js:757`) — see D.3.
**Unreachable branch with a HUD control:** `inspector.js:727-728` — see note 3.

---

## B. Roadmap status

### B.1 `docs/VISUALIZATION_ROADMAP.md` — third layer (tracks F–K), "Shipped in this layer"

All nine are **IMPLEMENTED**.

| Item | Verdict | Evidence |
|---|---|---|
| F1 blast radius | IMPLEMENTED | `selection.js::blastRadius`; `main.js:3594`; lens `impact` at `index.html:116`; Health list `main.js:1134` |
| F2 fire record / bug-prone | IMPLEMENTED | `main.js:1138`; `LEGEND_KEYS.bugprone` `main.js:241`; smoke prop `parts/structure.js` |
| F3 written-down debt | IMPLEMENTED | `LEGEND_KEYS.debt` `main.js:242`; `city.js:2250`; `main.js:1162` |
| G1 main sequence | IMPLEMENTED | `main.js:1642` renderZonesCard + `main.js:1672` mainSequencePlot; `city.js:2173` |
| G2 building codes | IMPLEMENTED | `LEGEND_KEYS.codes` `main.js:243`; `main.js:1166` |
| H1 the harbour | IMPLEMENTED | `main.js:1710` renderHarbourCard; `city.js::_addHarbour` |
| I1 census | IMPLEMENTED | `main.js:1936` renderCensusCard |
| R ground overlay lift | IMPLEMENTED | `city.js:189` `GROUND_LIFT` exported once; `selection.js` reads it |

### B.2 `docs/VISUALIZATION_ROADMAP.md` — the 24 "suggested next" items (F4–K3)

| Item | Verdict | Evidence / gap |
|---|---|---|
| F4 prefab clones | PARTIAL | `is:clone` (`facets.js:44`), `LEGEND_KEYS.clones` overlay (`main.js:257`), Health pair list (`main.js:1154`) all ship. The "matching roof beacon" is not built — no cluster in `city.js:930` PROP_PREFIXES reads the clone bit |
| F5 which floor is on fire | PARTIAL | `testedFloors`/`untestedRiskyFloors` tint interior plates (`interior.js:15`, `main.js:463`) and are named in the report (`detail.js:283-290`). No per-floor `git log -L` heat |
| **F6 change-set blast radius** | **NOT DONE** | `impact` is per file only; no union over `--compare REV`'s changed set anywhere in `viewer/js/` |
| **F7 temporal coupling strength** | **NOT DONE** | rings graded by count against the busiest pair (`selection.js`), which the roadmap itself records as "still open" |
| **G3 front doors** | **NOT DONE** | no `__init__`/`__all__`/re-export analysis reaches the viewer; no legend row |
| **G4 zoning by role** | **NOT DONE** | `mainSequence` zones exist, but `rules.json` role tags (`domain`/`adapter`/`ui`/`infra`) are never read by `viewer/js/` |
| **G5 stable dependencies principle** | **NOT DONE** | no stable→unstable edge flag in `facets.js::FLAG_BITS` (`:14`) or `FLAG_BITS2` (`:58`) |
| G6 package cohesion | PARTIAL | district cohesion ships (`LEGEND_KEYS.cohesion` `main.js:254`, `detail.js:373`); the "two districts that only talk to each other" half does not |
| H2 the waterfront | IMPLEMENTED | `main.js:1710`; `LEGEND_KEYS.externals` `main.js:221` |
| **H3 more manifests** | **NOT DONE** | `go.mod`/`Cargo.toml`/`pom.xml`/`Gemfile` are never read by `viewer/js/`; the report says so at `analyzer/deps.py` |
| **H4 civic infrastructure** | **NOT DONE** | no utility/station prop cluster; Dockerfiles and CI workflows are ordinary warehouses |
| **H5 lockfile age** | **NOT DONE** | no network path in the viewer; nothing renders a pinned version |
| I2 census in City Hall + report | PARTIAL | colonnade ships (`city.js:3186` region) and the Health sparkline (`main.js:1936`); the report half and the `--fail-on` slope do not |
| **I3 ghost footprints** | **NOT DONE** | `delta.removed` is counted and named in prose (`main.js:1511`); no geometry reserves a removed file's plot. Grep-verified: no `removed`-driven cluster in `city.js` |
| **I4 before/after split view** | **NOT DONE** | one `CityMesh` at a time; `main.js:2584` `rebuildCity` takes a single building list |
| **I5 growth rings** | **NOT DONE** | no per-file lines-over-time series reaches `viewer/js/` |
| **J1 symbol search over floor names** | **NOT DONE** | `palette.js` candidates are districts + `index.json` paths only (`main.js:2277-2297`); floors are not indexed for search |
| J2 2D minimap | IMPLEMENTED | `minimap.js:65` |
| **J3 per-floor facade bands** | **NOT DONE** | one `storeys` float per building (`city.js:906` region) reaches the shader; there is no per-floor attribute and no data texture |
| **J4 colour-blind-safe palettes + PNG snapshot** | **NOT DONE** | no palette alternative in `city.js::ARCHETYPE_COLORS`; `main.js:1406` exports CSV only |
| J5 newcomer's tour | PARTIAL | the tour ships (`tour.js:995`); captions are `districtCaption` (`tour.js:864`), a ladder of auto-derived counts. No README captions, and the route samples districts by size (`tour.js:1038`) rather than entry points → downtown → foundations → hotspots |
| **K1 Conway check** | **NOT DONE** | author clusters are never computed in the viewer |
| **K2 review latency / PR size** | **NOT DONE** | no hosted-git export reaches `viewer/js/` |
| **K3 coverage import** | **NOT DONE** | test links are heuristic (`analyzer/testmap.py`); no `coverage.xml`/`lcov.info` path exists in the viewer |

**NOT DONE in B.2: 17 of 24.**

### B.3 `docs/VISUALIZATION_ROADMAP.md` — next layer (A–E, tracks, R rows)

All eighteen A1–E18 items are **IMPLEMENTED** (import list `loader.js:134`,
overlay `selection.js`, History `main.js:3891`, trends `inspector.js`, saved views
`views.js:35`, notes `notes.js:49`, query words `facets.js:92-247`, lens key
`main.js:2116`, contact shadows `city.js` plinth-shadow cluster, inspector charts
`inspector.js`, map labels `labels.js:92`).

| R row | Verdict | Evidence |
|---|---|---|
| R focus fade (S14) | IMPLEMENTED | `main.js:2953`, `main.js:3650` |
| R lens key with per-band counts | IMPLEMENTED | `main.js:2116` |
| R contact shadows under plinths | IMPLEMENTED | `city.js` plinth-shadow cluster, one draw call |
| R inspector charts | IMPLEMENTED | `inspector.js` author-share bar, floor-size bars, trend chart |
| R map labels, bigger borough wins | IMPLEMENTED | `labels.js:205` rank, `labels.js:210` weight tiebreak |
| **R hover dims unrelated districts** | **NOT DONE** | explicitly "Not built" in the doc; `applyHover` (`main.js:4260`) only sets a highlight strength, no district dim |

**NOT DONE in B.3: 1 of 24.**

### B.4 `docs/VISUALIZATION_ROADMAP.md` — original S1–S19

| Item | Verdict | Evidence / gap |
|---|---|---|
| S1 age foundation | IMPLEMENTED | `main.js:3795` `historyDate`; `flags.age` gates `LEGEND_KEYS.new_construction` |
| S2 scaffolding | IMPLEMENTED | `shapes.js:35` `scaffoldingGeometry`; `LEGEND_KEYS.new_construction` `main.js:195` |
| S3 era | IMPLEMENTED | lens `era` at `index.html:122`; `LENS_BANDS.era` in `city.js` |
| S4 activity heat | IMPLEMENTED | `city.js:2382` `setBeaconPulse`; `LEGEND_KEYS.heat` `main.js:197` |
| S5 district ground heat | IMPLEMENTED | district `heat` read at `detail.js:362`; lens `heat` |
| S6 co-change pairs | IMPLEMENTED (revised twice) | ground rings as a *selection* overlay (`LEGEND_KEYS.skybridges` → `cochange-rings`, `main.js:206`) **and** a named "Changes together with" list in the report (`detail.js:320`). The doc still says the arc "was removed on user feedback" — that is now stale |
| S7 time-lapse | IMPLEMENTED (revised) | History slider `main.js:3891` + playback `main.js:3863` |
| S8 downtown | IMPLEMENTED | `LEGEND_KEYS.downtown` `main.js:205`; lens `downtown` |
| S9 floors that mean something | IMPLEMENTED | `interior.js:15` `plateColour` by kind + complexity; entrypoint star `detail.js:295` |
| S10 complexity bracing | IMPLEMENTED | `LEGEND_KEYS.complexity` → `cross-bracing`, `main.js:213` |
| S11 underground utilities | PARTIAL | import lines are selection-only (`main.js:3578`, `selection.js`), as the doc's own revision says. There is **no** tunnel/below-street geometry anywhere in `viewer/js/` |
| S12 bus-factor-1 | IMPLEMENTED | `LEGEND_KEYS.sole_tenant` → corner flags, `main.js:200` |
| S13 nested plots | IMPLEMENTED | `main.js:2212` regions, `city.js` plinths, `labels.js:156` distance rules, 4 road classes |
| S14 drill-down / breadcrumb | PARTIAL | `Inspector.showRegion` (`inspector.js:1939`), sub-folder chips (`detail.js:479`), the focus fade — all ship. **The HUD breadcrumb does not exist** (no `#breadcrumb` in `index.html`), and `orbitAround` returns immediately unless already in orbit mode (`main.js:4480`), so clicking a region plinth from fly mode opens the panel and *does not move the camera* |
| S15 facet index | IMPLEMENTED | `loader.js:147` `index()`; `facets.js:210` `columnIndex` |
| S16 filter bar | IMPLEMENTED | `main.js:3337`; far beyond the spec (sort, similar, grade, under) |
| S17 colour lens | IMPLEMENTED | `index.html:106`; `city.js:2400` `recolour` |
| S18 facet chips | IMPLEMENTED | `main.js:3141` |
| S19 detail window | PARTIAL | the report (`detail.js:140/340`) and the in-page overlay ship. **Not built:** the lasso/rectangle-select extension, the district mini 3D render, floor rows clickable to their exact source slice (`detail.js:293-309` renders the rows as plain `<div>`s), the centrality *component* breakdown (`detail.js:176-180` prints a percentile and a boolean), the authors bar chart on the detail page |

**NOT DONE in B.4: 0 of 19 (3 PARTIAL).**

### B.5 `docs/VISUALIZATION_ROADMAP.md` — the 8 "suggestions not yet built" and gaps G1–G11

Suggestions: items 1, 2, 3, 5 are **IMPLEMENTED** (main sequence, harbour, debt,
Z-233 floor payload). **NOT DONE:** item 4 (coverage import = K3), item 6 (front
doors = G3), item 7 (review latency = K2), item 8 (ghost footprints = I3).

Gaps still open per the doc's own annotations: **G6** (interned text still gates
name/path filters), **G7** (all four `aTraits` slots used), **G8** (floor detail
lacks the fields S9/S10 would want), **G10** (every legend entry needs the full
flag chain — now enforced by `tests/test_third_layer.py::MirrorTests`), **G11**
(the self-test total is stated in four places — now gated by
`python3 zion.py selftest --check`). G1, G2, G3, G4, G5, G9 are resolved.

**NOT DONE in B.5: 4 + 5 = 9.**

### B.6 `docs/FEATURES.md` — the 71 items whose `Where` is `viewer/`

71 of the 133 items are viewer-scoped. The doc's own `Status` column says 10
`done` / 61 `todo`, but **the doc is a month stale and its `file:line` references
have moved**, so every item was re-verified against the tree. The doc's stated
rule is that `done` requires the *named* acceptance artefact to exist; the
verdicts below are about the **feature**, and the named-check gap is called out
where it matters.

**Landed since the doc was written (the doc still says `todo` — do not
re-implement these): 18 items.**

| Item | Feature verdict | Evidence it is in the tree |
|---|---|---|
| Z-200 / Z-299 / Z-315 | PARTIAL | `main.js:514` `renderCapsAudit` renders `manifest.caps` + `city.propCaps`; the named `check('caps-disclosure-rendered')` / `check('caps-card')` are still absent |
| Z-217 | IMPLEMENTED | `facets.js:496-511` consults `flagBit` **before** `DERIVED`; the path-prefix bug is gone (`facets.js:798` reads the `path` column) |
| Z-230 | IMPLEMENTED | `LEGEND_KEYS.import_depth` exists at `main.js:234` — the row the item asked for |
| Z-274 | IMPLEMENTED | `2166136261`/`16777619` now appear only in `facade.js:56-59`; `main.js:37` imports `hash32`/`stableHue` |
| Z-275 | IMPLEMENTED | `GROUND_LIFT` declared once (`city.js:189`); `LIFT` table at `city.js:206` used by every call site |
| Z-276 | IMPLEMENTED | `city.js:1591` computes `base` and `city.js:1610` uses it: `matrix.setPosition(x, base, z)` |
| Z-277 | PARTIAL | plates ship (`city.js:1993` `this.streetPlates`, consumed at `main.js:2253`) under the check name `street-name-plates`; the `LEGEND_SPEC`/`LEGEND_KEYS` `street_names` row pair is still absent |
| Z-286 | IMPLEMENTED | `interior.js:234` `_sizeRoom`, `:105` `ROOM_LIMITS`, `:128` `cutReport`, `:402` the wall plate |
| Z-288 | IMPLEMENTED | `inspector.js:654` now declares `this.districtForId = null`; `main.js:8118` assigns it |
| Z-291 | IMPLEMENTED | `shapes.js:72` `MID_BUILDERS`, `city.js:1562` the `-mid` tier |
| Z-293 | IMPLEMENTED | `facets.js:92` `DERIVED` consulted after `flagBit`; `:1033` `is:debt`/`is:todo` alias to the bit |
| Z-294 | IMPLEMENTED | `facets.js:626` `similarPredicate`; `main.js:2907` passes the selection |
| Z-296 | IMPLEMENTED | `facets.js:798` reads the `path` column for the `.github/workflows/` chip |
| Z-297 | IMPLEMENTED | `facets.js:317` `assertQueryColumns` + `:256` `ColumnDriftError` |
| Z-303 | IMPLEMENTED | same as Z-288 |
| Z-306 | IMPLEMENTED | `SIGNAL_NAMES` at `tour.js:742`, imported by `palette.js:30`; every `innerHTML` interpolation in `tour.js` now routes through `escapeHtml` (`tour.js:720`) |
| Z-307 | IMPLEMENTED | `minimap.js:33` imports `LINK_CSS`/`MAP_STYLE`; `:433` `_panelColour` and `:453` `_gradeColours` read the sheet at paint time |
| Z-308 | IMPLEMENTED | `minimap.js:187` `_size()` is a pure read; `:209` `_measure()` is the only place the backing store is reallocated |
| Z-309 | IMPLEMENTED | `palette.js:101` `kindRank`; `:381` `_meta` |
| Z-310 | IMPLEMENTED | `notes.js:30` `FOLDER` scope, `:33` `safeKey`, `Object.create(null)` store |
| Z-311 | IMPLEMENTED | `index.html:22-30` `role="img"` + `aria-label` + `#scene-description`; the digest in `inspector.js` |
| Z-312 | IMPLEMENTED | `vault.js:82` `vaultDisclosure`, `:140` `renderVaultDisclosure` mounted by the `Vault` ctor (`:232`) |
| Z-217/293/295/297 already `done` | — | — |

**Genuinely NOT DONE (24 items) — the real viewer backlog:**

| Item | One-line gap |
|---|---|
| Z-202 | fifteen shared prop budgets and the anonymous `60000` at `city.js:3808` |
| Z-234 | no "which folders does nothing reach" card anywhere in `main.js`/`tour.js` |
| Z-265 | `rebuildCity` (`main.js:2584`) still rebuilds all 8 archetypes × 3 tiers × 32 clusters and a fresh `CollisionGrid` for one switch |
| Z-266 | `refreshResident()` is still called unconditionally every frame (`main.js:5212`) and is still `async` |
| Z-267 | `makeMassingDepthMaterial` (`facade.js:462`) still returns a new material per mesh (`city.js:1569/2198/2247`) and `disposeGroup` (`main.js:2568`) still never disposes it |
| Z-268 | `regionLevelAt` is still a linear scan of `regions` per point, called per street segment |
| Z-269 | `countFor` (`main.js:328`) still compiles and walks all of `index.json` on every call, with no memo |
| Z-270 | `palette.js:201` still re-materialises every candidate on every `open()` |
| Z-272 | no on-the-ground marker for a building demoted to the far tier |
| Z-278 | `impact`/`impactFolders` are still prose-only; no lane geometry |
| Z-279 | `importInDegree`/`importsOut` are still panels-only; no service alleys |
| Z-280 | `b.became` is still `join(', ')`; no roofline plates |
| Z-281 | still one `storeys` float per building; no packed per-floor attribute |
| Z-282 | still one binary red flag / gold pennant; no ownership column |
| Z-283 | `codeViolations.length` is still tested instead of its members; `debtMarkers`' marker word is still discarded |
| Z-284 | no `size` lens, no `LENS_BANDS.size`, no `size` `<option>` |
| Z-285 | the caps board is in the guide list, not on the plaza |
| Z-287 | `main_sequence` (`main.js:216`) and `abstractness` (`main.js:258`) are still `kind: null`; no per-district A/I mark |
| Z-292 | no risk number on a region plinth |
| Z-301 | the inspector still prints the same number in three sections |
| Z-304 | the debt-marker list is still uncapped (`city.js:333` `MAX_DEBT_PINS = 8`); the note editor's container is still settled by comment, not contract |
| Z-327 | the self-test harness's own failure modes are untested (`bounded()` exists at `main.js:5317` but nothing asserts it) |
| Z-331 | the published counts and line references are still ungated (only the self-test total is) |
| Z-332 | the committed measurements and the vendor pin are still not reproducible |

**PARTIAL (5):** Z-215 (interior guards `building.source ? … : ''` at
`interior.js:187`, but a dangling path from `--no-source` still throws out of the
un-caught `handleEnter` chain at `main.js:4954`), Z-298 (only the delta and census
cards recount, `main.js:1350`), Z-289 (the lens key is printed; **no scale bar, no
north mark**, and no `LEGEND_KEYS.survey_marks` row), Z-300 (`FLAG_BITS2` reaches
`facets.js`, `main.js:3182` and `palette.js:97`, but not the inspector or the
legend), Z-328 (`keys-covers-legend` exists at `main.js:6142`; there is no mirror
check for `FLAG_BITS2`/`FLAG_ALIASES`/`EXTRA_TERMS`).

**Unverified (8)** — items whose `Where` cites the viewer but whose fix is
elsewhere, which I could not settle inside the viewer scope: Z-203, Z-206, Z-211,
Z-222, Z-228, Z-229, Z-235, Z-238.

**NOT DONE in B.6: 24 of 71.**

### B.7 Roadmap totals

| Source | Items | IMPLEMENTED | PARTIAL | NOT DONE |
|---|---|---|---|---|
| `VISUALIZATION_ROADMAP.md` third layer | 9 | 9 | 0 | 0 |
| `VISUALIZATION_ROADMAP.md` F4–K3 | 24 | 2 | 5 | 17 |
| `VISUALIZATION_ROADMAP.md` A–E + R | 24 | 23 | 0 | 1 |
| `VISUALIZATION_ROADMAP.md` S1–S19 | 19 | 16 | 3 | 0 |
| `VISUALIZATION_ROADMAP.md` suggestions + gaps | 13 | 0 | 4 | 9 |
| `FEATURES.md` viewer-scoped | 71 | 41 | 5 | 24 |
| **Total** | **160** | **91** | **17** | **51** |

---

## C. Robustness risks

Ordered by expected damage.

### C.1 Unvalidated JSON from the emitted city

| # | file:line | Risk |
|---|---|---|
| C1.1 | `loader.js:58-67` | **`decodeStrings` trusts a file-supplied `count`.** `view.getUint32(8, true)` feeds `new Array(count)` and a `count`-iteration loop with **no upper bound and no `offset` bounds check**. A truncated or hostile `strings.bin` makes `getUint32` throw a `RangeError`, or makes `new Array(0xFFFFFFFF)` throw — either way the whole viewer dies at boot rather than reporting a bad file. This is the one place untrusted bytes are turned into an allocation size with no ceiling. |
| C1.2 | `loader.js:35`, `:44`, `loader.js:250/259/262` | Every `response.json()` / `JSON.parse` result is trusted wholesale. There is no schema check anywhere in `viewer/js/`; `assertQueryColumns` (`facets.js:317`) is the closest thing and only checks *column names*, not values or types |
| C1.3 | `main.js:8175-8176` | `camera.far = manifest.camera.far; camera.fov = manifest.camera.fov;` with **no guard**, immediately after `main.js:4695` which *does* guard the same field (`manifest.camera ? manifest.camera.fov : 60`). A manifest with no `camera` throws; one with a partial `camera` writes `undefined` into the projection matrix and every frame is NaN |
| C1.4 | `main.js:7992-7993` | `maxHeightOf` does `Math.max(1, ...manifest.districts.map(d => d.skyline.maxHeight))`. Two risks in one line: a **spread into `Math.max` over an unbounded district count** (a monorepo with >~65 k districts throws `RangeError: Maximum call stack size exceeded`), and an **unguarded `d.skyline`** on every district |
| C1.5 | `interior.js:450-454` | `building.loc.toLocaleString()`, `building.bytes.toLocaleString()`, `building.commits` — no fallbacks, so a chunk record missing one field throws out of `_metaText` and out of `enter()` |
| C1.6 | `detail.js:358` | `Math.round(district.skyline.maxHeight)` unguarded on the district path |

### C.2 Missing guards when a field is absent

| # | file:line | Risk |
|---|---|---|
| C2.1 | `collision.js:30-32` | `const minX = building.x; const minZ = building.y;` — no `\|\| 0`. One chunk record without `x` produces `Math.floor(undefined/16) = NaN`, a `"NaN,NaN"` cell key, and a building that is **silently non-solid**: walk mode walks straight through it with no error and no log. `main.js:2640` hands the raw records straight in |
| C2.2 | `main.js:2229-2237` | `const [x, z, w, h] = region.rect` / `district.rect` destructured with no default in `setupMapLabels`, `raycastDistricts` (`main.js:4091`), `miniMapNavigate` (`main.js:2380`) and `teleportTo` (`main.js:4788`) |
| C2.3 | `main.js:3415-3417` | `fillAuthorSelect` reads `row.lines.toLocaleString()` from `manifest.stats.authors` with no guard; one author row without `lines` throws inside `boot()`'s tail and the page is left with no minimap, no palette and no lens |
| C2.4 | `main.js:1587/1595/1626` | `manifest.districts[id]` indexed by an id from `deps.matrix` / `deps.coupling`; an out-of-range id reads `undefined` and then `.ca`/`.logicalLoc` on it in City Hall |
| C2.5 | `main.js:1687-1700` | `mainSequencePlot` destructures `[id, a, i, dist, zone]` and calls `a.toFixed(2)` / `px(i)` unguarded — a short `mainSequence` row paints at `NaN` and is silently invisible |
| C2.6 | `detail.js:150` | `buildings.find(b => b.id === id) \|\| {}` then `building.floors`, `building.loc` etc. are read throughout `renderBuilding` as if the record existed — an id in `index.json` with no chunk record renders a wall of `undefined` |
| C2.7 | `main.js:8036` / `stream.js:26-28` | `manifest.bounds` is destructured at `main.js:8036` before any validation; `stream.js:28` reads `district.rect` per district with no default |

### C.3 Division by zero

| # | file:line | Risk |
|---|---|---|
| C3.1 | `cameras.js:82` | `this.position.y / this.reference`. `reference` is `Math.max(25, span*0.035)` (`cameras.js:36`) so it is floored — safe today, but the floor is 25 lines away from the division and nothing in between says so |
| C3.2 | `cameras.js:611` | `this.elapsed / this.duration`. Every caller passes a positive literal (`main.js:4653/4810/4825`), so a `0` or a `NaN` duration from a new caller silently produces a NaN camera pose with no error |
| C3.3 | `minimap.js:268, 291` | `scale = Math.min(width/ww, height/wh)` and `(cx - t.ox) / t.scale`. Both are protected by `_size()`'s 1×1 floor and `_window()`'s positive span, so the safety depends on two invariants in two other methods |
| C3.4 | `main.js:3900` | `slider.step = String(Math.max(0.5, span / 400))` — floored, but a `span` of 0 gives `step=0.5` on a `max=0` slider |

### C.4 Unbounded loops and unbounded allocations

| # | file:line | Risk |
|---|---|---|
| C4.1 | `loader.js:62` | the `count`-length loop from C1.1 — unbounded by anything in the file |
| C4.2 | `main.js:7993` | `Math.max(1, ...districts.map(...))` — the spread itself is the unbounded part (C1.4) |
| C4.3 | `main.js:329-370` | `syncGuideCounts` runs, for **every distinct legend row query**, a full `index.json` pass. With ~20 query-bearing rows that is 20 × N predicate evaluations **on every keystroke** (`main.js:2988` calls it from `applyActiveFilter`). The doc's own Z-269 identifies the shape; this is the cost of the fix that landed beside it |
| C4.4 | `palette.js:549-558` / `minimap.js:587-599` | per-draw passes over the whole resident set; the match-dot loop has a `> 5000` cut (`minimap.js:598`) but the building loop at `:571` does not |
| C4.5 | `main.js:3167-3186` | `renderChips` runs 5 separate full `index.json` filters per render, plus 9 histogram dimensions × 3 buckets, each doing a `sort` (`main.js:3098`) — on a 50 k-file city that is ~15 full passes plus 9 sorts, on every chip re-render |

### C.5 Per-frame allocations

| # | file:line | Risk |
|---|---|---|
| C5.1 | `main.js:5212` | `refreshResident()` is `async` (`main.js:3991`) and called **unconditionally on every frame**, so every frame allocates a promise and an async context for a call whose only real guard is `if (rebuilding) return` (`main.js:3992`) |
| C5.2 | `main.js:4042-4062` | `raycastAt` calls `scene.updateMatrixWorld()` — a full traversal of the city graph — then `raycaster.intersectObjects`, both of which allocate fresh result arrays. At up to 18 Hz (`main.js:4336`) against up to 20 000 instances this is the single most expensive interactive path |
| C5.3 | `tour.js:1362-1363`, `:1380-1381`, `:1405` | per frame during a tour: two `CatmullRomCurve3.getPoint` `Vector3`s, plus `new THREE.Vector3(0,0,-1)` in `_syncFly`. Over a 150 s circuit at 60 fps that is ~36 000 short-lived vectors — GC churn, not a leak, but it is the only continuously-running allocation in the app |
| C5.4 | `minimap.js:731` | `new host.THREE.Vector3(0,0,-1)` per draw (20 Hz) |
| C5.5 | `main.js:2331-2333` | the minimap's `colourOf` calls `lensColour(...).clone()` **per resident building per background repaint** — up to 20 000 `Color` clones each time the map is invalidated |
| C5.6 | `main.js:1292-1301` | `applyActiveFilter` allocates a `Set` of every match id plus `runQuery`'s `ids` set plus an `order` array on every keystroke |

### C.6 Event listeners and observers never removed

| # | file:line | Risk |
|---|---|---|
| C6.1 | `minimap.js:148` | `new ResizeObserver(set).observe(footer)` — the observer is created inside `_observeFooter()` and **the handle is discarded**, so it can never be disconnected. The handle is kept for the *canvas* observer (`minimap.js:237`) but not for this one, which is the same class of bug in the same file |
| C6.2 | `minimap.js:239` / `main.js:156` | `window.addEventListener('resize', …)` from two modules; neither is ever removed, and `cameras.js:167/577` (`FlyCamera.dispose`, `TopCamera.dispose`) exist precisely to undo the equivalent key listeners and **are never called** |
| C6.3 | `main.js:8164` | `new ResizeObserver(measure).observe(controls)` — handle discarded, never disconnected |
| C6.4 | `main.js:2431`, `main.js:2436`, `main.js:2465/2475/2483/2489/2512/2513` | seven module-scope listeners registered at import time. Harmless today (one page, one `boot()`), but they are the reason `boot()` cannot be re-entered, and nothing says so |
| C6.5 | `main.js:5035` | `refreshLabelsAfterUnlock` calls `setupNotes()` again, which constructs a second `Notes` and registers a second `onChange` listener. The old instance becomes unreachable so the old listener dies with it — but `context.inspector.notes` is reassigned at `main.js:8001` and nothing invalidates `pinnedByPath` except the new listener (`main.js:8005`), so the correctness of the swap rests on listener ordering, not on a teardown |

### C.7 WebGL geometry / material / texture never disposed — **the largest real leak**

| # | file:line | Risk |
|---|---|---|
| C7.1 | `main.js:2568-2576` vs `facade.js:462-463` vs `city.js:1569/2198/2247` | **`disposeGroup` never disposes `customDepthMaterial`.** `makeMassingDepthMaterial` returns a *new* `THREE.MeshDepthMaterial` on every call (only the compiled shader is shared), and it is called once per near-tier archetype mesh, once for the roof-prop cluster and once for cranes. `rebuildCity` calls `disposeGroup` on the previous group on **every** rebuild, and `refreshResident` (`main.js:4019-4025`) rebuilds on camera travel at up to ~1.7 Hz. A long tour drives the camera continuously, so this is **an unbounded, monotone leak of depth materials and their shader-program references, proportional to tour length × archetype count × rebuild rate**. This is the "memory growth during the long tour" answer. |
| C7.2 | `main.js:2568-2576` | the same function disposes only `node.material` and `node.material.map` — not `node.material` *arrays* (`[m1,m2]`), not a texture held in a `ShaderMaterial` uniform, and not a texture on `userData` |
| C7.3 | `interior.js:269-282` vs `interior.js:544-557` | `Interior.enter()` → `_buildRoom()` assigns `this.scene = new THREE.Scene()` **without disposing the previous one**. `exit()` is the only disposer. Today `main.js:4978-4981` and `main.js:4625` always route through `exit()` first, so the leak needs an unusual sequence — but there is no guard, and each abandoned scene holds 6+ geometries, 6+ materials and 2–3 `CanvasTexture`s of up to 2048×512 |
| C7.4 | `interior.js:480-492` | `_refreshTextures` disposes the two wall textures correctly. `this.cutWall`'s texture (`interior.js:406`) is disposed by `exit()`'s traverse. No leak, but only because `exit()` traverses |
| C7.5 | `city.js:2353` | `makeGlowTexture(THREE)` allocates a fresh 64×64 `CanvasTexture` per `build()`. Covered by `disposeGroup` (it is a `material.map`), so correct — but it is one more per-rebuild allocation |
| C7.6 | `main.js:3240-3248` | a `BroadcastChannel` opened per `setupDetailOverlay()` and never `close()`d; `detail.js:22` opens a second one. Two live channels for the life of the page, one of which is redundant with the other |

### C.8 Resize and `devicePixelRatio`

| # | file:line | Risk |
|---|---|---|
| C8.1 | `main.js:114` + `main.js:148-157` | **`renderer.setPixelRatio` is called exactly once, at module load.** `resize()` calls `setSize` and re-derives the aspect but never re-reads `window.devicePixelRatio`. Dragging the window to a second display, a browser zoom, or an OS scale change leaves the 3D canvas rendering at the old ratio for the rest of the session — blurry on the new display, or wasting 2× the fill rate. There is no `matchMedia('(resolution)')` listener anywhere in `viewer/js/`. |
| C8.2 | `minimap.js:209-224` | the minimap *does* re-read `devicePixelRatio` on every `_measure()`, via both a `ResizeObserver` and a `resize` listener — the correct pattern, one file away from the wrong one |
| C8.3 | `minimap.js:210-211` | `getBoundingClientRect()` on every `_measure()`, which forces layout; mitigated by the comment at `:226-231` and by the deliberate 1×1 skip |
| C8.4 | `main.js:154` | `context.interior.resize(width / height)` — the interior camera's aspect is updated, but the interior's own `PlaneGeometry` walls are not rebuilt, so a very wide window shows the code wall at a fixed 68° fov with no re-framing |
| C8.5 | `minimap.js:100` | `this._resizeObserver` is held (good) but never `disconnect()`ed; there is no `destroy()` on `MiniMap` at all |

### C.9 NaN positions

| # | file:line | Risk |
|---|---|---|
| C9.1 | `collision.js:43-46` | see C2.1 — the NaN cell key is the worst form, because it disables collision silently |
| C9.2 | `main.js:8175-8177` | see C1.3 — a NaN projection matrix makes every raycast miss and every label vanish, with no error |
| C9.3 | `main.js:1689-1690` | `px(i) = pad + i*span`, `py(a) = pad + (1-a)*span` in the main-sequence SVG; a non-finite `a`/`i` from `manifest.mainSequence` paints the dot at `NaN` and it is silently absent |
| C9.4 | `minimap.js:274-276` | `toCanvas` has no finite check; one non-finite building position puts a `NaN` rect into `ctx.fillRect`, which Chromium silently ignores |
| C9.5 | `main.js:4219-4225` | `tooltipFor` interpolates `(r.logicalLoc \|\| 0).toLocaleString()` but `r.buildings` and `r.districts` are unguarded — `"NaN neighbourhoods"` is reachable on a malformed region |
| C9.6 | `interior.js:247` | `raw = (building.height \|\| 12) / Math.max(1, storeys)` — guarded, and the guard is correct, but the value flows into `storeyHeight`, `roomHeight` and the `clamped.storey` disclosure text (`:150` `rawStoreyHeight.toFixed(1)`), so one bad `floors` value produces a NaN room and a `RangeError` in the disclosure |

### C.10 Camera clipping through geometry

| # | file:line | Risk |
|---|---|---|
| C10.1 | `main.js:4618` / `cameras.js:109` | the **fly** camera has no collision at all — `clamp()` only keeps it above `y=1.2` and inside a `span*1.5 + 200` envelope, so flying at street level puts the near plane (`main.js:119`, `near = 0.5`) inside buildings with no fade, no push-out and no prompt |
| C10.2 | `collision.js:117` | `if (feetY >= box.height - 0.05) continue;` — walk mode treats the roof as standable, so a player at the exact roof height of a 200 m tower is "inside" every box below and is pushed out of the tower's own footprint by the shallowest-axis resolve |
| C10.3 | `main.js:4479-4480` | `orbitAround` returns immediately unless `state.mode === 'orbit'`, so a click on a building from fly mode inspects without framing — the camera stays wherever it was, which reads as "the click did nothing" |
| C10.4 | `cameras.js:363-371` | `OrbitCamera._clampElevation`/`_clampTarget` bound radius and elevation but not the target against geometry, so an orbit centred on a tower will pass through neighbouring towers |
| C10.5 | `main.js:5235-5256` | the interior camera's aim is overwritten by the walk camera every frame (see note 1) — the reader can end up inside a wall or facing the ceiling with no way to correct it except `Esc` |

### C.11 Memory growth during the long tour (summary)

`main.js:4019-4025` is the driver: the LOD limiter rebuilds the whole city every
600 ms of camera travel, and a tour is continuous camera travel. Per rebuild the
city allocates a fresh `CityMesh` with 8 archetypes × up to 3 tiers, 32 prop
clusters, per-district plates, impostors, the hover/tour markers and a fresh
`CollisionGrid` (`main.js:2640`). `disposeGroup` (`main.js:2568`) returns most of
that, but **not** the depth materials (C7.1), and `interior.js` holds up to two
cached `{detail, blob}` payloads (`:207`, bounded and fine). The net long-tour
growth is therefore a slow, monotone rise in `MeshDepthMaterial` count and
program references, invisible to `renderer.info` and to any current check.

---

## D. Dead code

Verified with `grep` across the whole of `viewer/` (every `export`ed name, every
top-level `function`/method, and every `index.html`/`detail.html` id). Line
numbers are current in the tree.

### D.1 Modules never imported

**None.** All 30 modules are reachable: `main.js` imports 20 (it is the only entry
in `index.html`, `index.html:334`), `detail.js` imports 4 (`loader.js`,
`vault.js`, `facets.js`, and transitively the rest), and every
`viewer/js/parts/*.js` is imported by `city.js` or `shapes.js`:

| Module | Imported by |
|---|---|
| `parts/beacons.js` | `city.js:31` |
| `parts/civic.js` | `city.js:73`, `shapes.js:17/34` |
| `parts/construction.js` | `city.js:74`, `shapes.js:35` |
| `parts/health.js` | `city.js:42` |
| `parts/massing.js` | `shapes.js:19` |
| `parts/parks.js` | `shapes.js:18` |
| `parts/structure.js` | `city.js:64` |
| `primitives.js` | `shapes.js:16/28`, `selection.js:38` |
| `shapes.js` | `city.js:27` |

### D.2 Exported names with no reference anywhere in `viewer/`

| # | file:line | Note |
|---|---|---|
| D2.1 | `city.js:113` | `NEW_LAYER_LEGEND_IDS` — exported, **1 textual occurrence in the whole tree** (its own declaration). The `keys-covers-legend` check at `main.js:6142` does not use it |
| D2.2 | `facade.js:27` | `FACADE_STYLES = ['masonry', 'curtain wall', 'ribbon', 'industrial']` — exported, **1 occurrence**. `styleFor` (`facade.js:29`) is what the city actually calls, so the list that names the four styles is never read by anything |
| D2.3 | `vault.js:38` | `proceduralAddress` — exported, but only called from inside the class at `vault.js:338`; no other module imports it |
| D2.4 | `vault.js:140` | `renderVaultDisclosure` — exported, but only called from the `Vault` constructor at `vault.js:232`; `main.js:43` imports only `Vault` and `vaultDisclosure` |
| D2.5 | `labels.js:131` | `MapLabels.attachSource` — reachable, but its `globalThis.zion` fallback at `labels.js:169-172` is **dead in practice**, because `main.js:2260` always passes the source as the third argument. The back door is kept alive by a per-frame `if (!this.source)` check that is never true |

### D.3 Functions defined and never called

| # | file:line | Note |
|---|---|---|
| D3.1 | `main.js:280-285` | `layerOff(id)` — the "is this legend entry currently off?" predicate. **Zero call sites.** The live equivalent is inlined in `syncKeyRows` (`main.js:700-702`) and in `hiddenMeshTargets` (`main.js:313`). Dead |
| D3.2 | `main.js:4745-4757` | `startTour()` — **zero call sites.** The `T` key inlines a *copy* of its reduced-motion logic at `main.js:4926-4935` and then calls `context.tour.start()` directly. So the "start the tour and hold it on the first stop" function — the one that also toggles a running tour off — is unused, and the `T`-when-running case is handled only by `Tour.start()`'s own `if (this.running)` (`tour.js:1106`). Dead |
| D3.3 | `main.js:757-768` | `highlightQuery(query)` — **called only from `runSelfTest`** (`main.js:6241`, `main.js:6243`). The HUD's `.g-highlight` button is wired to `setFilterText` instead (`main.js:2470`). This is a **handler with no HUD control**: the self-test proves a code path the user cannot take |
| D3.4 | `main.js:2500-2509` | A block **byte-identical** to `main.js:2492-2499`, guarded by the same `if (item.dataset.district !== undefined)`. The first block always returns, so the second can never run. Dead duplicate |
| D3.5 | `cameras.js:167-170` | `FlyCamera.dispose()` — removes the two `window` key listeners this class adds (`cameras.js:182-183`-equivalent). **Zero call sites.** The listeners therefore live for the page's life |
| D3.6 | `cameras.js:577-580` | `TopCamera.dispose()` — same, for `TopCamera`'s `window` listeners. **Zero call sites** |
| D3.7 | `main.js:7915` | `state.tourFrozen = true` is assigned in exactly one place, inside the `?hold=` capture branch. Every *read* of `state.tourFrozen` (`main.js:4019/5175/5184`) therefore reads `undefined` in normal use, and the "LOD is frozen for a deterministic capture" behaviour is reachable only through a query parameter no user will type |

### D.4 WIRED-BUT-UNREACHABLE code

| # | file:line | Note |
|---|---|---|
| D4.1 | `inspector.js:727-728` | `window.open(\`detail.html${query}\`, '_blank')` — correct, complete, and **unreachable**, because `main.js:3229` always sets `onOpenDetail` first. This is the sole producer of the `?b=`/`?d=` contract, and the sole consumer of `detail.html` as a document |
| D4.2 | `detail.html:1-32` | the entire standalone page. Reachable only by hand-typed URL. It carries its own `#detail-vault` unlock form (`detail.html:21`), its own `CitySource` (`detail.js:531`) and its own `BroadcastChannel` (`detail.js:22`) — all of which duplicate the in-page overlay's job and none of which is exercised by any shipped path or any test |
| D4.3 | `main.js:3240-3248` | the overlay's `BroadcastChannel` listener. The overlay never posts `{fly}` — only `detail.js:30` `flyTo` does, and the overlay is the same `detail.js` module, so the listener can fire for a *standalone* page in another tab. Correct, but untested and unclosed (C7.6) |

### D.5 Duplicated helpers that exist in more than one JS file

| # | Copies | Note |
|---|---|---|
| D5.1 | `main.js:2558` and `tour.js:720` | `escapeHtml(text)` — two independent copies of the same `[&<>"']` → entity map. They must stay in step for XSS safety and nothing enforces that |
| D5.2 | `main.js:1789` and `tour.js:727` | the "1 file / 52 files" pluraliser: `files` in both, with **different signatures** — `main.js`'s takes `(n, one)` and coerces with `Number(n \|\| 0).toLocaleString()`, `tour.js`'s takes `(n, one, many)` and does neither. The same sentence is therefore formatted two different ways, and the two disagree on `n === '3'` |
| D5.3 | `detail.js:40` and `inspector.js:59` | `el(tag, props, children)` — two copies of the same DOM builder. `main.js:1682` has a third, SVG-namespace variant with the same name |
| D5.4 | `main.js:2838` `textSpan` and `main.js:2129` `item` and `palette.js:315` `kind`/`text` | four "create a `<span>`, set className, set textContent" helpers in three files, none shared |
| D5.5 | `main.js:2845` `resolveExt` and `facets.js:575` `ext(row)` | the extension-table lookup exists as a caller-supplied closure in `facets.js` and as a module function in `main.js`; the `palette.js:31` import of `columnIndex` is a third path to the same table |
| D5.6 | `main.js:3443-3461` (`initialLens`/`rememberLens`) and `minimap.js:46-63` (`readCollapsed`/`writeCollapsed`) and `notes.js:205-215` (`storage`) | three copies of the same "localStorage with a try/catch probe" pattern, each with its own key constant. `initialLens` additionally does a `document.querySelector` validation that the other two do not |
| D5.7 | `minimap.js:318-332` `buildingRect` and `main.js:3508-3526` `positionOf` | two statements of "where is a building's footprint", deliberately reconciled (see `minimap.js:300-317`) — but the reconciliation is by arithmetic coincidence, and `minimap.js:74-77` documents that `host.buildingRect(id)` "is read if the viewer offers it", which `main.js:2336` does **not** offer. So the preferred path is dead and only the derived path runs |
| D5.8 | `main.js:1260-1270` and `tour.js:99` | the grade-badge markup (`grade-badge grade-${letter}`) is built in two files; the *class names* are owned by `selection.js::MAP_STYLE.gradeClass` and read from the sheet by `minimap.js:453`, so the two builders are the third and fourth place the pair of class names appears |

### D.6 Dead-code counts

| Category | Count |
|---|---|
| Modules never imported | **0** |
| Exported names never referenced | **5** (D2.1–D2.5) |
| Functions/methods never called | **7** (D3.1–D3.7) |
| Unreachable-but-correct code blocks | **3** (D4.1–D4.3) |
| Duplicated helper implementations | **8** (D5.1–D5.8) |
| **Total distinct dead-code findings** | **23** |

---

## Appendix — what a sibling should not re-report

These are the known symptoms, with the root cause located. Each is a one-line
fix; none of them is a design problem.

1. **`detail.html?b=does-not-exist` → "Building NaN was not found in this city."
   and a heading stuck on "loading…".** Root cause is two lines, both in
   `detail.js::boot`:
   - `detail.js:536-537` — `params.has('b') ? Number(params.get('b')) : null`.
     `Number('does-not-exist')` is `NaN`, and `NaN !== null`, so control enters
     the render branch with a NaN id. There is no `Number.isInteger` guard and no
     `Number.isFinite` check on either parameter.
   - `detail.js:143-147` — the not-found branch `root.append(...)` and
     **`return`s without touching `title`**. `title` is only ever written on
     success (`detail.js:153` for a building, `detail.js:346` for a district), and
     `resetDetailPanel()` (`detail.js:35-38`) — which would reset it — is called
     only from in-page navigation (`detail.js:418/451`), never from `boot()`. So
     `detail.html:19`'s literal `<h1 id="detail-title">loading&hellip;</h1>`
     survives. The same is true of the district path at `detail.js:341-345`.

2. **`detail.html?d=<name>` does nothing.** Same root cause as (1):
   `detail.js:537` coerces the value with bare `Number()`, so a folder *name*
   becomes `NaN`; `detail.js:341` fails the `districts.find(d => d.id === NaN)`
   lookup; `detail.js:343` appends one line and returns without setting the title.
   There is additionally **no path→district resolver anywhere in `detail.js`** —
   `renderDistrict` takes an id and nothing else — so there is no way for a
   human-readable selector to work even after the NaN is fixed. The fix has to
   decide whether `?d=` accepts an id (and then reject a non-integer by name) or
   a path (and then add the resolver), and the failure branch has to set
   `title.textContent` in both cases.

3. **The legend renders 18 group headings for 7 groups.** Root cause is
   `main.js:617-624` — `group` holds only the previous heading, so the guard
   detects a *change* rather than a *first sighting*, and `analyzer/emit.py:48`'s
   `LEGEND_SPEC` is not group-sorted (18 contiguous runs over 7 groups). Fix in
   the viewer: a `Set` of seen headings, or one grouping pass over
   `manifest.legend`.

Two further latent defects surfaced while tracing (1) and (2), both in scope and
both cheap:

4. `main.js:4954` — `await handleEnter()` inside an `async` keydown listener with
   no `.catch`. `Interior.enter` (`interior.js:186-187`) awaits
   `source.detail(building)` and `source.source(building)`, both of which throw
   on a locked city (`loader.js:251/260`) or a dangling `building.source` path
   (the `--no-source` case, FEATURES Z-215). The rejection is unhandled, so the
   prompt and the mode are left inconsistent with no message.

5. `main.js:8175-8176` — `camera.far`/`camera.fov` read from `manifest.camera`
   with no guard, in the one place the boot sequence touches the manifest
   unguarded (C1.3).
