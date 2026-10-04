# Improvement backlog - zion

This backlog was produced by four independent recon passes and audited by a critic. It is the only work
list for this improvement loop. Read `.improve/REPO_PROFILE.md` first - it holds the hard rules, the
verified commands, and the list of pre-existing failures that a change must not be blamed for.

**Status legend:** `TODO` (not started) - `IN-PROGRESS` (being implemented) - `DONE` (implemented,
verified and committed) - `BLOCKED` (failed verification 3x; see Notes) - `NEEDS-HUMAN` (needs a
product decision, credentials, or a subjective redesign - deliberately not implemented) -
`SKIPPED` (deliberately dropped).

**How an item is worked:** one item is one commit. An implementer makes the smallest complete change
that satisfies every acceptance criterion, a fresh independent verifier re-checks it against the
criteria and runs the commands from the profile, and only then is it marked `DONE`.

**Priority score** = impact (1-5) x confidence (1-5) / effort (S=1, M=2, L=3). Items are listed
highest score first; ties break by ID.

---

## Critic audit (recorded, not a work item)

The critic pass checked every `file:line` claim in all 120 original items for existence, range and
content, and found **20 wrong claims across 19 items**. The three worst were:

1. **IMP-091** claimed the unclosed fence at `README.md:40` swallows "7 of README.md's 24 headings"
   and cited `README.md:203, :296, :384, :462, :550, :601`. Measured: the file has **21** headings,
   the fence closes at `README.md:327`, and exactly **three** headings (`:48`, `:203`, `:296`) are
   inside it - `:384`, `:462`, `:550` and `:601` were always fine. The item would have "fixed"
   headings that were not broken.
2. **IMP-029** stated the fence at `README.md:40` "closes at README.md:1488". Line 1488 is itself a
   ` ```json ` *opener*. The real closer is `:327`.
3. **IMP-017** asserted "`analyzer/history.py:39` (`debt` is in `SIGNALS`)". `history.SIGNALS`
   (`:48-65`) has 15 names and `debt` is **not** one of them, so the comment the item proposed
   "correcting" was correct and the item's whole premise inverted. It is merged into IMP-007.

Other corrections: `IMP-011` cited `architecture.py:79-80` for two constants that live at `:231-232`;
`IMP-023` cited `main.js:20-57` (the import list) for `LEGEND_KEYS`, which is at `:187`; `IMP-117`
cited `history.py:41` for `CENSUS_LIMIT`, which is at `:44`; `IMP-007`/`IMP-010`/`IMP-049`/`IMP-097`
said `TOTAL_KEYS` holds 20-21 names - it holds **26 keys**; `IMP-119` said "23 viewer modules,
~490 KB" - there are **29** modules and **1,210,785** bytes; `IMP-051` cited
`health.py:369` as the import-edge build; `IMP-018` cited `parse/__init__.py:60-80` (the `Floor`
dataclass) as the extension dispatch. Full list lives in each item's `Notes:`.

**Deleted as busywork (3):** **IMP-058** (Not independently verifiable in one commit) - **IMP-059** (Not one commit) - **IMP-110** (Busywork and a rulebook violation)

**Merged (7 merged-away IDs):** IMP-017 -> IMP-007, IMP-029 -> IMP-033, IMP-040 -> IMP-030, IMP-045 -> IMP-028, IMP-046 -> IMP-011, IMP-049 -> IMP-010, IMP-097 -> IMP-010. Survivors keep the lower ID and record the absorbed ID in
`Notes:`. The ID space is therefore gappy; gaps are intentional and are listed here: IMP-017, IMP-029, IMP-040, IMP-045, IMP-046, IMP-049, IMP-058, IMP-059, IMP-097, IMP-110

**Status corrections:** `IMP-101` moved to `NEEDS-HUMAN` (picking a licence is a legal decision the
tree cannot imply). `IMP-123` and `IMP-125` promoted from a mislabelled `TODO`-with-`NEEDS-HUMAN`-in-
the-title back to real `TODO`, each narrowed to the half that never needs a human (documenting
`verify_city.mjs` / pinning the vLLM `ref:`); the CI-fetch and cache halves stay parked in `Notes:`.
`IMP-080`, `IMP-084` and `IMP-090` were checked and are correctly parked.

**Score column fixed:** the merged index carried the *impact factor* for 90 of 120 items rather than
the formula result the header documents. Every score here is `impact x confidence / effort`, and the
ordering is by that value descending, ties by ID.

**New items (11):** `IMP-126` - `IMP-136`, listed below in score order.

**Final count:** 121 items - 117 `TODO`, 4 `NEEDS-HUMAN`.

---

## Index

| ID | Title | Category | Effort | Score | Status |
|---|---|---|---|---|---|
| [IMP-001](#imp-001) | Never inline the contents of a symlink target into the published city | security    **Type:** bug-fix | S | 25 | TODO |
| [IMP-031](#imp-031) | Stop writing a `f/<id>.src` pointer into a `--no-source` city | code-health    **Type:** bug-fix | S | 25 | IN-PROGRESS |
| [IMP-032](#imp-032) | Make `finalize_clones` idempotent | code-health    **Type:** bug-fix | S | 25 | TODO |
| [IMP-033](#imp-033) | Close an unclosed markdown fence instead of hiding the file's tail | code-health    **Type:** bug-fix | S | 25 | IN-PROGRESS |
| [IMP-061](#imp-061) | Dispose `customDepthMaterial` in `disposeGroup` | robustness    **Type:** bug-fix | S | 25 | TODO |
| [IMP-062](#imp-062) | Bound the file-supplied `count` in `decodeStrings` | robustness    **Type:** bug-fix | S | 25 | TODO |
| [IMP-063](#imp-063) | Render one legend group heading per group | visual-design    **Type:** bug-fix | S | 25 | TODO |
| [IMP-091](#imp-091) | Close the unclosed code fence at README.md:40 | documentation    **Type:** bug-fix | S | 25 | TODO |
| [IMP-092](#imp-092) | Add an install-and-prerequisites section naming Python 3.9 | onboarding    **Type:** new-feature | S | 25 | TODO |
| [IMP-093](#imp-093) | Correct the `serve` command's "open a browser" claim | documentation    **Type:** bug-fix | S | 25 | TODO |
| [IMP-094](#imp-094) | Replace the flat command block with an ordered quickstart | onboarding    **Type:** docs | S | 25 | TODO |
| [IMP-002](#imp-002) | Bound the quadratic `_RE_METHOD_FORM` method-shape pattern | security    **Type:** bug-fix | S | 20 | TODO |
| [IMP-003](#imp-003) | Turn a `serve` port clash into a one-line error with exit 2 | error-handling    **Type:** bug-fix | S | 20 | TODO |
| [IMP-004](#imp-004) | Reject an unknown `--fail-on` condition with exit 2 | error-handling    **Type:** bug-fix | S | 20 | TODO |
| [IMP-005](#imp-005) | Parse git timestamps as UTC so age, heat and census are machine-independent | correctness    **Type:** bug-fix | S | 20 | TODO |
| [IMP-006](#imp-006) | Add a test that fails if `FLAG2_*` and `FLAG_BITS2` drift apart | testing    **Type:** test | S | 20 | TODO |
| [IMP-007](#imp-007) | Add a test that fails if `SIGNALS`, `TOTAL_KEYS`, `BUDGETS` and `--fail-on` drift apart | testing    **Type:** test | S | 20 | TODO |
| [IMP-008](#imp-008) | Add a test that fails if `build_single_file`'s HTML literals drift from `index.html` | testing    **Type:** test | S | 20 | TODO |
| [IMP-034](#imp-034) | Fall back to the regex `pyproject` reader instead of declaring nothing | code-health    **Type:** bug-fix | S | 20 | TODO |
| [IMP-064](#imp-064) | Make Escape close every open full-cell panel | accessibility    **Type:** improvement | S | 20 | TODO |
| [IMP-065](#imp-065) | Guard the collision grid against a non-finite building position | robustness    **Type:** bug-fix | S | 20 | TODO |
| [IMP-066](#imp-066) | Guard every manifest read the boot path makes unguarded | robustness    **Type:** bug-fix | S | 20 | TODO |
| [IMP-067](#imp-067) | Re-read `devicePixelRatio` when it changes | responsiveness    **Type:** bug-fix | S | 20 | TODO |
| [IMP-068](#imp-068) | Make `detail.html` reject a non-numeric id and set its own title | robustness    **Type:** bug-fix | S | 20 | TODO |
| [IMP-069](#imp-069) | Give every expander `aria-controls` and every control a visible focus ring | accessibility    **Type:** improvement | S | 20 | TODO |
| [IMP-070](#imp-070) | Raise the four sub-4.5:1 legend and accent values | accessibility    **Type:** improvement | S | 20 | TODO |
| [IMP-071](#imp-071) | Extend the typing guard to `SELECT`, `BUTTON` and range inputs | accessibility    **Type:** bug-fix | S | 20 | TODO |
| [IMP-072](#imp-072) | Honour `prefers-reduced-motion` in every flight, and observe it live | accessibility    **Type:** improvement | S | 20 | TODO |
| [IMP-073](#imp-073) | Set `touch-action: none` on the canvas and give touch its own drag threshold | responsiveness    **Type:** improvement | S | 20 | TODO |
| [IMP-074](#imp-074) | Collapse the 14-key footer list behind a `<details>` on phones | responsiveness    **Type:** improvement | S | 20 | TODO |
| [IMP-095](#imp-095) | Serve tests on `--port 0` instead of the literal 8931 | testing    **Type:** bug-fix | S | 20 | TODO |
| [IMP-096](#imp-096) | Add tests/conftest.py so both runners collect the same tests | testing    **Type:** tooling | S | 20 | TODO |
| [IMP-098](#imp-098) | Stop a bare `zion.py bench` from writing 50,013 files | cli-ergonomics    **Type:** bug-fix | S | 20 | TODO |
| [IMP-099](#imp-099) | Close the ~67 ResourceWarnings leaking out of the test suite | testing    **Type:** improvement | S | 20 | TODO |
| [IMP-009](#imp-009) | Stop clamping brace depth at zero so unbalanced source is reported | correctness    **Type:** bug-fix | S | 16 | TODO |
| [IMP-035](#imp-035) | Never fall back to the wall clock for `recency_days` | code-health    **Type:** bug-fix | S | 16 | TODO |
| [IMP-075](#imp-075) | Frame the whole city on first load | ux    **Type:** improvement | S | 16 | TODO |
| [IMP-076](#imp-076) | Announce the camera mode and keep the scene's label current | accessibility    **Type:** improvement | S | 16 | TODO |
| [IMP-101](#imp-101) | Add a LICENSE and a licence section | packaging    **Type:** new-feature | S | 16 | NEEDS-HUMAN |
| [IMP-010](#imp-010) | Derive the `--fail-on` help text from the tables it documents | error-handling    **Type:** improvement | S | 15 | TODO |
| [IMP-011](#imp-011) | Make the configured clone thresholds actually decide twins | correctness    **Type:** bug-fix | S | 15 | TODO |
| [IMP-012](#imp-012) | Reject a `ZION_CACHE` value that is not an absolute directory | security    **Type:** bug-fix | S | 15 | TODO |
| [IMP-013](#imp-013) | Create `ext.bin` and `strings.bin` with owner-only permissions | security    **Type:** bug-fix | S | 15 | TODO |
| [IMP-014](#imp-014) | Warn that `ZION_PASSPHRASE` is visible in the process environment and protects nothing locally | security    **Type:** improvement | S | 15 | TODO |
| [IMP-015](#imp-015) | Sort the disk-walk file list so district depth is machine-independent | portability    **Type:** bug-fix | S | 15 | TODO |
| [IMP-016](#imp-016) | Replace the vacuous `LEGEND_SPEC_NO_LAYER` test with one that asserts something | testing    **Type:** test | S | 15 | TODO |
| [IMP-018](#imp-018) | Add a test that fails if the walker's noise filters and the parser's extension tables drift apart | portability    **Type:** test | S | 15 | TODO |
| [IMP-036](#imp-036) | Parse a `Dockerfile`/`Makefile`/`Procfile` as the list of steps it is | code-health    **Type:** new-feature | S | 15 | TODO |
| [IMP-037](#imp-037) | Measure language-mix entropy per district | new-signal    **Type:** new-feature | S | 15 | TODO |
| [IMP-038](#imp-038) | Finish or remove `analyzer/parse/filenames.py` | code-health    **Type:** improvement | S | 15 | TODO |
| [IMP-039](#imp-039) | Resolve the six uncalled analyzer functions | code-health    **Type:** improvement | S | 15 | TODO |
| [IMP-041](#imp-041) | Carry all twelve fields when an HTML page's inline script is lifted | code-health    **Type:** bug-fix | S | 15 | TODO |
| [IMP-042](#imp-042) | Wire `district_test_coverage` into the manifest | code-health    **Type:** improvement | S | 15 | TODO |
| [IMP-043](#imp-043) | Say the truncation rule on `build` stdout | code-health    **Type:** improvement | S | 15 | TODO |
| [IMP-044](#imp-044) | Correct the seven wrong `done` labels in `docs/FEATURES.md` | documentation    **Type:** improvement | S | 15 | TODO |
| [IMP-077](#imp-077) | Give switches, chips and lens bands a non-colour cue | accessibility    **Type:** improvement | S | 15 | TODO |
| [IMP-078](#imp-078) | Close the inspector when a filter matches nothing | ux    **Type:** bug-fix | S | 15 | TODO |
| [IMP-102](#imp-102) | Correct the stale self-descriptive README claims | documentation    **Type:** bug-fix | S | 15 | TODO |
| [IMP-103](#imp-103) | Reconcile the two backlogs' status labels and stale counts | documentation    **Type:** docs | S | 15 | TODO |
| [IMP-104](#imp-104) | Delete the dead `getattr(args, "passphrase")` lookup | cli-ergonomics    **Type:** bug-fix | S | 15 | TODO |
| [IMP-127](#imp-127) | Give the README legend table the 53rd row `LEGEND_SPEC` declares | documentation    **Type:** bug-fix | S | 15 | TODO |
| [IMP-019](#imp-019) | Key the history baseline on repository identity, not on the path | data-integrity    **Type:** bug-fix | M | 12.5 | TODO |
| [IMP-020](#imp-020) | Pin the Python↔JS PBKDF2 + AES-GCM contract with a shared test vector | testing    **Type:** test | M | 12.5 | TODO |
| [IMP-106](#imp-106) | Validate `--district-depth`, create `report -o` parents, and preflight `git` | cli-ergonomics    **Type:** bug-fix | M | 12.5 | TODO |
| [IMP-107](#imp-107) | Add a `test` job to pages-vllm.yml | ci    **Type:** new-feature | M | 12.5 | TODO |
| [IMP-108](#imp-108) | Add tests/test_docs.py deriving every documented count from the tree | testing    **Type:** test | M | 12.5 | TODO |
| [IMP-021](#imp-021) | Bound the nested unbounded quantifier in `_RE_ABSTRACT_DECL` | security    **Type:** bug-fix | S | 12 | TODO |
| [IMP-022](#imp-022) | Keep absolute paths out of `parse_error` in the published manifest | security    **Type:** bug-fix | S | 12 | TODO |
| [IMP-023](#imp-023) | Add a test that fails if a `LEGEND_KEYS[].target` stops existing in the viewer | testing    **Type:** test | S | 12 | TODO |
| [IMP-079](#imp-079) | Render an explicit empty-city state instead of bare ground | ux    **Type:** improvement | S | 12 | TODO |
| [IMP-080](#imp-080) | Decide what `detail.html?d=` accepts | ux    **Type:** new-feature | S | 12 | NEEDS-HUMAN |
| [IMP-126](#imp-126) | Add a README architecture-overview section | documentation    **Type:** docs | S | 12 | TODO |
| [IMP-128](#imp-128) | Guard the author rows `fillAuthorSelect` renders without a check | robustness    **Type:** bug-fix | S | 12 | TODO |
| [IMP-129](#imp-129) | Guard the district ids City Hall indexes out of the manifest | robustness    **Type:** bug-fix | S | 12 | TODO |
| [IMP-130](#imp-130) | Stop `detail.js` rendering a wall of `undefined` for a building with no chunk | robustness    **Type:** bug-fix | S | 12 | TODO |
| [IMP-134](#imp-134) | Stop walk mode treating a building's roof as standable ground | robustness    **Type:** bug-fix | S | 12 | TODO |
| [IMP-135](#imp-135) | Frame a building when it is clicked from fly mode | interaction    **Type:** bug-fix | S | 12 | TODO |
| [IMP-136](#imp-136) | Guard the districts stream against a missing `rect` and a missing `bounds` | robustness    **Type:** bug-fix | S | 12 | TODO |
| [IMP-024](#imp-024) | Exclude secret-shaped filenames from `.src` emission | security    **Type:** new-feature | M | 10 | TODO |
| [IMP-025](#imp-025) | Exclude the output directory from the analyzed walk so in-repo `-o` cannot self-amplify | data-integrity    **Type:** bug-fix | M | 10 | TODO |
| [IMP-026](#imp-026) | Exit 2 with a plain message when the analyzed path is not a directory | error-handling    **Type:** bug-fix | M | 10 | TODO |
| [IMP-027](#imp-027) | Build the manifest once per build and cache `_readme_purpose` | performance    **Type:** improvement | M | 10 | TODO |
| [IMP-028](#imp-028) | Drive the JSON row scan from `bytes.find` instead of per character | performance    **Type:** improvement | M | 10 | TODO |
| [IMP-030](#imp-030) | Bind every emitted note to one `FLAG_NOTES` anchor, and fix the three broken anchors | testing    **Type:** test | M | 10 | TODO |
| [IMP-047](#imp-047) | Give `.rb`, `.sh`, `.lua`, `.pl`, `.r`, `.jl`, `.sql`, `.vue`, `.svelte` a floor plan | code-health    **Type:** new-feature | M | 10 | TODO |
| [IMP-048](#imp-048) | Give a notebook cell a real span, and attribute its debt markers once | code-health    **Type:** bug-fix | M | 10 | TODO |
| [IMP-050](#imp-050) | Produce all eleven `manifest.caps` rows | code-health    **Type:** improvement | M | 10 | TODO |
| [IMP-081](#imp-081) | Make City Hall, the detail overlay and the vault real dialogs | accessibility    **Type:** improvement | M | 10 | TODO |
| [IMP-112](#imp-112) | Publish the exit-code table, the pipeline overview, and Troubleshooting | documentation    **Type:** new-feature | M | 10 | TODO |
| [IMP-113](#imp-113) | Make every `--help` surface complete and self-enforcing | cli-ergonomics    **Type:** improvement | M | 10 | TODO |
| [IMP-114](#imp-114) | Add a stdlib-only `lint` job | ci    **Type:** new-feature | M | 10 | TODO |
| [IMP-115](#imp-115) | Make every cited number reproducible and delete machine-specific paths | documentation    **Type:** bug-fix | M | 10 | TODO |
| [IMP-116](#imp-116) | Add table-driven tests for every `--fail-on` key and the stats JSON shape | testing    **Type:** test | M | 10 | TODO |
| [IMP-117](#imp-117) | Add tests/test_history.py for the traversal guard and CENSUS_LIMIT | testing    **Type:** test | M | 10 | TODO |
| [IMP-131](#imp-131) | Evaluate each legend-row query once per filter change in `syncGuideCounts` | performance    **Type:** bug-fix | S | 9 | TODO |
| [IMP-051](#imp-051) | Mark pass-through modules and corridors (Z-028) | new-signal    **Type:** new-feature | M | 8 | TODO |
| [IMP-052](#imp-052) | Compute coupling lift per partner | new-signal    **Type:** new-feature | M | 8 | TODO |
| [IMP-053](#imp-053) | Zone districts by declared role from `.zion/rules.json` | new-signal    **Type:** new-feature | M | 8 | TODO |
| [IMP-054](#imp-054) | Paint CODEOWNERS teams as wards | new-signal    **Type:** new-feature | M | 8 | TODO |
| [IMP-082](#imp-082) | Say what a building is, once, on first run | onboarding    **Type:** new-feature | M | 8 | TODO |
| [IMP-083](#imp-083) | Give the interior camera its own aim | interaction    **Type:** bug-fix | M | 8 | TODO |
| [IMP-084](#imp-084) | Split the overloaded `E` and `Space` bindings | interaction    **Type:** improvement | M | 8 | NEEDS-HUMAN |
| [IMP-119](#imp-119) | Add tests/test_viewer_modules.py that every viewer/js module parses and resolves | testing    **Type:** test | M | 8 | TODO |
| [IMP-120](#imp-120) | Replace the stale demo images and move them below the tagline | documentation    **Type:** improvement | M | 8 | TODO |
| [IMP-121](#imp-121) | Add tests/test_metrics.py and tests/test_report.py | testing    **Type:** test | M | 8 | TODO |
| [IMP-122](#imp-122) | Add pyproject.toml, vendor/__init__.py and __version__ | packaging    **Type:** new-feature | M | 8 | TODO |
| [IMP-123](#imp-123) | Delete `verify_city.mjs`'s hardcoded path and document all seven flags | ci    **Type:** new-feature | M | 8 | TODO |
| [IMP-055](#imp-055) | Resolve the seven declared-but-unused analyzer stubs | code-health    **Type:** improvement | M | 7.5 | TODO |
| [IMP-056](#imp-056) | Publish the thresholds in force, the reach population and the review populations | code-health    **Type:** improvement | M | 7.5 | TODO |
| [IMP-085](#imp-085) | Add a `?` help overlay listing every binding | onboarding    **Type:** new-feature | M | 7.5 | TODO |
| [IMP-086](#imp-086) | Give boot a progress fraction, a cancel and a retry | ux    **Type:** improvement | M | 7.5 | TODO |
| [IMP-057](#imp-057) | Compute a churn slope over the activity series | new-signal    **Type:** new-feature | M | 6 | TODO |
| [IMP-087](#imp-087) | Pinch-zoom and two-finger pan the camera on touch | interaction    **Type:** new-feature | M | 6 | TODO |
| [IMP-088](#imp-088) | Name a file in every tour caption | ux    **Type:** improvement | M | 6 | TODO |
| [IMP-124](#imp-124) | Add CONTRIBUTING.md | onboarding    **Type:** new-feature | M | 6 | TODO |
| [IMP-125](#imp-125) | Pin the vLLM checkout to an explicit revision | ci    **Type:** improvement | M | 6 | TODO |
| [IMP-089](#imp-089) | Delete the six unreferenced viewer symbols and the `globalThis.zion` back door | robustness    **Type:** tooling | M | 5 | TODO |
| [IMP-132](#imp-132) | Compute the chip and histogram counts in one pass instead of fourteen | performance    **Type:** improvement | M | 4.5 | TODO |
| [IMP-133](#imp-133) | Give the fly camera collision so street-level flight does not pass through buildings | interaction    **Type:** new-feature | M | 4.5 | TODO |
| [IMP-060](#imp-060) | Add a bounded secret/credential scan | new-signal    **Type:** new-feature | L | 4 | TODO |
| [IMP-090](#imp-090) | Ship a colour-blind-safe palette alongside the archetype colours | visual-design    **Type:** new-feature | L | 4 | NEEDS-HUMAN |

---

### IMP-001 — Never inline the contents of a symlink target into the published city

- Never inline the contents of a symlink target into the published city

- **Status:** DONE
- **Category:** security    **Type:** bug-fix
- **Area / files:** analyzer/walk.py:144-159 (`_classify`), analyzer/walk.py:149 (`os.path.getsize`), analyzer/emit.py:2606-2615 (`_floor_payload` -> `parse_pkg.read_text(record.abspath)`), analyzer/emit.py:2964-2976 (the `f/{index}.src` write), analyzer/walk.py:196-200 (the disk path already skips links), .github/workflows/pages-vllm.yml:36-42 (CI publishes `_site` to GitHub Pages)
- **Intent:** A git-tracked symlink is followed on the git path and its *target's* full text is written to `f/*.src` — reproduced by tracking `sub/leak.py -> /tmp/zion-secret.txt`, which produced an `f/0.src` containing `SECRET_TOKEN=AKIA…` — so building a repo that links into `~/.aws`, `~/.ssh` or `/etc` exfiltrates those files to a public URL.
- **Acceptance criteria:** 1. `_classify` treats an `os.path.islink()` path as non-source (binary) so `_floor_payload` emits an empty `f/*.src`, and the symlink still appears as a building. 2. A new `tests/test_walk.py::SymlinkSourceTests` builds a scratch git repo containing a symlink to a file with a sentinel string and asserts the sentinel appears in no `f/*.src` and in no `city.json`/chunk payload. 3. **AMENDED after two independent reviews:** the original wording required a `flags.notes` line *naming* the symlink, which is unsatisfiable — `flags.notes` is verbatim plaintext in `city.json` in every build, and `CLAUDE.md:359-362` plus `LockedNoteTests` forbid a note naming repo text. The criterion as shipped is: `logical_loc` for the symlinked building is 0, no emitted payload contains target bytes, and the symlink is identifiable from the output (`f/<id>.json:symlink`, rendered by `viewer/js/detail.js`, and `report["symlinks"]`). 4. **Added after the first review:** the rule is structural, not per-component — *any* path that crosses a symlink at any depth is enumerated, drawn, never read and never measured, including a symlinked **parent directory**, enforced by `walk._link_in_path` failing closed on `.`/`..`; and the target's byte length is not leaked through `lstat` size either.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 25
- **Notes:** 2 attempts (MAX_ATTEMPTS 3). Attempt 1 closed the final-component case only; the first verifier reproduced a parent-directory bypass, so attempt 2 made the rule structural and also fixed I3 (`lstat` size zeroed), I4 (`symlink` key now consumed by `viewer/js/detail.js`) and I5 (three untested behaviour changes pinned). Suite: 458 -> 470 tests, all green. `selftest --check` exit 0; `build` exit 0; `verify_city.mjs` 15 states / 0 red / 153-153 / 0 console errors. Second verifier built 8 symlink fixtures x 7 output shapes (plain, `--single-file`, `--encrypt`, `--include-noise`, `--compare`, `--no-source`, report/stats) = `TOTAL_HITS=0`, and proved the probe non-vacuous (the pre-change code leaks 55 payloads on the same fixtures). A symlink-free repo is byte-identical to `git archive HEAD`. Follow-ups filed as IMP-137 and IMP-138.

### IMP-031 — Stop writing a `f/<id>.src` pointer into a `--no-source` city

- Stop writing a `f/<id>.src` pointer into a `--no-source` city

- **Status:** DONE
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** `analyzer/emit.py:2602-2603` (`_includes_source`), `analyzer/emit.py:2441` (`"source": f"f/{index}.src"`), `analyzer/emit.py:2971-2977` (the write loop that skips the blob), `analyzer/emit.py:2029` (`meta.sourceMode`), `viewer/js/interior.js:118` (the 404 fetch), `docs/FEATURES.md:414` (Z-215)
- **Intent:** A reader who enters any interior of a `--no-source` city gets a 404 for `f/<id>.src`, because the record advertises a file the emitter deliberately never wrote.
- **Acceptance criteria:** 1. With `include_source=False`, every `d/<n>.json` record has `"source": ""` and no `f/<n>.src` payload exists; 2. with `include_source=True` the emitted city is byte-identical to the pre-change city for this repository; 3. `meta.sourceMode` is read by the decision that produces `source`, no longer write-only.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_emit.py::NoSourcePointerTests::test_no_source_leaves_no_dangling_src_pointer`), then `python3 zion.py build . -o .improve/artifacts/demo-city`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)

### IMP-032 — Make `finalize_clones` idempotent

- Make `finalize_clones` idempotent

- **Status:** DONE
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** `analyzer/clones.py:280-281` (clears `record.fingerprints`), `analyzer/clones.py:186` (`_eligible` requires fingerprints), `analyzer/metrics.py:779` (the call), `analyzer/architecture.py:833-851` (`clone_twin`, dead twin), `docs/FEATURES.md:306` (Z-204, mislabelled `done`)
- **Intent:** `FEATURES.md` marks Z-204 `done`, but a second `analyze()` over one analysis reports zero clone pairs while every `clone_of` link from the first call stays drawn — a city that says "no twins" and shows twins.
- **Acceptance criteria:** 1. Calling `finalize_clones` twice on the same analysis yields equal `analysis.clones`, equal per-record `clone_of`, and unchanged `flags.clones`; 2. no record keeps a `clone_of` for a pair absent from the second result; 3. `docs/FEATURES.md` Z-204's `done` label is correct only after this, which IMP-044 depends on.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_trade_and_clones.py::test_finalize_clones_twice_reports_the_same_pairs`)
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)
- **Notes:** 1 attempt. `finalize_clones` was emptying `record.fingerprints` on exit (so a second run paired nothing) and appending to `record.clone_of` (so links doubled and never cleared); it now resets the twin marks it writes, and the scratch-pad drop moves to `analyze` so the pass no longer eats its own input. Suite 473 -> 475. Both new tests fail on the parent commit `cce3187` (`[] != [6 pairs]`, `0 != 1 : the cap stopped biting`), so they are non-vacuous. Independent review confirmed no caller's behaviour changed (only producers of the pad are `zion.py:53` and `history.py:574`, both via `analyze`, ordering identical), all clone-bearing `city.json` keys byte-identical, `test_walk.py` 19 OK, `selftest --check` exit 0, `verify_city.mjs` 15 states / 0 red / 153-153, `--encrypt` emits no plaintext path. `docs/FEATURES.md` Z-204 was `todo`, not `done` as the profile claimed; it is now correctly `done` (its named acceptance exists and fails on the parent commit), so **IMP-044 must not revert it**. Sibling `flags.notes` duplication across health/owners/testmap/deps/architecture reported, not fixed.
### IMP-033 — Close an unclosed markdown fence instead of hiding the file's tail

- Close an unclosed markdown fence instead of hiding the file's tail

- **Status:** DONE
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** analyzer/parse/markup.py:29-40 (`_FENCE` now captures the whole run), analyzer/parse/markup.py:43-52 (`MAX_RECOVERY_BYTES`, the recovery's size guard), analyzer/parse/markup.py:55-200 (`parse_markdown`: the `scan()` closure at :91-150, the one-abandoned-opener recovery at :152-161, the note and demotion at :163-187), README.md:40 (this repository's own unclosed fence, closed only at README.md:327 - still IMP-091's, untouched here), analyzer/parse/__init__.py:344-348 (the `parse_error` fallback), analyzer/parse/brace.py:604-609 (the demotion pattern to follow), tests/test_parsers.py:983-1303 (`FenceAccountingTests`), CLAUDE.md:119-135 (the fence rule), CLAUDE.md:239-251 (the height invariant with its stated fence exception)
- **Intent:** A markdown file whose last code fence is never closed leaves `in_fence` true to EOF, so every heading after it is dropped and its building's section list silently truncates. This repository's own README.md has that defect: the fence at line 40 is not closed until line 327, which swallows the three headings at :48, :203 and :296 and the 52-row legend table at :52-103.
- **Acceptance criteria:** 1. A fixture with an unclosed ```python fence still yields a `Floor` for the `## Later` heading that follows it, and `parse_error` names the unterminated fence while `confidence` drops below `high`, following `brace.py:604-609`. 2. A well-formed file whose fences this reader pairs exactly as the old reader paired them produces byte-identical output to before; a well-formed file whose fences the *old* reader mis-paired may legitimately change its numbers, and `README.md` is the known instance - it is fence-balanced under the corrected closer rule, but the old three-character-marker equality closed its `:40` opener on the ```json *opener* at `:322`, inverting parity for ~1,100 lines, so `logical_loc` 1289 -> 1290, floors 2 -> 18, `doc_lines` 101 -> 938. *(Amended from the original wording, "a file with balanced fences produces byte-identical output to before", which contradicted this item's own Intent and Area/files: `README.md` is fence-balanced and its numbers must move. The real requirement is about pairing, not balance.)* 3. A new `tests/test_parsers.py::FenceAccountingTests` covers balanced, unclosed and nested-marker fixtures and pins `logical_loc`, `doc_lines`, `parse_error` and `confidence` for each. 4. The recovery costs at most two passes over the file however many stray openers it holds, and no second pass at all above `MAX_RECOVERY_BYTES`; and `parse_error` reports one fault for a file with one unclosed fence, naming its line. 5. What the recovery does to `logical_loc` is documented for what it is - unchanged for an abandoned tail with no fence-looking line, one line lower per reclassified marker otherwise - and both cases are pinned by a test, rather than one fixture standing in for a published invariant.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_parsers.py'`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)
- **Notes:** Absorbed IMP-029. Two of its premises were wrong and are corrected here: (a) fence body lines ALREADY increment `logical` (markup.py:129 runs before the `in_fence` skip at :130), so its criterion 1 described existing behaviour; (b) the fence at README.md:40 is closed at :327, not :1488 - line 1488 is itself a ```json *opener*. The only real defect is the unterminated fence.
  **Semantics chosen:** an unterminated fence is *abandoned*, not obeyed. `_FENCE` now captures the whole run, so a closing fence must match the opener's character, be at least as long, and carry nothing after it (CommonMark); when a fence is still open at EOF the file is scanned a second time with that opener entering no fence, and its tail is read as markdown. The alternative - running the fence to EOF - discards the whole tail silently, which is the failure this item exists to remove. The fault is disclosed: `parse_error` names the opening line, `confidence` drops to `"low"` and `balanced` goes false, following `brace.py:604-609`. **Exactly one opener is abandoned**: re-reading until nothing is open is quadratic (4x per doubling, 38.5 s on a 19,200-line file) and every extra pass invents another fence to report as a fault, so a file with one typo was described as having three. One opener means two passes over the file whatever it contains - measured 0.013 s at 19,200 lines, ~2x per doubling - and no second pass at all above `MAX_RECOVERY_BYTES` (400,000 bytes, declared in the note). The price, stated rather than hidden: a file whose abandoned tail carries a *second* stray opener still loses everything below that one, and the note names it as the fence the reading still ends inside.
  **Corrected, not claimed:** the first attempt published an invariant - "`logical_loc` is identical under both readings" - in `markup.py`, `CLAUDE.md` and these Notes, and it is FALSE. Measured on an 8-line case: obeying gives 6, recovering gives 4, because a fence-looking line in the recovered tail becomes structure and stops counting as a logical line. The invariant now reads for what is true (unchanged when the abandoned tail has no fence-looking line, one line lower per reclassified marker otherwise) and both halves are pinned by a test, the counterexample included (`test_the_recovery_moves_height_when_the_tail_carries_a_fence`: 6 against 4 on a document both readings find the same two headings in). `CLAUDE.md:239-251` states the same thing with `brace.py` as the reference case, measured: an unterminated `/*` reads `logical_loc` 9 either way, `confidence` `medium` -> `low`.
  **Measured:** suite 475 -> 487, all green; 10 of the 12 `FenceAccountingTests` fail or error on `98c95ff` (the other two are the unchanged-behaviour pins), and 3 of them fail on the first attempt's quadratic version - the exact `parse_error` assertion, the size guard, and the two-pass bound, which measured 30,729,600 fence matches against the 19,204 allowed. Blast radius, both readers run over the same repository (118 files the walker finds that parse as code or markup, nine compared fields): 117 byte-identical, `README.md` the only file that moves - `logical_loc` 1289 -> 1290, floors 2 -> 18, `doc_lines` 101 -> 938 - and it moves because the old reader mis-paired it, not because the recovery fired. A 300-document well-formed corpus is identical on all seven fields for the 200 documents without a longer-than-3-backtick run, and moves by `logical_loc` +2 / `doc_lines` -1 for the 100 that carry a nested ``` inside a ```` block - the same mis-pairing, isolated. **README.md's own stray fence at :40 is untouched and still IMP-091's.**
- **Notes:** 2 attempts (MAX_ATTEMPTS 3). Attempt 1 returned FAIL: the recovery loop was quadratic (40.1 s on a 19,200-line file, ~4x per doubling, uncapped), `parse_error` reported invented counts, and a **false** invariant ("`logical_loc` is identical under both readings" — measured 4 vs 6) was published in `markup.py`, `CLAUDE.md:125-127` and `CLAUDE.md:233-239`. Attempt 2 replaced peel-until-stable with a single abandoned opener plus `MAX_RECOVERY_BYTES`: **linear, 1.97-2.04x per doubling** vs attempt 1's 3.82-4.01x, at ~2.3x the pre-change cost. The false invariant is retracted and replaced with a true narrow statement, verified against 18 adversarial fixtures and a 4,000-doc fuzz with 0 violations. Suite 475 -> 487 (`test_parsers.py` 65 OK); 10 of 12 new tests fail on `98c95ff`, 3 of 12 on attempt 1; the structural bound measured 19,200 matches where attempt 1 measured 30,729,600. `selftest --check` exit 0; `build` exit 0; `verify_city.mjs` 15 states / 0 red / 153-153. AC2 was internally contradictory and is amended narrowly. `README.md` left untouched (its fence is `IMP-091`). Known limitation disclosed and pinned: with two or more stray openers the tail below the second is still lost — filed as **IMP-139**; the guard's bytes-vs-characters mismatch filed as **IMP-140**. `docs/FEATURES.md` Z-244's `Where:` pointers are now stale by ~50 lines and untracked.
### IMP-061 — Dispose `customDepthMaterial` in `disposeGroup`

- Dispose `customDepthMaterial` in `disposeGroup`

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** `viewer/js/main.js:2568-2576`, `viewer/js/facade.js:462-463`, `viewer/js/city.js:1569`, `viewer/js/city.js:2198`, `viewer/js/city.js:2247`
- **Intent:** Stop the monotone `MeshDepthMaterial` leak that makes a long tour grow the page's memory for the life of the session, for anyone who leaves the viewer running.
- **Acceptance criteria:** 1. `disposeGroup` traverses `customDepthMaterial` and calls `.dispose()` on it, and also handles a material *array* and any texture reachable from a `ShaderMaterial` uniform. 2. `python3 zion.py build . -o .improve/artifacts/demo-city` and the full suite stay green, and the `?selftest=1` run reports the same number of `check()` results as before (derived, not hardcoded, via `python3 zion.py selftest --check`).
- **Verification method:** Python test only — a new `unittest.TestCase` in `tests/test_architecture.py` reads `viewer/js/main.js` and asserts the `disposeGroup` body references `customDepthMaterial` and `.dispose()`, and asserts `viewer/js/facade.js` still mints one per mesh so the two facts stay paired; then `python3 -m unittest discover -s tests -p 'test_*.py'`.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)

### IMP-062 — Bound the file-supplied `count` in `decodeStrings`

- Bound the file-supplied `count` in `decodeStrings`

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** `viewer/js/loader.js:58-67`, `viewer/js/loader.js:134`, `viewer/js/loader.js:250`, `viewer/js/loader.js:259`
- **Intent:** Turn a truncated or hostile `strings.bin` from a dead viewer at boot into a named, reportable error, so a bad artifact never takes the page down.
- **Acceptance criteria:** 1. `count` is checked against `Math.floor((bytes.byteLength - 12) / 4)` and against a hard ceiling before `new Array(count)` is reached, and each `length` read is bounds-checked against the buffer. 2. A file that fails the check throws an `Error` whose message names `strings.bin` and the byte length, which `boot()`'s existing catch (`viewer/js/main.js:8027-8033`) already renders in `#loading`.
- **Verification method:** Python test only — a new test in `tests/test_emit.py` reads `viewer/js/loader.js` and asserts the `decodeStrings` body contains a comparison of `count` against a constant ceiling *and* against the buffer length, and that the throw message contains `strings.bin`; then `python3 -m unittest discover -s tests -p 'test_*.py'`.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)

### IMP-063 — Render one legend group heading per group

- Render one legend group heading per group

- **Status:** TODO
- **Category:** visual-design    **Type:** bug-fix
- **Area / files:** `viewer/js/main.js:617-624`, `analyzer/emit.py:48` (`LEGEND_SPEC`)
- **Intent:** Stop the City Guide from printing 18 group headings for 7 groups, so the legend reads as the 57-row list it is and not as a repeating mess.
- **Acceptance criteria:** 1. The heading is emitted on a *first sighting* (a `Set`, or one grouping pass over `manifest.legend`), not on a change from the previous row, and the count of `.g-group` headings equals the number of distinct `group` values in `manifest.legend`. 2. `analyzer/emit.py` is not re-sorted — the viewer's loop must not depend on the order of an array it does not own — and the row order itself is unchanged.
- **Verification method:** Python test only — a new test in `tests/test_emit.py` asserts the `renderGuide` body in `viewer/js/main.js` uses a `Set` of seen headings rather than a single `group` variable, and a second test builds a city and asserts `len({row[3] for row in emit.LEGEND_SPEC}) == 7` so the seven-group fact is pinned for the viewer's check to consume; Playwright step `01-default-desktop` at 1280x900 then shows 7 headings, not 18.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)

### IMP-091 — Close the unclosed code fence at README.md:40

- Close the unclosed code fence at README.md:40

- **Status:** TODO
- **Category:** documentation    **Type:** bug-fix
- **Area / files:** README.md:40 (the fence that opens here is not closed until README.md:327); it swallows the three headings at README.md:48 (`## The legend`), :203 (`### The five new cards`) and :296 (`### Structure, ownership, tests and change`), plus the 52-row table at README.md:52-103
- **Intent:** The three headings at README.md:48, :203 and :296 and the whole legend table render as monospace code on GitHub, so every `#the-legend` anchor is dead and the document's design section is invisible. The file has 21 `^#+ ` headings; exactly three of them are inside the fence.
- **Acceptance criteria:** 1. `grep -c '^```' README.md` returns an even number (it is 33 today). 2. `## The legend` (README.md:48), `### The five new cards` (:203) and `### Structure, ownership, tests and change` (:296) are headings again, and the table at :52-103 renders as a table. 3. No prose between lines 40 and 327 is deleted or moved - only the missing fence is added. 4. A new `tests/test_docs.py::MarkdownFenceTests` toggles state on every `^``` ` line of every `*.md` at the repo root, asserts the fence count is even, and asserts no `## ` heading falls inside an open fence.
- **Verification method:** new `tests/test_docs.py::MarkdownFenceTests` toggles state on every `^```` line of `README.md`, asserts the fence count is even and that no `## ` heading falls inside an open fence; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)
- **Notes:** Corrected - the biggest factual error found in the backlog. The original claimed "7 of README.md's 24 headings" were swallowed and cited README.md:203, :296, :384, :462, :550 and :601. Only :203 and :296 (plus :48) are inside the fence; :384, :462, :550 and :601 are already headings, and the file has 21 headings, not 24.

### IMP-092 — Add an install-and-prerequisites section naming Python 3.9

- Add an install-and-prerequisites section naming Python 3.9

- **Status:** TODO
- **Category:** onboarding    **Type:** new-feature
- **Area / files:** new `## Install and requirements` section after `README.md:45`; the words "Python 3" appear in none of `README.md`, `CLAUDE.md`, `zion.py`, `.github/workflows/pages-vllm.yml`
- **Intent:** a reader cloning the repo cannot learn that Python ≥ 3.9 and `git` are required, and with no `pyproject.toml`, `setup.py` or `requirements.txt` in the tree, `git clone` *is* the install step.
- **Acceptance criteria:** 1. The section states the install (`git clone` then `python3 zion.py --help`), the floor (`Python 3.9 or newer`), that `git` must be on `PATH`, and that there are no third-party packages and no install step. 2. It names the one caveat: CI exercises 3.12 (`pages-vllm.yml:35`) while the floor is 3.9. 3. `grep -c "3\.9" README.md` is non-zero.
- **Verification method:** new `tests/test_docs.py::PrerequisitesTests` asserts the heading exists and that its text contains `git clone` and `3.9`; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)

### IMP-093 — Correct the `serve` command's "open a browser" claim

- Correct the `serve` command's "open a browser" claim

- **Status:** TODO
- **Category:** documentation    **Type:** bug-fix
- **Area / files:** `README.md:23`; `--open` is declared `action="store_true"` at `zion.py:707` and honoured only at `zion.py:433-434`; the same claim is repeated in the module docstring at `zion.py:7`
- **Intent:** the single documented "just show me" command leaves the user staring at a terminal, because `--open` is opt-in and appears nowhere in the README's command list.
- **Acceptance criteria:** 1. The README's `serve` line either passes `--open` or states that a browser opens only when `--open` is given. 2. `zion.py:7` says the same. 3. A new test greps every `zion.py <subcommand>` mention in `README.md:20-28`, asserts each subcommand exists in `python3 zion.py --help`, and asserts the serve line agrees with the real parser default (`zion.build_parser().parse_args(["serve", "r"]).open is False`).
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_docs.py'` (new `ServeClaimTests`, which imports `zion.build_parser`)
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)

### IMP-094 — Replace the flat command block with an ordered quickstart

- Replace the flat command block with an ordered quickstart

- **Status:** TODO
- **Category:** onboarding    **Type:** docs
- **Area / files:** `README.md:20-28` (seven commands, no ordering) and `README.md:30-39` (where a city is written); viewer orientation table at `README.md:724-733`
- **Intent:** a newcomer cannot tell that `stats` is the safe no-artifacts first step or that `serve` is the one-liner that reaches a city, because seven commands sit at equal weight with two `--compare` examples mixed in.
- **Acceptance criteria:** 1. The block becomes a numbered 1→2→3 quickstart whose first command is `stats` and whose last is `serve <repo> --open`, with `report`, `selftest` and both `--compare` examples demoted to a separate "other commands" block. 2. The "where a city is written" paragraph appears before the first command. 3. **AMENDED — the original text was factually wrong:** it named the City Guide as `C`, but `C` opens City Hall (`viewer/js/main.js:4978`) and `L` toggles the City Guide (`viewer/js/main.js:4982`). `R` frames the whole plan (`viewer/js/main.js:4952`) and is already documented inside the `P` row at `README.md:724`, so it needs no row of its own. The corrected criterion: the block names the first viewer actions using the **real** bindings, so the CLI path and the viewer path form one first-run route.
- **Verification method:** new `tests/test_docs.py::QuickstartTests` asserts the first `python3 zion.py` invocation in `README.md` is `stats`, that a `serve` line containing `--open` precedes the first `--compare` line, and that the quickstart lines are numbered; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 25  (5 × 5 ÷ 1)

### IMP-002 — Bound the quadratic `_RE_METHOD_FORM` method-shape pattern

- Bound the quadratic `_RE_METHOD_FORM` method-shape pattern

- **Status:** TODO
- **Category:** security    **Type:** bug-fix
- **Area / files:** analyzer/parse/brace.py:51-56 (`_RE_METHOD_FORM`), analyzer/parse/brace.py:59 (`METHOD_FORM_LANGS`), analyzer/parse/brace.py:45-49 (`_RE_ASSIGN_FN`, for the two-pass shape to match)
- **Intent:** `(?:(?:public|…|\s)+)` is a `+` over an alternation that includes `\s`, and the class after the lazy quantifier also contains `\s`, so a long whitespace run is re-partitioned O(n²) ways per start position on every line of every java/c/cpp/csharp/kotlin/scala/dart/groovy file — a ReDoS-shaped stall on minified or generated Java/C input.
- **Acceptance criteria:** 1. `_RE_METHOD_FORM` no longer contains an unbounded quantifier over a character class that includes `\s` (either the modifier prefix and return-type/name shape are matched in two passes, or the middle class is bounded to `[^\n]{0,200}`). 2. A new `tests/test_parsers.py` test parses a synthetic 200-line Java file whose every line is 4,000 spaces and completes in under 2 seconds on the same machine where the pre-change pattern takes more than 30 seconds. 3. Existing floor extraction for java, cpp, csharp, kotlin, dart, groovy and scala still finds the same floors (existing `tests/test_parsers.py` unchanged and green).
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 20

### IMP-003 — Turn a `serve` port clash into a one-line error with exit 2

- Turn a `serve` port clash into a one-line error with exit 2

- **Status:** TODO
- **Category:** error-handling    **Type:** bug-fix
- **Area / files:** zion.py:427 (`with Server(("127.0.0.1", args.port), QuietHandler)` is unguarded), zion.py:421-426 (`Server` subclass), zion.py:376-420 (`cmd_serve`)
- **Intent:** `zion serve --port <bound>` raises a raw `OSError` and prints a 14-line traceback with exit 1 (reproduced), so a scripted port conflict is indistinguishable from a crash.
- **Acceptance criteria:** 1. Binding an already-bound loopback port prints exactly `error: cannot bind 127.0.0.1:<port>: address already in use` on stderr and exits 2. 2. No Python traceback appears on stderr in that case. 3. A new `tests/test_cli.py::ServePortClashTests` binds a socket on an ephemeral port, runs `zion.py serve` against it, and asserts exit status 2 plus the message, and asserts a free port still exits 0 under the existing serve tests.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20

### IMP-004 — Reject an unknown `--fail-on` condition with exit 2

- Reject an unknown `--fail-on` condition with exit 2

- **Status:** TODO
- **Category:** error-handling    **Type:** bug-fix
- **Area / files:** analyzer/report.py:693-734 (`evaluate_gates`, unknown condition pushed to `skipped` at :732), zion.py:718-721 (`p_report.add_argument("--fail-on", …)`), zion.py:355-367 (gate exit code: `failures` → 1, otherwise 0)
- **Intent:** `zion report --fail-on nonsense` prints `- ⚠️ not evaluated: nonsense: unknown condition` and exits 0 (reproduced), so a typo in a CI gate silently passes and there is no `unknown` condition name that a name check could catch.
- **Acceptance criteria:** 1. `--fail-on nonsense` exits 2 with `error: unknown --fail-on condition: nonsense` and prints the accepted condition names. 2. A new `tests/test_cli.py::FailOnUnknownConditionTests` asserts every condition `evaluate_gates` accepts still yields exit 0 or 1 and never 2, and that each of `report.TOTAL_KEYS`, `report.SIGNAL_ALIASES`, the `-up` forms and the `new-` forms is accepted. 3. README.md and CLAUDE.md each gain one line stating that an unknown condition now exits 2 (documented migration for the changed exit code).
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 20

### IMP-005 — Parse git timestamps as UTC so age, heat and census are machine-independent

- Parse git timestamps as UTC so age, heat and census are machine-independent

- **Status:** TODO
- **Category:** correctness    **Type:** bug-fix
- **Area / files:** analyzer/gitmeta.py:454-479 (`_iso_to_ts`, naive `strptime` fallback at :474), analyzer/history.py:259 (`headTs` in `summary.json`), analyzer/gitmeta.py:406-412 (consumer of `ts`)
- **Intent:** The `ValueError` fallback builds a **naive** datetime and `.timestamp()` then interprets it in the machine's local timezone, so the same clone yields different `age_days`, `cranes`, `heat` and `census.json` on a UTC box vs an Asia/Tokyo box — and only on Python 3.9/3.10, where `fromisoformat` rejects git's nanosecond `%aI` output (CI pins 3.12 and never runs the branch).
- **Acceptance criteria:** 1. `_iso_to_ts` truncates fractional seconds and parses with an explicit UTC offset, so no naive datetime ever reaches `.timestamp()`. 2. A new `tests/test_gitmeta.py::IsoTimestampIsUtcTests` runs two subprocesses with `TZ=UTC` and `TZ=Asia/Tokyo` and asserts `_iso_to_ts("2024-01-01T10:00:00.123456789+09:00")` returns the identical float in both. 3. The same test asserts a nanosecond ISO string parses rather than returning 0.0.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 20

### IMP-006 — Add a test that fails if `FLAG2_*` and `FLAG_BITS2` drift apart

- Add a test that fails if `FLAG2_*` and `FLAG_BITS2` drift apart

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** analyzer/emit.py:2226-2239 (`FLAG2_ZOMBIE` :2226, `FLAG2_REVERT_HEAVY` :2232, `FLAG2_SOLE_FLOOR` :2239), viewer/js/facets.js:58-62 (`FLAG_BITS2`), whose comment at :48-56 states "nothing below asserts the two agree", tests/test_third_layer.py:304-325 (the existing partial `FLAG_*` mirror)
- **Intent:** `city.json`'s `flags2` column is produced by Python and read by the viewer with no machine check, so swapping `FLAG2_ZOMBIE`'s and `FLAG2_REVERT_HEAVY`'s bits silently re-labels every `is:revertheavy` query; the append-only rule makes such a swap a format break.
- **Acceptance criteria:** 1. A new `tests/test_third_layer.py::Flag2MirrorTests` parses every `FLAG2_* = 1 << N` constant out of `analyzer/emit.py` and asserts a same-named key with the identical bit exists in `viewer/js/facets.js` `FLAG_BITS2`, and that no bit index is used twice on either side. 2. The same helper is run over a one-entry in-memory sample table in which one key is renamed, and the test asserts it raises. 3. The comment at `facets.js:48-56` claiming nothing asserts agreement is updated to name this test.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20
- **Notes:** Corrected: `FLAG_BITS2` is at facets.js:58, not :46; the "nothing below asserts" comment spans :48-56; the existing partial mirror test is `test_viewer_flag_bits_and_legend_rows_match_the_emitter` at test_third_layer.py:304.

### IMP-007 — Add a test that fails if `SIGNALS`, `TOTAL_KEYS`, `BUDGETS` and `--fail-on` drift apart

- Add a test that fails if `SIGNALS`, `TOTAL_KEYS`, `BUDGETS` and `--fail-on` drift apart

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** analyzer/history.py:48-65 (`SIGNALS`, 15 names), analyzer/report.py:67-87 (`TOTAL_KEYS`, 26 keys), analyzer/report.py:89-94 (`BUDGETS`, 4 keys), analyzer/report.py:95-103 (`SIGNAL_ALIASES`, 25 keys), analyzer/report.py:693-734 (`evaluate_gates`), zion.py:718-721 (`--fail-on` help), analyzer/grades.py:38-65 (`WEIGHTS`, 17 keys)
- **Intent:** Four tables that must agree on the same signal vocabulary have no shared check. Measured against the tree: `TOTAL_KEYS` holds 26 keys, `SIGNAL_ALIASES` 25, `history.SIGNALS` 15 names, the `--fail-on` help string names 13, and a signal with no `TOTAL_KEYS` entry is silently un-gateable.
- **Acceptance criteria:** 1. A new `tests/test_report.py::GateVocabularyTests` asserts every key of `report.TOTAL_KEYS` and `report.SIGNAL_ALIASES` resolves in `evaluate_gates` and appears in `zion.py report --help`'s condition list. 2. Every `history.SIGNALS` name is either a `TOTAL_KEYS` key or named in one new constant `UNGATED_SIGNALS` whose value is asserted to be a superset of the measured exception list. 3. Every `grades.WEIGHTS` key is either a `SIGNALS` name or named in one new constant `RESERVED_WEIGHTS`, whose measured value today is exactly `{'unowned', 'debt'}`.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_report.py'` (new file) and `python3 zion.py report --help`
- **Effort:** S    **Risk:** low    **Depends on:** IMP-010    **Depends on:** IMP-010
- **Priority score:** 20
- **Notes:** Absorbed IMP-017 (grades.WEIGHTS vs history.SIGNALS drift); its criteria are now 2 and 3 here. Corrected: `BUDGETS` is at report.py:89-94, not :87-93; `TOTAL_KEYS` holds 26 keys and `SIGNAL_ALIASES` 25, not "21 names" and "24 aliases".

### IMP-008 — Add a test that fails if `build_single_file`'s HTML literals drift from `index.html`

- Add a test that fails if `build_single_file`'s HTML literals drift from `index.html`

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** analyzer/emit.py:3153-3180 (`importmap` construction at :3153, `import('./js/main.js')` rewrite at :3166, `</script>` splice at :3162, `hud.css` link rewrite at :3178), viewer/index.html
- **Intent:** Four hardcoded HTML literals in Python must match `viewer/index.html` byte for byte; renaming any one in the HTML silently emits a broken `city.html` that no existing test opens.
- **Acceptance criteria:** 1. A new `tests/test_emit.py::SingleFileLiteralTests` asserts each of the four literals `'<script type="importmap">'`, `'</script>'`, `"import('./js/main.js')"`, `'<link rel="stylesheet" href="./css/hud.css">'` occurs verbatim in `viewer/index.html` and is the literal `analyzer/emit.py` rewrites. 2. The test builds a scratch city with `--single-file` and asserts the output contains exactly one `<script type="importmap">`, contains no `import('./js/main.js')`, and that its importmap JSON parses and lists every `zion/*` module key. 3. All four literals live in one named constant in `analyzer/emit.py` so the next rename has a single site to update.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20

### IMP-034 — Fall back to the regex `pyproject` reader instead of declaring nothing

- Fall back to the regex `pyproject` reader instead of declaring nothing

- **Status:** TODO
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** `analyzer/deps.py:136-143` (`_pyproject`), `analyzer/deps.py:246` (`_pyproject_regex`, the 3.9 path), `analyzer/deps.py:421-435` (`finalize_deps` undeclared set), `docs/FEATURE_IMPROVEMENTS.md` (`--fail-on undeclared-dep` coupling)
- **Intent:** On Python 3.11+ a single trailing comma in `pyproject.toml`'s `dependencies` makes `_pyproject` return an empty set, so every package in the repository reads as undeclared and `--fail-on undeclared-dep` fails a correct build.
- **Acceptance criteria:** 1. A `pyproject.toml` with a trailing comma in `project.dependencies` still yields its package in `analysis.externals["packages"]`; 2. the `tomllib` success path is unchanged for well-formed input; 3. the file still parses under Python 3.9, where the regex path was already the only path.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_trade_and_clones.py::test_a_malformed_pyproject_still_declares_what_it_can`)
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-064 — Make Escape close every open full-cell panel

- Make Escape close every open full-cell panel

- **Status:** TODO
- **Category:** accessibility    **Type:** improvement
- **Area / files:** `viewer/js/main.js:4962-4971`, `viewer/js/main.js:3227-3233`, `viewer/js/inspector.js:673-674`, `viewer/js/tour.js:35-37`
- **Intent:** Give a keyboard user one consistent way out of the detail overlay, City Hall, the vault and the inspector, instead of a close button that only some panels have.
- **Acceptance criteria:** 1. The `case 'Escape':` branch handles `#detail-overlay`, `#vault` and `#inspector` in addition to interior/City Hall/tour, and each returns focus to the element that opened the panel. 2. The overlay close is reached from the keyboard in the same order as its open, and the `capture-log` `escape-closes-inspector` check flips from documenting non-closure to asserting closure.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/main.js`, extracts the `case 'Escape':` block, and asserts it contains `detail-overlay`, `vault` and `inspector`; Playwright step `24-detail-overlay` at 1280x900 confirms the visual close.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-065 — Guard the collision grid against a non-finite building position

- Guard the collision grid against a non-finite building position

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** `viewer/js/collision.js:29-46`, `viewer/js/main.js:2640`
- **Intent:** Make one malformed chunk record visible instead of silently letting walk mode walk through a building, for anyone debugging a half-written city.
- **Acceptance criteria:** 1. `collision.js:29-30` rejects a record whose `x`/`y` is not finite (skip it and count it) instead of producing a `"NaN,NaN"` cell key, and the skip is observable — a counter is exposed on the grid. 2. A record with a missing `x` does not reduce `grid.count` and does not appear in `grid.cells`, verified by a unit test of the grid against a synthetic placed list.
- **Verification method:** Python test only — a new test in `tests/test_walk.py` reads `viewer/js/collision.js` and asserts the `minX`/`minZ` lines carry a `Number.isFinite` guard and that the cell key is only computed after it; then `python3 -m unittest discover -s tests -p 'test_*.py'`.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-066 — Guard every manifest read the boot path makes unguarded

- Guard every manifest read the boot path makes unguarded

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** `viewer/js/main.js:8175-8176`, `viewer/js/main.js:4695`, `viewer/js/main.js:7992-7994`
- **Intent:** Stop a manifest with a missing or partial `camera` block from writing `undefined` into the projection matrix and turning every frame, raycast and label into NaN.
- **Acceptance criteria:** 1. `camera.far`/`camera.fov` are read through the same guard `main.js:4695` already uses (`manifest.camera ? … : 60`), and a non-finite value leaves the field alone. 2. `maxHeightOf` no longer spreads an unbounded district list into `Math.max` and no longer dereferences `d.skyline` unguarded; a manifest with >65 000 districts returns a number instead of throwing `RangeError`.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/main.js` and asserts neither line is a bare `manifest.camera.far` / `manifest.camera.fov` assignment, and that `maxHeightOf` contains a `reduce` or an explicit loop rather than a spread; then the full suite.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-067 — Re-read `devicePixelRatio` when it changes

- Re-read `devicePixelRatio` when it changes

- **Status:** TODO
- **Category:** responsiveness    **Type:** bug-fix
- **Area / files:** `viewer/js/main.js:114`, `viewer/js/main.js:148-157`, `viewer/js/minimap.js:209-224`
- **Intent:** Stop the 3D canvas rendering at a stale pixel ratio after a browser zoom, an OS scale change or a move to a second display, which is what makes a retina laptop's city look blurry for the rest of the session.
- **Acceptance criteria:** 1. `resize()` re-reads `window.devicePixelRatio`, clamps it the same way `minimap.js:212` does, and calls `setPixelRatio` when the value changed. 2. A `matchMedia('(resolution: …)')` change listener re-runs `resize()`, and `renderer.getPixelRatio()` equals `min(devicePixelRatio, 2)` after a synthetic ratio change.
- **Verification method:** Python test only — a new test in `tests/test_layout.py` reads `viewer/js/main.js` and asserts `setPixelRatio` appears at least twice, the second time inside `resize()` and reading `window.devicePixelRatio`, and asserts a `matchMedia` change listener exists; Playwright step `01-default-desktop` at 1280x900 must show no new console errors.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-068 — Make `detail.html` reject a non-numeric id and set its own title

- Make `detail.html` reject a non-numeric id and set its own title

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** `viewer/js/detail.js:536-537`, `viewer/js/detail.js:143-147`, `viewer/js/detail.js:341-345`, `viewer/js/detail.js:35-38`, `viewer/detail.html:19`
- **Intent:** Stop `detail.html?b=does-not-exist` printing "Building NaN was not found in this city." over a heading permanently stuck on `loading…`, so a bad shared link explains itself.
- **Acceptance criteria:** 1. `Number.isInteger` (or `Number.isFinite`) guards both parsed parameters before any render branch is entered, and a rejected parameter renders "That link does not name a building in this city" with the existing back link. 2. Both not-found branches set `title.textContent` before their early `return`, so `#detail-title` never survives as `loading…`.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/detail.js` and asserts the `boot()` body contains `Number.isInteger(buildingId)` and `Number.isInteger(districtId)`, and asserts the `renderBuilding` not-found branch assigns `title.textContent` before its `return`; Playwright step `38-detail-page-bogus-id` at 1280x900 is the visual confirmation.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-069 — Give every expander `aria-controls` and every control a visible focus ring

- Give every expander `aria-controls` and every control a visible focus ring

- **Status:** TODO
- **Category:** accessibility    **Type:** improvement
- **Area / files:** `viewer/js/main.js:441`, `viewer/js/minimap.js:163`, `viewer/css/hud.css:245`, `viewer/css/hud.css:314`
- **Intent:** Close the 43-entry `expandedNoControls` list and the four unringed control classes, so a screen-reader user is told what an expander owns and a keyboard user can see where focus is.
- **Acceptance criteria:** 1. Every `.g-name` expander sets `aria-controls` pointing at a real `id` on its `.g-more` panel, and `.minimap-toggle` sets `aria-controls` to the minimap wrapper. 2. `:focus-visible` outlines exist for `.minimap-pill`, `.chip-dim`, `.chip-btn` and `.brief-item`, and the `?selftest=1` `expandedNoControls` list is empty.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/main.js` between lines 400 and 460 and asserts `aria-controls` is set alongside `aria-expanded`, reads `viewer/js/minimap.js` and asserts the `aria-expanded` assignment is preceded by an `aria-controls` assignment, and regexes `viewer/css/hud.css` for a `:focus-visible` rule naming each of the four classes.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-070 — Raise the four sub-4.5:1 legend and accent values

- Raise the four sub-4.5:1 legend and accent values

- **Status:** TODO
- **Category:** accessibility    **Type:** improvement
- **Area / files:** `viewer/css/hud.css:25`, `viewer/css/hud.css:106`, `viewer/css/hud.css:315-324`, `viewer/css/hud.css:326`, `viewer/css/hud.css:330`
- **Intent:** Make the legend's "off", "not drawn" and "always" states and the tooltip border actually readable, for anyone on a dim screen or with low vision.
- **Acceptance criteria:** 1. `.g-badge` is at least 10px, `.key-row.off` text reaches 4.5:1 on `--panel-solid`, `.key-row.disabled` opacity is at least 0.85, and `--accent-dim` reaches 3:1. 2. `#city-subtitle` gets its own backing surface so the 11.5px dim text survives a white facade behind it (visible in `01-default-desktop.png`, `04-filter-health.png`, `23-inspector-selected.png`).
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` regexes `viewer/css/hud.css` and asserts the `.g-badge` block contains `font-size: 10px`, that the old `.key-row.off … #64748b` declaration is gone, that `.key-row.disabled { opacity: 0.85; }` is present, that `--accent-dim` is declared at a value of at least 3:1, and that the `#city-subtitle` block contains `background:`.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-071 — Extend the typing guard to `SELECT`, `BUTTON` and range inputs

- Extend the typing guard to `SELECT`, `BUTTON` and range inputs

- **Status:** TODO
- **Category:** accessibility    **Type:** bug-fix
- **Area / files:** `viewer/js/main.js:4876`, `viewer/js/main.js:4874-4892`
- **Intent:** Stop a focused dropdown or a lit-windows slider from also moving the camera, so a keyboard user adjusting a control is not teleported by the same keystroke.
- **Acceptance criteria:** 1. The `typing` expression covers `INPUT`, `TEXTAREA`, `SELECT` and `BUTTON`, and `/` and the global movement keys are gated on it. 2. Focusing `#lens-select` and pressing `W` changes neither `context.fly.position` nor the lens, asserted by a new `?selftest=1` check named `camera-keys-ignored-in-a-control`.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/main.js` and asserts the `typing` expression includes `'SELECT'` and `'BUTTON'`, and asserts the string `camera-keys-ignored-in-a-control` appears inside `runSelfTest`; `python3 zion.py selftest --check` must still derive the new total rather than a hardcoded one.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-072 — Honour `prefers-reduced-motion` in every flight, and observe it live

- Honour `prefers-reduced-motion` in every flight, and observe it live

- **Status:** TODO
- **Category:** accessibility    **Type:** improvement
- **Area / files:** `viewer/js/cameras.js:605-620`, `viewer/js/cameras.js:565`, `viewer/js/main.js:66`, `viewer/js/main.js:4543`
- **Intent:** Make the 1.4s eased camera flight and the unbounded orbit spin obey the reader's reduced-motion setting, including when they turn it on mid-session.
- **Acceptance criteria:** 1. `CameraFlight` takes a `reducedMotion` flag and snaps instead of easing when it is set, and `TopCamera.zoomBy` steps instantly. 2. `main.js:66` attaches a `change` listener to the `MediaQueryList` and re-evaluates `reducedMotion`, and `toggleSpin()` refuses to spin under reduce.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/cameras.js` and asserts `reducedMotion` appears inside the `CameraFlight` class body and inside `zoomBy`, and reads `viewer/js/main.js` to assert a `MediaQueryList` `addEventListener('change'` call exists; Playwright step `13-walk-mode` at 1280x900 must show no new console errors.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-073 — Set `touch-action: none` on the canvas and give touch its own drag threshold

- Set `touch-action: none` on the canvas and give touch its own drag threshold

- **Status:** TODO
- **Category:** responsiveness    **Type:** improvement
- **Area / files:** `viewer/css/hud.css:42`, `viewer/js/main.js:4360`, `viewer/js/main.js:4394-4435`
- **Intent:** Stop a one-finger drag on a phone from scrolling the page instead of looking around, and let a finger *tap* on a small building inspect it.
- **Acceptance criteria:** 1. `#scene` declares `touch-action: none` in the base rule, not only under `(pointer: coarse)`. 2. `main.js` declares a `TOUCH_DRAG_THRESHOLD` (>= 10px) and uses it in `pointerup` for `event.pointerType === 'touch'`, so a 5px finger tap inspects and a 40px drag does not.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts the `#scene` block in `viewer/css/hud.css` contains `touch-action: none` and that `viewer/js/main.js` declares `TOUCH_DRAG_THRESHOLD` and references `pointerType` in the `pointerup` handler; Playwright step `19-mobile-default` at 390x844 is the visual check.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-074 — Collapse the 14-key footer list behind a `<details>` on phones

- Collapse the 14-key footer list behind a `<details>` on phones

- **Status:** TODO
- **Category:** responsiveness    **Type:** improvement
- **Area / files:** `viewer/index.html:262-277`, `viewer/css/hud.css:1617`, `viewer/css/hud.css:1538`
- **Intent:** Give the city back its ~140px of phone viewport, so the 390px layout is not 17% pure reference text above a ~4%-tall sliver of actual city (`19-mobile-default.png`).
- **Acceptance criteria:** 1. The `.keys` block is a `<details class="keys-block">` with a `<summary>` that names itself and shows a live binding count, and the desktop rendering is unchanged. 2. Inside `@media (max-width: 900px)` the block is collapsed by default (`details:not([open])` or a rule that hides `.keys`), and the footer no longer exceeds 96px tall at 390x844.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts `viewer/index.html` contains `<details class="keys-block"` with a `<summary>`, and asserts the `@media (max-width: 900px)` block in `viewer/css/hud.css` contains a rule hiding `.keys` by default; Playwright step `19-mobile-default` at 390x844 measures the footer.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-095 — Serve tests on `--port 0` instead of the literal 8931

- Serve tests on `--port 0` instead of the literal 8931

- **Status:** TODO
- **Category:** testing    **Type:** bug-fix
- **Area / files:** `tests/test_cli.py:242` (`port = 8931`) and the assertion at `tests/test_cli.py:258-259`; compare the correct form at `tests/test_cli.py:225`, `:265`, `:289`
- **Intent:** the only serve test that names a literal port fails whenever anything else holds 8931 — already reproduced in this workspace — so the suite's most valuable end-to-end test is its most likely flake.
- **Acceptance criteria:** 1. `grep -c 8931 tests/test_cli.py` returns 0. 2. The test passes `--port 0` and parses the printed URL exactly as `tests/test_cli.py:225` does. 3. With an unrelated `python3 -m http.server 8931 --bind 127.0.0.1` listening, `python3 -m unittest discover -s tests -p 'test_cli.py'` still reports OK.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_cli.py'`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-096 — Add tests/conftest.py so both runners collect the same tests

- Add tests/conftest.py so both runners collect the same tests

- **Status:** TODO
- **Category:** testing    **Type:** tooling
- **Area / files:** new `tests/conftest.py`; the phantom nodes come from the data file `tests/fixtures/tiny-repo/beta/tests/test_pipeline.py`; the numbers quoted at `README.md:1182`, `README.md:1485`, `CLAUDE.md:37`
- **Intent:** pytest collects 3 tests out of a fixture repository while `unittest discover` does not, so the suite reports 458 or 461 depending on the runner and every "458 tests" sentence is only half true.
- **Acceptance criteria:** 1. `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests --collect-only -q` reports 458 with zero node ids under `tests/fixtures/`. 2. `python3 -m unittest discover -s tests -p 'test_*.py'` still reports 458 and no test is skipped or lost. 3. `README.md:1182`, `README.md:1485` and `CLAUDE.md:37` quote one number and name the runner that produces it.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests --collect-only -q` then `python3 -m unittest discover -s tests -p 'test_*.py'`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-098 — Stop a bare `zion.py bench` from writing 50,013 files

- Stop a bare `zion.py bench` from writing 50,013 files

- **Status:** TODO
- **Category:** cli-ergonomics    **Type:** bug-fix
- **Area / files:** `zion.py:724-728` (`action` has `default="generate"`, `nargs="?"`, and `--files` defaults to 50000; `--files` and `--dir` carry no `help=`), and `zion.py:451` (target defaults to `$CWD/bench/tmp/repo-<files>`)
- **Intent:** `zion.py bench` with no arguments runs a ~148 s, ~316 MB generation into the user's working directory — a footgun whose two governing flags are undocumented.
- **Acceptance criteria:** 1. Bare `python3 zion.py bench` prints the plan (target path, file count, commit count) and writes nothing. 2. Generation requires an explicit `bench generate --files N`, and `--files`/`--dir` have `help=` text and an explicit default. 3. The README records the old and new invocations as a migration note. 4. `python3 zion.py bench generate --files 200 --dir <tmp>` still exits 0.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_cli.py'` (new `BenchDefaultTests` asserting a bare `bench` creates no directory under `cwd`), then `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_cli.py -q`
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)

### IMP-099 — Close the ~67 ResourceWarnings leaking out of the test suite

- Close the ~67 ResourceWarnings leaking out of the test suite

- **Status:** TODO
- **Category:** testing    **Type:** improvement
- **Area / files:** tests/test_architecture.py:740-741, tests/test_third_layer.py:307, :312, :332, tests/test_cli.py:77-78 (bare `open(...)` and two long-lived log handles)
- **Intent:** every full-suite run prints ~67 `ResourceWarning: unclosed file` lines, which buries the one real warning the viewer self-test emits and makes the suite unusable as a CI signal.
- **Acceptance criteria:** 1. `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q -W error::ResourceWarning` passes with no unclosed-file failure. 2. grep -n '= open(' tests/test_*.py returns only handles closed in addCleanup/tearDown. 3. The test count is unchanged (461 passed under pytest, Ran 458 under unittest discover).
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 20  (4 × 5 ÷ 1)
- **Notes:** Corrected: `tests/support.py:40-43` was cited as a leak site; it is `_run()`, which uses `subprocess.run(..., capture_output=True)` and opens no file. The bare `open()` calls are the six listed above.

### IMP-009 — Stop clamping brace depth at zero so unbalanced source is reported

- Stop clamping brace depth at zero so unbalanced source is reported

- **Status:** TODO
- **Category:** correctness    **Type:** bug-fix
- **Area / files:** analyzer/parse/brace.py:361 (`depth = max(0, depth - 1)`), analyzer/parse/brace.py:560-575 (`block_end` extent per floor), analyzer/parse/brace.py:604-609 (the existing unterminated-literal demotion)
- **Intent:** A stray `}` at depth 0 clamps back to 0 instead of signalling, so a file with a missing brace reports `balanced=True` and `confidence="medium"` while every subsequent floor's `block_end` measures the wrong extent — reproduced by parsing a JS file with one deleted `}`.
- **Acceptance criteria:** 1. `brace.py` tracks a `negative_depth` flag and returns `balanced=False` plus a `parse_error` sentence naming the extra closing brace, following the pattern at :604-609. 2. A new `tests/test_parsers.py::UnbalancedBraceTests` parses a fixture with one deleted `}` and asserts `balanced is False` and a non-empty `parse_error`, while the balanced fixture still reports `balanced is True`. 3. Floor `end_line` values for the balanced fixture are byte-identical before and after the change (asserted against a pinned expectation in the test).
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 16

### IMP-035 — Never fall back to the wall clock for `recency_days`

- Never fall back to the wall clock for `recency_days`

- **Status:** TODO
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** analyzer/metrics.py:640 (`now = git.last_ts if ... else None`), analyzer/gitmeta.py:485 (`days_since` falls back to `time.time()`), analyzer/gitmeta.py:469 and :477 (`_iso_to_ts`'s two `value = 0.0` returns), analyzer/gitmeta.py:357-359 (`last_ts` only updated `if ts:`), analyzer/metrics.py:638 (the determinism comment it contradicts)
- **Intent:** A repository whose commit dates cannot be parsed builds a different city on every day, because recency is wall-clock-relative while age, heat and trend stay repository-relative.
- **Acceptance criteria:** 1. A repo with commits whose `%aI` is unparseable yields `recency_days == 0.0` for every file on two separate runs; 2. a repo with a readable `last_ts` is byte-identical to before; 3. `flags.notes` records that the age basis was unavailable rather than silently substituting a clock.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_gitmeta.py::test_recency_is_never_wall_clock_relative`)
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 16  (4 × 4 ÷ 1)
- **Notes:** Corrected: `_iso_to_ts` returns `0.0` at gitmeta.py:469 and :477; line :478 is the memo store, so the original citation pointed at the wrong statement.

### IMP-075 — Frame the whole city on first load

- Frame the whole city on first load

- **Status:** TODO
- **Category:** ux    **Type:** improvement
- **Area / files:** `viewer/js/main.js:8172-8177`, `viewer/js/cameras.js:117-129`, `viewer/js/cameras.js:276-284`, `analyzer/emit.py:394`
- **Intent:** Make a first-time visitor see the city rather than a corner of it, and make the emitted default pose a framing the reader can trust.
- **Acceptance criteria:** 1. After the first `rebuildCity` at boot the fly camera's target is the city centre and the eye is far enough back that >= 90% of `manifest.bounds` is inside the frustum at 60° fov. 2. A new `?selftest=1` check named `default-view-frames-the-city` reports the fraction of bounds corners inside the frustum, and is >= 0.9.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts the `boot()` tail calls a framing helper before `renderGuide()` and that the string `default-view-frames-the-city` appears in `runSelfTest`; the numeric half runs in the viewer's own self-test, derived via `python3 zion.py selftest --check`.
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 16  (4 × 4 ÷ 1)

### IMP-076 — Announce the camera mode and keep the scene's label current

- Announce the camera mode and keep the scene's label current

- **Status:** TODO
- **Category:** accessibility    **Type:** improvement
- **Area / files:** `viewer/js/main.js:4618`, `viewer/js/main.js:3258-3270`, `viewer/index.html:22-24`
- **Intent:** Stop a screen-reader user from hearing the static "seen from the camera" label while the viewer silently changes between fly, walk, orbit, plan and interior.
- **Acceptance criteria:** 1. `setMode` writes the new mode name into `#hud-live`, and rewrites `#scene`'s `aria-label` to name the mode and the current selection. 2. The label is never empty and the `role="img"` + `aria-describedby` wiring at `index.html:22-30` is preserved, so the existing self-test `scene-is-an-image` still passes.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts the `setMode` body in `viewer/js/main.js` references `hud-live` and calls `setAttribute('aria-label'` on the scene element, and asserts the `index.html` `aria-describedby="scene-description city-subtitle"` chain is intact.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 16  (4 × 4 ÷ 1)

### IMP-101 — Add a LICENSE and a licence section

- Add a LICENSE and a licence section

- **Status:** NEEDS-HUMAN
- **Category:** packaging    **Type:** new-feature
- **Area / files:** new `LICENSE` at the repo root and a `## Licence` section in `README.md` after `README.md:45`; `analyzer/owners.py` `CODEOWNERS_PATHS` already treats `LICENSE` as a first-class special file
- **Intent:** there is no licence file and no licence statement anywhere, while the README publishes a third party's repository as a live demo — a reader has no terms.
- **Acceptance criteria:** 1. `LICENSE` exists at the repo root, is non-empty, and names an SPDX identifier. 2. `README.md` has a `## Licence` section that links to it. 3. `python3 zion.py stats .` lists the licence among the detected special files.
- **Verification method:** new `tests/test_docs.py::LicenceTests` asserts `LICENSE` exists, is non-empty, that README.md links to it, and that the SPDX id named in both files matches; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 16  (4 × 4 ÷ 1)
- **Notes:** NEEDS-HUMAN (set by the critic): picking a licence is a decision only the repository owner can make. `MIT`, `Apache-2.0` and proprietary are mutually incompatible, the choice cannot be derived from the tree, and the README publishes a third party's repository as a live demo - so the terms matter. Once the SPDX id is supplied, the rest of the item (the file, the README section, the `stats` special-file detection) is a one-commit change. Do not implement until the id is stated.

### IMP-010 — Derive the `--fail-on` help text from the tables it documents

- Derive the `--fail-on` help text from the tables it documents

- **Status:** TODO
- **Category:** error-handling    **Type:** improvement
- **Area / files:** zion.py:718-721 (`--fail-on` help, 13 hand-listed conditions), analyzer/report.py:67-87 (`TOTAL_KEYS`, 26 keys), analyzer/report.py:89-94 (`BUDGETS`), analyzer/report.py:95-103 (`SIGNAL_ALIASES`), analyzer/report.py:693-734 (`evaluate_gates`)
- **Intent:** The help text names 13 of the **79** conditions the gate accepts (an earlier recon said 24; that was wrong — 26 bare + 26 `<signal>-up` + 25 `new-<signal>` + 2 budget), so a reader cannot discover `oversized`, `orphans`, `knowledge`, `bugprone`, `codes`, `undeclared`, the `<signal>-up` and `new-<signal>` forms without reading the source.
- **Acceptance criteria:** 1. `python3 zion.py report --help` lists, sorted, every condition name reachable through `report.TOTAL_KEYS`, `report.SIGNAL_ALIASES` and `report.BUDGETS`, plus the literal prefixes `<signal>-up` and `new-<signal>`; the text is built from those tables, not typed. 2. A new `tests/test_cli.py::FailOnHelpCompletenessTests` splits the rendered help into condition tokens and asserts each one is accepted by `evaluate_gates` (never "unknown"). 3. No condition name is removed or renamed, so every gate that works today still works; the exit-2 half of the same finding is IMP-004 and must not be implemented here.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15
- **Notes:** Absorbed IMP-049 and IMP-097 (both proposed help generation *and* exit 2). This item now owns help generation only; IMP-004 owns the unknown-condition exit code. Corrected: `TOTAL_KEYS` is at report.py:67-87 with 26 keys.
- **Extended after IMP-004:** also document that an **empty** `--fail-on ""` is rejected with exit 2 (absent is `None`, empty is `""`), since IMP-004 made that a behaviour change, and that exit 2 means "cannot start / impossible request" while exit 1 means "the gate fired". The accepted set is 79, not 13.
### IMP-011 — Make the configured clone thresholds actually decide twins

- Make the configured clone thresholds actually decide twins

- **Status:** TODO
- **Category:** correctness    **Type:** bug-fix
- **Area / files:** analyzer/architecture.py:862-884 (`_clone_note` prints the bar from `.zion/rules.json`), analyzer/architecture.py:231-232 (`CLONE_MIN_RUN_LINES` = 12, `CLONE_SHARE_RATIO` = 0.5), analyzer/clones.py:36-37 (`SHARE_RATIO` = 0.5, `SHARE_ABSOLUTE` = 12), analyzer/clones.py:242 (the live decision), analyzer/architecture.py:833-851 (`clone_twin`, the dead second implementation), analyzer/architecture.py:281-290 (`THRESHOLD_DEFAULTS`)
- **Intent:** `_clone_note` reports a bar read from `.zion/rules.json` while `finalize_clones` decides with the hardcoded `clones.py:36-37` constants, so setting `clones.share_ratio` changes the prose and nothing else: a repository that declares 0.9 is still told, correctly, that every 50% pair is a twin.
- **Acceptance criteria:** 1. `clones.finalize_clones` reads the configured `clones.min_run_lines` / `clones.share_ratio` (defaulting to the constants), so the note text and the detector decision come from one source. 2. A new `tests/test_trade_and_clones.py::CloneThresholdDrivenTests` builds a scratch repo with a duplicated run, asserts the twin pair appears at the default bar, and asserts it disappears when `.zion/rules.json` sets `clones.share_ratio` above that pair's ratio. 3. Every pair in `analysis.clones` satisfies `architecture.clone_twin(shared, smaller, limits)`, and `grep -n "clone_twin" analyzer/` shows exactly one implementation (either `architecture.clone_twin` imports the clones.py predicate or is deleted with its test). 4. `python3 zion.py build . -o .improve/artifacts/demo-city` reports the same clone count as before the change.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_trade_and_clones.py'` then `python3 zion.py build . -o .improve/artifacts/demo-city`
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 15
- **Notes:** Absorbed IMP-046; its four criteria are now 1-4 here. Corrected: `CLONE_MIN_RUN_LINES` and `CLONE_SHARE_RATIO` are at architecture.py:231-232, not :79-80 (those two lines are entries in an earlier defaults table).

### IMP-012 — Reject a `ZION_CACHE` value that is not an absolute directory

- Reject a `ZION_CACHE` value that is not an absolute directory

- **Status:** TODO
- **Category:** security    **Type:** bug-fix
- **Area / files:** zion.py:39-46 (`cache_dir_for`, `os.environ.get("ZION_CACHE") or …`), zion.py:277 (`out_dir = args.output or cache_dir_for(root)`), zion.py:46 (slug/digest derived from `abspath`)
- **Intent:** `ZION_CACHE` is used verbatim as a path, so a whitespace-only or relative value silently relocates every build's output and its baseline archive to a cwd-dependent location, and the relocation is invisible in the build output.
- **Acceptance criteria:** 1. `cache_dir_for` calls `os.path.abspath(os.path.expanduser(value))` and rejects a value that is empty-after-strip or not an absolute directory path, raising a usage error with exit 2 that names `ZION_CACHE`. 2. A new `tests/test_cli.py::ZionCacheValidationTests` asserts exit 2 for `ZION_CACHE=" "` and `ZION_CACHE="relative/dir"`, and exit 0 with output under the expanded absolute directory for an absolute value. 3. With `ZION_CACHE` unset, `cache_dir_for` still returns `~/.cache/zion/...` unchanged.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15

### IMP-013 — Create `ext.bin` and `strings.bin` with owner-only permissions

- Create `ext.bin` and `strings.bin` with owner-only permissions

- **Status:** TODO
- **Category:** security    **Type:** bug-fix
- **Area / files:** analyzer/emit.py:383-387 (`_write` uses `open(path, "wb")` under the default umask), analyzer/emit.py:2952 (`ext.bin`), analyzer/emit.py:2978-2979 (`strings.bin`), analyzer/crypto.py:72-81 (`frame`, the key material these protect)
- **Intent:** The string table and the extension table — and, when `--encrypt` is off, the key-adjacent payload — are created world-readable on a shared machine or a CI runner that caches the directory, because `open()` follows the umask.
- **Acceptance criteria:** 1. `_write` (or a dedicated writer for these two files) uses `os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)` and the file's `stat.S_IMODE` is `0o600` for `ext.bin` and `strings.bin` in a fresh build under the default umask. 2. Every other emitted file keeps its current mode, so `tests/test_emit.py` and the viewer-harness file list are unchanged. 3. A new `tests/test_emit.py::SecretArtifactModeTests` asserts the two modes on a scratch city and skips cleanly on Windows.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15

### IMP-014 — Warn that `ZION_PASSPHRASE` is visible in the process environment and protects nothing locally

- Warn that `ZION_PASSPHRASE` is visible in the process environment and protects nothing locally

- **Status:** TODO
- **Category:** security    **Type:** improvement
- **Area / files:** zion.py:251-253 (`passphrase = os.environ.get("ZION_PASSPHRASE")`), zion.py:279 (`getattr(args, "passphrase", None)`), analyzer/crypto.py:40-42 (`derive_key`), README.md (`--encrypt` section)
- **Intent:** `ZION_PASSPHRASE` is read silently from the environment — visible in `ps e`, `/proc/<pid>/environ` and any crash dump — and the derived key is stored in `ext.bin` beside the city, so on a local filesystem the passphrase protects nothing while implying that it does.
- **Acceptance criteria:** 1. `python3 zion.py build --encrypt` with `ZION_PASSPHRASE` set prints one stderr note naming the variable, `/proc/<pid>/environ`, `ps e`, and that the key file sits beside the city. 2. The same text appears once in README.md next to `--encrypt`. 3. `python3 zion.py build --encrypt` with no passphrase and no terminal still exits non-zero with the existing message, not a traceback.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15

### IMP-015 — Sort the disk-walk file list so district depth is machine-independent

- Sort the disk-walk file list so district depth is machine-independent

- **Status:** TODO
- **Category:** portability    **Type:** bug-fix
- **Area / files:** analyzer/walk.py:185-201 (`_disk_walk`, appends in raw `os.walk` order), analyzer/walk.py:174-182 (`_git_files`, the sorted git path), analyzer/walk.py:190 (`dirnames.sort()` exists but `found` is never sorted), analyzer/history.py:259 (baseline keyed on the resulting layout)
- **Intent:** `--include-noise` builds assign districts from unsorted filesystem order, so the same directory analyzed on two machines yields different district depths and different `summary.json` baselines.
- **Acceptance criteria:** 1. `_disk_walk` returns the same ordering rule the git path uses (reverse-part sort), so the returned list is identical for the same tree regardless of `os.walk` order. 2. A new `tests/test_walk.py::DiskWalkOrderTests` creates two scratch directories whose entries are created in opposite orders and asserts `_disk_walk` returns equal lists, while `build_manifest`'s district keys are equal. 3. `python3 zion.py build . -o .improve/artifacts/demo-city` still exits 0 with the same building count as before the change.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15

### IMP-016 — Replace the vacuous `LEGEND_SPEC_NO_LAYER` test with one that asserts something

- Replace the vacuous `LEGEND_SPEC_NO_LAYER` test with one that asserts something

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** tests/test_third_layer.py:337-348 (`test_no_layer_descriptions_still_complete_the_design_law` iterates an empty set), analyzer/emit.py:306 (`LEGEND_SPEC_NO_LAYER: frozenset[str] = frozenset()`), analyzer/emit.py:51-302 (`LEGEND_SPEC`, 53 rows), CLAUDE.md:330 (the "checked" claim)
- **Intent:** The test asserts nothing because `LEGEND_SPEC_NO_LAYER` is empty, so the design law it names — every legend row states a reason — has never been enforced over the 53 rows that do exist.
- **Acceptance criteria:** 1. `tests/test_third_layer.py` gains a test that iterates all 53 `LEGEND_SPEC` rows and asserts each description contains `" because "`, a non-empty `label` and `unit`, and a `group` from the same 7-name whitelist used at :348. 2. The new test fails when a row is added whose description states a fact rather than a reason (asserted over a one-row in-memory sample in the test). 3. `CLAUDE.md:330` no longer describes `MirrorTests` as a content check; it states what the two tests actually assert.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15

### IMP-018 — Add a test that fails if the walker's noise filters and the parser's extension tables drift apart

- Add a test that fails if the walker's noise filters and the parser's extension tables drift apart

- **Status:** TODO
- **Category:** portability    **Type:** test
- **Area / files:** analyzer/walk.py:44-60 (`NOISE_DIRS`), analyzer/walk.py:61-74 (`NOISE_FILES`, `NOISE_SUFFIXES` at :74), analyzer/parse/__init__.py:145-155 (`PYTHON_EXTS` :145, `NOTEBOOK_EXTS` :146, `MARKDOWN_EXTS` :147, `HTML_EXTS` :148, `BRACE_EXTS` :149-153, `DATA_EXTS` :154), analyzer/parse/__init__.py:330-349 (the dispatch), analyzer/walk.py:144-159 (`_classify` / `_ext_of`)
- **Intent:** The walker's drop-lists and the parser's extension tables are maintained separately, so an extension added to one and not the other silently gains or loses buildings with no test anywhere — `tests/` has no coverage of the pair.
- **Acceptance criteria:** 1. A new `tests/test_walk.py::ExtensionTableAgreementTests` asserts every extension in the parser's `*_EXTS` tables classifies as walkable: `_ext_of` returns it, `analyzer.parse.extensions()` maps it to a known language, and it is not matched by `NOISE_SUFFIXES` or `NOISE_FILES`. 2. The test asserts no `NOISE_SUFFIXES` entry ends with an extension the parser claims to understand, with an explicit named allow-list for deliberate exclusions (e.g. `.bak`). 3. The test fails when a language is added to the parser tables without a corresponding walk entry (asserted over an in-memory sample table inside the test).
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15
- **Notes:** Corrected: the original cited parse/__init__.py:60-80 as "the language/extension dispatch" - those lines are the `Floor` dataclass. The extension tables are at :145-155 and the dispatch body at :330-349.

### IMP-036 — Parse a `Dockerfile`/`Makefile`/`Procfile` as the list of steps it is

- Parse a `Dockerfile`/`Makefile`/`Procfile` as the list of steps it is

- **Status:** TODO
- **Category:** code-health    **Type:** new-feature
- **Area / files:** `analyzer/parse/__init__.py:162-166` (maps `dockerfile`/`make`/`procfile` to a language with no reader), `analyzer/parse/__init__.py:312-349` (dispatch → `generic_parse`), `analyzer/parse/__init__.py:209-234` (the fallback), `analyzer/parse/brace.py:29-31` (`_CLASS_KEYWORDS` already lists `package`/`struct`)
- **Intent:** Every Dockerfile and Makefile in a repository is currently one untyped slab with `confidence="low"`, so the one file that describes how the software is built and shipped has no structure in the city.
- **Acceptance criteria:** 1. A fixture `Dockerfile` with eight `RUN` instructions produces exactly eight `Floors` with `kind="step"` and `parse_confidence != "low"`; 2. `Makefile` targets and `Procfile` process lines produce one floor each; 3. no `CODE_LANGUAGES` entry for these three reaches `generic_parse`.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_parsers.py::test_a_dockerfile_is_a_list_of_instructions_not_one_slab`)
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-037 — Measure language-mix entropy per district

- Measure language-mix entropy per district

- **Status:** TODO
- **Category:** new-signal    **Type:** new-feature
- **Area / files:** `analyzer/layout.py:697-703` (`_primary_language`, takes the max and discards the rest), `analyzer/emit.py:737-866` (`_district_extras`), `analyzer/emit.py:51` (`LEGEND_KEYS` / `LEGEND_SPEC_NO_LAYER` contract), `docs/FEATURE_IMPROVEMENTS.md:382` (Z-036)
- **Intent:** A district that is 90 files of one language and one file of another is a different place from an even one, but the city currently records only the winner and throws the distribution away.
- **Acceptance criteria:** 1. `districts[].langEntropy` is emitted for every district with two or more languages and is absent for one-language districts; 2. a fixture of nine files in one language and one in another reports `langEntropy > 0.3`; 3. the new legend id has exactly one `LEGEND_KEYS` row, no new flag bit, and `python3 zion.py selftest --check` still passes.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_layout.py::test_a_district_that_is_ninety_percent_one_language_is_flagged`), then `python3 zion.py selftest --check`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-038 — Finish or remove `analyzer/parse/filenames.py`

- Finish or remove `analyzer/parse/filenames.py`

- **Status:** TODO
- **Category:** code-health    **Type:** improvement
- **Area / files:** `analyzer/parse/filenames.py:1-102`, `analyzer/metrics.py:34-40` (`TEST_FILE_PATTERNS`, 5 patterns), `analyzer/metrics.py:47-53` (`CONFIG_NAMES`, 14 names), `tests/test_parsers.py:18` (its only importer), `docs/FEATURE_IMPROVEMENTS.md:398` (Z-035)
- **Intent:** 102 lines of test-name and config-name knowledge (20 patterns, 45 names) are exercised by one test and never by a build, while the narrower copy the analyzer actually uses sits 600 lines away and has drifted.
- **Acceptance criteria:** 1. `metrics.TEST_FILE_PATTERNS is filenames.TEST_FILE_PATTERNS` and `metrics.CONFIG_NAMES is filenames.CONFIG_NAMES` (wire it in), with a fixture per pattern proving `.sol`/`.zig`/`.exs`/`.dart` files are recognised as tests; 2. the alternative — deleting the module and its test — also passes, but then the test is deleted in the same commit; 3. `is_test_name`/`is_config_name` have a production caller either way.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_parsers.py::test_the_test_file_patterns_come_from_one_module`), then `python3 zion.py build . -o .improve/artifacts/demo-city`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-039 — Resolve the six uncalled analyzer functions

- Resolve the six uncalled analyzer functions

- **Status:** TODO
- **Category:** code-health    **Type:** improvement
- **Area / files:** `analyzer/architecture.py:833-851` (`clone_twin`), `analyzer/parse/tabular.py:228-257` (`parse_data`), `analyzer/owners.py:175-193` (`folder_authors`), `analyzer/owners.py:196-229` (`folder_recent_authors`), `analyzer/owners.py:355-357` (`analysis.folder_ownership_gini` writer), `analyzer/metrics.py:874` (`CBD_DENSITY_MULTIPLE`, referenced by nothing)
- **Intent:** Six functions and one constant are shipped and unit-tested but no pipeline ever calls them, so `folder_authors` proves a `many_cooks` claim the analyzer cannot make and `CBD_DENSITY_MULTIPLE` describes a bar that is never applied.
- **Acceptance criteria:** 1. Each of the six is either called from `analyzer/` (with a test asserting the value reaches `manifest.json`) or deleted with its test; 2. after the change `grep -rn "CBD_DENSITY_MULTIPLE\|def folder_authors\|def folder_recent_authors\|def parse_data" analyzer/` returns nothing, or every hit has a production caller; 3. `metrics.district_ownership_gini:1069` stops recomputing what `owners.finalize_owners:355` already stored, or the duplication is stated in its docstring.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_deeper.py::DeadCodeTests::test_no_analyzer_function_is_only_called_by_tests`)
- **Effort:** S    **Risk:** med    **Depends on:** IMP-028 (absorbs merged IMP-046)
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-041 — Carry all twelve fields when an HTML page's inline script is lifted

- Carry all twelve fields when an HTML page's inline script is lifted

- **Status:** TODO
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** `analyzer/parse/markup.py:162-173` (the `Floor(...)` copying 6 of 12 fields), `analyzer/parse/markup.py:146-160` (the `parse_brace` call), `analyzer/parse/__init__.py:36-60` (`Floor` definition), `docs/FEATURE_IMPROVEMENTS.md` (Z-248)
- **Intent:** An inline `<script>` re-parsed as JavaScript loses `complexity`, `truncated` and `is_entrypoint`, so a page's real branchiness is invisible exactly where the file claims it was measured.
- **Acceptance criteria:** 1. A page containing `function f(){if(a){if(b){}}}` yields a lifted floor with `complexity >= 2`; 2. every field of the inner `Floor` is carried across, asserted field-by-field rather than by count; 3. the page's own `result.debt` and `result.fingerprints` are combined with the inner parser's, or the omission is stated in the docstring.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_parsers.py::test_an_inline_script_keeps_every_field`)
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-042 — Wire `district_test_coverage` into the manifest

- Wire `district_test_coverage` into the manifest

- **Status:** TODO
- **Category:** code-health    **Type:** improvement
- **Area / files:** `analyzer/testmap.py:353-413` (`district_test_coverage`), `analyzer/testmap.py:333-350` (`DistrictTests`), `analyzer/emit.py:737-866` (`_district_extras`), `analyzer/report.py:504-507` (district loop), `docs/FEATURES.md` (Z-235)
- **Intent:** Sixty lines compute "is this district tested at all" with a four-way verdict, but only a unit test reads them, so a district with one test file in three hundred still reports `tested: 1`.
- **Acceptance criteria:** 1. every `districts[]` entry carries a `testCoverage` object with `ratio` and `verdict`, and `verdict == "no-source"` districts carry `ratio == -1.0`; 2. the new column is an append to `INDEX_COLUMNS` only (no reused bit, bit 31 untouched); 3. `python3 zion.py build . -o .improve/artifacts/demo-city` succeeds and `manifest.json` shows the row.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_emit.py::test_a_district_with_no_source_is_not_reported_as_untested`), then `python3 zion.py build . -o .improve/artifacts/demo-city`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-043 — Say the truncation rule on `build` stdout

- Say the truncation rule on `build` stdout

- **Status:** TODO
- **Category:** code-health    **Type:** improvement
- **Area / files:** `zion.py:299-321` (the `build` print block), `analyzer/emit.py:2013-2024` (`meta.truncation{cap,kept,dropped,rule}`), `analyzer/walk.py:261-263`, `zion.py:299` (the stdout summary)
- **Intent:** `--max-buildings` silently produces a partial city; the manifest discloses it and the terminal the user is looking at does not.
- **Acceptance criteria:** 1. `python3 zion.py build . -o .improve/artifacts/demo-city --max-buildings 5` prints one line naming `truncation`, the cap, the kept count and the selection rule; 2. with no cap, the line is absent; 3. the printed numbers equal `meta.truncation` in the written manifest.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_cli.py::test_build_stdout_names_the_truncation_rule`)
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-044 — Correct the seven wrong `done` labels in `docs/FEATURES.md`

- Correct the seven wrong `done` labels in `docs/FEATURES.md`

- **Status:** TODO
- **Category:** documentation    **Type:** improvement
- **Area / files:** `docs/FEATURES.md:36` (the 40-item `done` list), `docs/FEATURES.md:306` (Z-204), `docs/FEATURES.md:326` (Z-206), `docs/FEATURES.md:414` (Z-215), `docs/FEATURES.md:449` (Z-218), `docs/FEATURES.md:509` (Z-224), `docs/FEATURES.md:589` (Z-232), `docs/FEATURES.md:994` (Z-271)
- **Intent:** Seven items are labelled `done` without the artefact their own `done` line names, so the roadmap overstates the tool's state and four of the seven are disclosed nowhere in the doc's caveats.
- **Acceptance criteria:** 1. Z-204, Z-206, Z-215, Z-218, Z-224, Z-232 and Z-271 each carry the status the tree supports, with the missing artefact named in one line each; 2. the count on `docs/FEATURES.md:36` equals the number of items left marked `done` after the edit; 3. no status is changed without a `file:line` citation of what is or is not in the tree.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_cli.py::DocsAccuracyTests::test_every_done_label_names_an_artefact_that_exists`)
- **Effort:** S    **Risk:** low    **Depends on:** IMP-031, IMP-032    **Depends on:** IMP-031, IMP-032
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-077 — Give switches, chips and lens bands a non-colour cue

- Give switches, chips and lens bands a non-colour cue

- **Status:** TODO
- **Category:** accessibility    **Type:** improvement
- **Area / files:** `viewer/css/hud.css:290-313`, `viewer/css/hud.css:540-546`, `viewer/js/main.js:435`
- **Intent:** Make "this row is off" and "these two lenses are the same blue" legible without relying on fill colour, for colour-blind and for monochrome-display readers.
- **Acceptance criteria:** 1. `.g-switch[aria-checked="false"]` draws a visible horizontal bar via a `::before`, and `.g-switch` grows to at least a 20px-tall, 34px-wide target with a 14px knob. 2. `.chip` accepts a `data-pattern` attribute and the stylesheet defines at least three distinct pattern selectors (dot, bar, cross) that `main.js:435` sets from the lens band index.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts `viewer/css/hud.css` contains `.g-switch[aria-checked="false"]::before`, that the `.g-switch` block contains `height: 20px`, that the sheet contains `.chip[data-pattern` and at least three pattern selectors, and that `viewer/js/main.js` writes a `data-pattern` value.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-078 — Close the inspector when a filter matches nothing

- Close the inspector when a filter matches nothing

- **Status:** TODO
- **Category:** ux    **Type:** bug-fix
- **Area / files:** `viewer/js/main.js:2935-2990`, `viewer/js/main.js:2660-2680`, `viewer/css/hud.css:1415`
- **Intent:** Stop a stale selection from sitting beside a city that now shows nothing (`28-filter-zero-matches.png`), so a zero-result state is honest about what is selected.
- **Acceptance criteria:** 1. When the active filter or folder focus yields zero matches and a building/district is selected, `inspector.hide()` is called and `#filter-summary` names that the previous selection is no longer in the result set. 2. The non-empty path is unchanged: a selection inside the result set keeps its inspector, focus restore and `#hud-live` announcement.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/main.js` and asserts the `applyActiveFilter` body calls `inspector.hide()` on the empty branch, and that the same function's non-empty branch still calls `showBuilding`/`showDistrict`.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-102 — Correct the stale self-descriptive README claims

- Correct the stale self-descriptive README claims

- **Status:** TODO
- **Category:** documentation    **Type:** bug-fix
- **Area / files:** `README.md:31-32` (`<slug>-<sha10>`, which `zion.py:40-47` computes as `sha256(os.path.abspath(root))[:10]`, not a commit); `README.md:1429-1433` ("Six self-test checks" then eight names, and `panels-sized-by-layout` vs `panel**s**`); `README.md:1110-1126` ("nothing else in the address bar is interpreted" while `?hold=` is read at `viewer/js/main.js:7897`); `README.md:643-664` (key table omits `R`, `K`, `Shift`/`Alt`, and gives `E` two meanings at `:646` and `:653`) against `viewer/index.html:262-277`
- **Intent:** four claims a reader uses to predict the tool's behaviour are wrong: the cache directory looks commit-keyed but is path-keyed, a checklist of six contains eight items, the URL table omits a live parameter, and the key reference contradicts itself.
- **Acceptance criteria:** 1. `README.md:31-32` says the digest is a hash of the absolute path and that two clones at different paths get different cache directories. 2. `README.md:1429` says eight and lists eight. 3. `?hold=<check-name>` appears as a row in the URL-parameter table with `viewer/js/main.js:7897` cited, and the "nothing else is interpreted" sentence is narrowed. 4. The key table matches the keys `viewer/index.html:262-277` renders, and `E` has one row.
- **Verification method:** new `tests/test_docs.py::StaleClaimTests` asserts the count word matches the number of backticked names in `README.md:1429-1433`, that `?hold=` occurs inside the URL-parameter table region (`README.md:1110-1126`), and that every `<kbd>`-bearing key in `viewer/index.html:262-277` appears in `README.md:643-664`; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-103 — Reconcile the two backlogs' status labels and stale counts

- Reconcile the two backlogs' status labels and stale counts

- **Status:** TODO
- **Category:** documentation    **Type:** docs
- **Area / files:** `docs/FEATURE_IMPROVEMENTS.md:3` (152-test baseline), `:69`/`:1722`/`:1944` (`LEGEND_SPEC` 49 vs 52 vs the real 53), `:84` (139 `check()` sites vs 200 call sites / 157 distinct), `:86` (README 957 lines vs 1538), `:184`/`:280`/`:1408` (Z-012/Z-024/Z-159 `todo` though shipped); `docs/FEATURES.md:1630` (80 draw calls) against `bench/results.md:71` (60) and `viewer/js/main.js:7883` (90 enforced); `docs/FEATURE_IMPROVEMENTS.md:1448`/`:1464` (Z-164, Z-166 marked `done (wave 5)` but partial); `docs/VISUALIZATION_ROADMAP.md:179` (J2 minimap marked open; `viewer/js/minimap.js` is 758 lines)
- **Intent:** three live backlogs disagree with each other and with the tree on both authority and status, which is why 16 of 24 spot-checked doc claims are stale and a future agent cannot tell what is already shipped.
- **Acceptance criteria:** 1. One file is declared authoritative and the other two carry a pointer. 2. Z-012/Z-024/Z-159 read `done (superseded by Z-325/Z-324/Z-326)`; Z-164 and Z-166 read `partial` with the missing piece named; J2 reads `Shipped` citing `viewer/js/minimap.js`. 3. Every `LEGEND_SPEC` row count, `INDEX_COLUMNS` length and self-test call-site count quoted in the backlogs equals the value derived from the tree.
- **Verification method:** new `tests/test_docs.py::BacklogTests` derives `len(analyzer.emit.LEGEND_SPEC)` and `len(analyzer.emit.INDEX_COLUMNS)` in-process and asserts each number quoted next to those two names in `docs/FEATURE_IMPROVEMENTS.md` and `docs/FEATURES.md` matches; viewer self-test totals are checked with `python3 zion.py selftest --check`, never hardcoded.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-104 — Delete the dead `getattr(args, "passphrase")` lookup

- Delete the dead `getattr(args, "passphrase")` lookup

- **Status:** TODO
- **Category:** cli-ergonomics    **Type:** bug-fix
- **Area / files:** `zion.py:279` (`passphrase = getattr(args, "passphrase", None)`) and its only reader at `zion.py:280`; the field is set solely by the synthetic `Namespace` at `zion.py:394-405`
- **Intent:** the code reads an attribute that is never a CLI argument, so the `if args.encrypt and not passphrase:` guard is dead on the real build path and the passphrase is resolved twice for `serve --encrypt`.
- **Acceptance criteria:** 1. `grep -c 'getattr(args, "passphrase"' zion.py` returns 0. 2. `cmd_build` takes the passphrase as an explicit parameter (defaulting to `None`), and `cmd_serve` passes the one it already resolved at `zion.py:389`. 3. `python3 zion.py serve . -o .improve/artifacts/demo-city --encrypt --no-rebuild` behaviour is unchanged and `python3 -m unittest discover -s tests -p 'test_crypto.py'` is green.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_crypto.py'` and `python3 -m unittest discover -s tests -p 'test_cli.py'`
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 15  (3 × 5 ÷ 1)

### IMP-127 — Give the README legend table the 53rd row `LEGEND_SPEC` declares

- Give the README legend table the 53rd row `LEGEND_SPEC` declares

- **Status:** TODO
- **Category:** documentation    **Type:** bug-fix
- **Area / files:** README.md:52-103 (52 table rows under `## The legend`), analyzer/emit.py:51-302 (`LEGEND_SPEC`, 53 rows measured in-process)
- **Intent:** The README publishes the legend as a table a reader can check against the tool, and it is one row short: `len(emit.LEGEND_SPEC)` is 53, the table has 52 rows, and no test compares them. `docs/FEATURE_IMPROVEMENTS.md` quotes the same number three different ways (49, 52, 53), so the drift is already documented and unenforced.
- **Acceptance criteria:** 1. `README.md:52-103` has exactly `len(analyzer.emit.LEGEND_SPEC)` data rows (53 today), and the row that was missing names the same signal, form and reason as its `LEGEND_SPEC` entry. 2. A new `tests/test_docs.py::LegendTableMatchesSpec` counts the table's data rows in `README.md` and asserts the count equals `len(emit.LEGEND_SPEC)`, derived in-process and never hardcoded. 3. No other README line is changed in the same commit.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** S    **Risk:** low    **Depends on:** IMP-091
- **Priority score:** 15  (3 × 5 ÷ 1)
- **Notes:** Depends on IMP-091: until the unclosed fence at README.md:40 is closed, every row in this table renders as code and the check cannot be judged by eye.

### IMP-019 — Key the history baseline on repository identity, not on the path

- Key the history baseline on repository identity, not on the path

- **Status:** TODO
- **Category:** data-integrity    **Type:** bug-fix
- **Area / files:** analyzer/history.py:259 (`"root": sha256(abspath)[:16]`), zion.py:43-46 (`cache_dir_for` slug/digest from `abspath`), analyzer/history.py:290-293 (`previous_baseline` accepts the match), analyzer/history.py:275-281 (`write_summaries`)
- **Intent:** Both identities are a pure function of the absolute path, so replacing one repository with an unrelated one at the same path makes the new build inherit the old one as its baseline — reproduced: a full repo swap reported `added: [0]` and `removedCount: 1, removed: [[63, 2]]`, a fabricated diff against an unrelated project.
- **Acceptance criteria:** 1. `summarize`'s `root` includes `git.head` (or a cheap content digest) alongside the path digest, and `cache_dir_for` derives its slug from the same value, so two repositories at one path never share a cache directory or a baseline. 2. A new `tests/test_history.py::BaselineIdentityTests` builds repo A, then replaces the directory contents with repo B, and asserts B's build reports `removed: []` and `added` covering all of B's files rather than a delta against A. 3. Building the same repository twice in a row still reports an empty delta.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 12.5

### IMP-020 — Pin the Python↔JS PBKDF2 + AES-GCM contract with a shared test vector

- Pin the Python↔JS PBKDF2 + AES-GCM contract with a shared test vector

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** analyzer/crypto.py:40-42 (`derive_key`, PBKDF2-HMAC-SHA256), analyzer/crypto.py:72-81 (`frame`: magic | iv(12) | ciphertext | tag(16), record id as AAD), analyzer/crypto.py:30-38 (`ITERATIONS`, `KEY_BYTES`, `IV_BYTES`, `FRAME_MAGIC`), viewer/js/vault.js:249-266 (`deriveKey` with the same PBKDF2 parameters), viewer/js/main.js:5459-5466 (`?rawkey=` path), tests/test_crypto.py (Python side only, against vendor/aes_gcm.py)
- **Intent:** Two independent PBKDF2/AES-GCM implementations — `analyzer/crypto.py` and `viewer/js/vault.js` — share no test vector, and a mismatch silently produces a city the viewer cannot decrypt; this is the highest-risk unverified contract in the repo and CI never runs the JS half.
- **Acceptance criteria:** 1. A committed vector file (`tests/fixtures/crypto_interop.json`) holds a passphrase, salt, iteration count, the expected key hex, one sealed frame hex and the expected plaintext; `tests/test_crypto_interop.py` asserts the Python `derive_key` and `frame`/decrypt reproduce every field. 2. A new check under `node tools/verify_city.mjs --city .improve/artifacts/demo-city --out .improve/artifacts/shots` asserts the JS `deriveKey` output equals the vector's key hex and that the sealed frame decrypts to the expected plaintext. 3. The two halves run under Python 3.9 and 3.12 (CI adds no dependency) and the vector's iteration count matches `analyzer.crypto.ITERATIONS`.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 12.5

### IMP-106 — Validate `--district-depth`, create `report -o` parents, and preflight `git`

- Validate `--district-depth`, create `report -o` parents, and preflight `git`

- **Status:** TODO
- **Category:** cli-ergonomics    **Type:** bug-fix
- **Area / files:** zion.py:675-676 (`--district-depth` accepts 0 and negatives), zion.py:359-361 (`report -o` never creates parent dirs), zion.py:49-52 (`prepare_analysis`; no `git` preflight exists anywhere in `zion.py`)
- **Intent:** The two remaining usage mistakes produce a traceback or a `FileNotFoundError`: a negative district depth silently means something the reader did not ask for, `report . -o out/sub/report.md` fails because `out/sub` does not exist, and a directory with no `git` on `PATH` fails deep inside `analyzer/gitmeta.py` instead of at the front door.
- **Acceptance criteria:** 1. `--district-depth 0` and `--district-depth -1` exit 2 with `error: --district-depth must be >= 1` on stderr and no `Traceback`. 2. `python3 zion.py report . -o <tmp>/out/sub/report.md` creates `out/sub` first and exits 0. 3. With `PATH` stripped of `git`, `python3 zion.py stats .` prints `error: git is required` and exits 2; with `git` present and a non-repository target it prints `error: not a git repository: <path>` and exits 2. 4. A new table-driven `tests/test_cli.py::BadInputTests` asserts exit 2, `error:` present and `Traceback` absent for each case above. 5. The bad-path half of this finding is IMP-026 and the truncation half is IMP-043; neither is re-implemented here.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_cli.py'`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 12.5  (5 × 5 ÷ 2)
- **Notes:** Narrowed. The original bundled four changes, two of which (the bad-path exit and the truncation announcement) already have their own items and would have duplicated IMP-026 and IMP-043. Its criterion 4 was also a disjunction ("continues or exits 2"), which is not checkable.

### IMP-107 — Add a `test` job to pages-vllm.yml

- Add a `test` job to pages-vllm.yml

- **Status:** TODO
- **Category:** ci    **Type:** new-feature
- **Area / files:** `.github/workflows/pages-vllm.yml:19-42` (a single `build` job that only runs `python3 zion.py build vllm -o _site`); `pages-vllm.yml:3-8` (no `pull_request` trigger); `pages-vllm.yml:24,27,33,40,52` (all five actions tag-pinned)
- **Intent:** not one of the 461 tests, and no lint and no `selftest --check`, ever runs in CI, so a red suite cannot block the deploy.
- **Acceptance criteria:** 1. A `test` job runs `python3 -m unittest discover -s tests -p 'test_*.py'` and `python3 zion.py selftest --check` on the runner's preinstalled `python3` - it must **not** check out vLLM, must not run `zion.py build vllm`, and must not install any package. 2. `deploy` gains `needs:` covering `test` and `lint` (IMP-114) so a red test skips the deploy. 3. `on:` gains `pull_request`. 4. No `uses:` in any workflow file matches `@v[0-9]+$` - every action is pinned to a full commit SHA. 5. A new `tests/test_workflow.py` parses every file in `.github/workflows/` and asserts a `test` job exists, that the `test` job's steps contain neither `vllm` nor `pip install`, and that no `uses:` is an unpinned major tag.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_workflow.py -q`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** IMP-114
- **Priority score:** 12.5  (5 × 5 ÷ 2)
- **Notes:** Sharpened. The original criterion 4 ("every `uses:` is pinned to a full commit SHA") cannot be checked without the network; the testable form is "no unpinned `@vN` tag". Its `deploy.needs` also named `lint`, which does not exist until IMP-114 - that dependency is now explicit.

### IMP-108 — Add tests/test_docs.py deriving every documented count from the tree

- Add tests/test_docs.py deriving every documented count from the tree

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** new `tests/test_docs.py`; the claims it must cover are at `README.md:1182`, `:1225`, `:1245`, `CLAUDE.md:37`, `:63`, `:73-78`, `docs/FEATURE_IMPROVEMENTS.md:69`, `:1722`, `:1757`; anchors live in `zion.py:469-474` (`DOC_CLAIMS`)
- **Intent:** `selftest --check` guards only 4 anchored numbers across 2 files, so the rest of the document's numeric spine — test count, module count, `LEGEND_SPEC` rows, `INDEX_COLUMNS` length, flag-bit count — rots silently.
- **Acceptance criteria:** 1. `tests/test_docs.py` derives the test count and module count from `tests/` on disk, `len(analyzer.emit.LEGEND_SPEC)`, `len(analyzer.emit.INDEX_COLUMNS)` and the flag-bit total from `analyzer/metrics.RepoFlags`, and asserts each equals the number quoted beside it in `README.md` and `CLAUDE.md`. 2. Viewer self-test totals are delegated to `python3 zion.py selftest --check`, never re-derived or hardcoded here. 3. Editing a documented count fails the suite.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q` and `python3 -m unittest discover -s tests -p 'test_docs.py'`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 12.5  (5 × 5 ÷ 2)

### IMP-021 — Bound the nested unbounded quantifier in `_RE_ABSTRACT_DECL`

- Bound the nested unbounded quantifier in `_RE_ABSTRACT_DECL`

- **Status:** TODO
- **Category:** security    **Type:** bug-fix
- **Area / files:** analyzer/parse/brace.py:481-483 (`_RE_ABSTRACT_DECL`, `\babstract\s+(?:\w+\s+)*class\b`), analyzer/parse/brace.py:486-494 (`_abstractness`, calls `findall` over the whole masked file)
- **Intent:** `(?:…)*` over `\w+\s+` followed by a literal is O(n²) per line on a long identifier run with no `class` keyword, and minified JS/TS text reaches `parse_brace`, so a one-line generated file can stall a build.
- **Acceptance criteria:** 1. `_RE_ABSTRACT_DECL` bounds the run (`(?:\w+\s+){0,8}`) or requires a line boundary, so it has no nested unbounded quantifier. 2. A new `tests/test_parsers.py::AbstractDeclTimingTests` runs `_abstractness` over a fixture of 200 lines × 4,000 identifier characters and completes in under 2 seconds, and the run count is asserted via `re.findall` on a one-line sample pinned in the test. 3. Class/interface counts for a normal Java and C++ fixture are unchanged.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 12
- **Extended while verifying IMP-002:** the surviving quadratic in this parser is the **modifier chain**, not whitespace — measured at 4.0x per doubling and 0.33 s on an 8,000-character input, and still present after IMP-002's whitespace fix. This item must cover both shapes. Atomic groups and possessive quantifiers are unavailable before Python 3.11, so the fix must be structural.
### IMP-022 — Keep absolute paths out of `parse_error` in the published manifest

- Keep absolute paths out of `parse_error` in the published manifest

- **Status:** TODO
- **Category:** security    **Type:** bug-fix
- **Area / files:** analyzer/parse/__init__.py:396-401 (`res.parse_error = f"OSError: {exc}"`), analyzer/parse/__init__.py:283-285, analyzer/metrics.py:697 (`parse_error=result.parse_error`), analyzer/emit.py (the manifest writer), .github/workflows/pages-vllm.yml:36-42 (publishes the manifest)
- **Intent:** `str(OSError)` embeds the absolute path of the analyzed machine, which is copied into `city.json` and published to GitHub Pages — reproduced by analyzing a repo containing an unreadable file and finding `/Users/<name>/…` in the manifest's `parse_error`.
- **Acceptance criteria:** 1. `parse_error` stores the exception class name plus a message with the root prefix stripped, so no absolute path from the analyzed machine appears in any emitted field. 2. A new `tests/test_parsers.py::ParseErrorSanitisedTests` asserts a fixture whose read raises `OSError` yields a `parse_error` containing the class name and no occurrence of the scratch directory's absolute path. 3. `tests/test_parsers.py` and `tests/test_emit.py` still pass with the shortened message.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 12

### IMP-023 — Add a test that fails if a `LEGEND_KEYS[].target` stops existing in the viewer

- Add a test that fails if a `LEGEND_KEYS[].target` stops existing in the viewer

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** viewer/js/main.js:187-239 (`const LEGEND_KEYS = {`, 53 entries), analyzer/emit.py:51-302 (`LEGEND_SPEC`, 53 rows), viewer/js/city.js, viewer/js/parts/*.js, viewer/js/selection.js (where the 34 distinct `target` names live)
- **Intent:** A legend entry names a mesh or layer by string; nothing checks the name still exists, so a rename in the renderer leaves a legend row whose switch silently does nothing while the text still promises a visual encoding.
- **Acceptance criteria:** 1. A new `tests/test_third_layer.py::LegendTargetExistsTests` collects every `target` string from `viewer/js/main.js`'s `LEGEND_KEYS` and asserts each appears verbatim in the concatenated source of `viewer/js/city.js`, `viewer/js/parts/*.js` and `viewer/js/selection.js`. 2. The test asserts the count of distinct targets is pinned (currently 34) and fails with a message naming the missing target. 3. The test fails when a target is renamed (asserted over a sample pair inside the test), and `tools/verify_city.mjs --city .improve/artifacts/demo-city` still reports 15 states and 153/153 self-test checks.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 12
- **Notes:** Corrected: `LEGEND_KEYS` is declared at main.js:187, not :20-57 - lines 18-53 are the `city.js` import list and 54-57 are DOM lookups. Measured today: 53 entries, 34 distinct targets, matching `len(emit.LEGEND_SPEC)`.

### IMP-079 — Render an explicit empty-city state instead of bare ground

- Render an explicit empty-city state instead of bare ground

- **Status:** TODO
- **Category:** ux    **Type:** improvement
- **Area / files:** `viewer/js/main.js:8012-8020`, `viewer/index.html:36`, `analyzer/emit.py:2028`
- **Intent:** Stop a repository with nothing to build — or a `?max=0` capture — from rendering a normal-looking empty city that reads as "the app is broken".
- **Acceptance criteria:** 1. When `manifest.meta.buildingCount === 0` the first rebuild is skipped and a card with `id="empty-city"` is rendered in place of the canvas, naming the repository and why there is nothing to draw. 2. Building a temporary git repository with zero tracked files emits a manifest whose `meta.buildingCount` is `0` (not absent, not `None`), so the branch is reachable rather than theoretical.
- **Verification method:** Python test only — a new test in `tests/test_emit.py` builds a zero-file `TempRepoCase` and asserts `load_manifest(...)["meta"]["buildingCount"] == 0`, and a new test in `tests/test_architecture.py` asserts the `boot()` body contains a `buildingCount === 0` branch with `id="empty-city"`.
- **Effort:** S    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 12  (3 × 4 ÷ 1)

### IMP-080 — Decide what `detail.html?d=` accepts

- Decide what `detail.html?d=` accepts

- **Status:** NEEDS-HUMAN
- **Category:** ux    **Type:** new-feature
- **Area / files:** `viewer/js/detail.js:537`, `viewer/js/detail.js:341-345`, `viewer/js/inspector.js:720-728`, `viewer/js/main.js:3229`
- **Intent:** Decide the public contract for the standalone detail page's district selector, so a shared folder link can either work or be explicitly refused.
- **Acceptance criteria:** 1. A written decision: `?d=` takes a district *id* (and a non-integer is refused with the IMP-068 message) or it takes a *path* (and a `path -> district` resolver is added to `detail.js`). 2. Whichever is chosen, the emitted manifest and `viewer/js/views.js`'s `?s=d<id>` share one convention and the mismatch is impossible to construct.
- **Verification method:** Human decision first; once decided, the IMP-068 test in `tests/test_architecture.py` is extended to pin whichever contract is chosen, and Playwright step `37-detail-page-folder` at 1280x900 re-captured.
- **Effort:** S    **Risk:** med    **Depends on:** IMP-068    **Depends on:** IMP-068
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** NEEDS-HUMAN: this is a URL contract, not a bug fix. `?b=` and `?d=` are the only written-down parameter pair in the tree and `inspector.js:720-728` is the only producer of it, but that producer is unreachable (`main.js:3229` always short-circuits to the in-page overlay), so picking "id" silently preserves a link nobody can generate and picking "path" adds a resolver to a page no shipped path reaches. The choice also decides whether `detail.html` earns its keep at all — see IMP-081.

### IMP-126 — Add a README architecture-overview section

- Add a README architecture-overview section

- **Status:** TODO
- **Category:** documentation    **Type:** docs
- **Area / files:** new `## How zion works` section, placed after the quickstart block at README.md:20-39 and before README.md:641; the pipeline it must name is documented agent-side at CLAUDE.md:99-104
- **Intent:** The README explains what the tool produces and never how it gets there. `CLAUDE.md:99` holds the one-line pipeline (`walk.py` -> `gitmeta.py` -> `metrics.py` (-> health, owners, testmap, deps, clones) -> `layout.py` (-> architecture) -> history/crypto -> `emit`), and it is addressed to an agent, so a reader deciding whether to trust the output has no map of the stages that produce it. One architect folded this into an exit-code/troubleshooting item, where it was neither read nor kept.
- **Acceptance criteria:** 1. A `## How zion works` section states the pipeline verbatim as `walk -> gitmeta -> metrics(-> health, owners, testmap, deps, clones) -> layout(-> architecture) -> history/crypto -> emit`, with `report` named as `emit`'s text twin. 2. It names what each stage adds that the previous one did not, in one line each (git facts, per-file metrics, repo gates, city geometry, ownership, history, bytes on disk). 3. It names the two files that define the public contract - `analyzer/emit.py:51` (`LEGEND_SPEC`) and `analyzer/emit.py:2243` (`INDEX_COLUMNS`) - and says both are append-only. 4. A new `tests/test_docs.py::ArchitectureOverviewTests` asserts the heading exists, that the pipeline arrow chain appears verbatim and in that order, and that every `->` stage name in it is a real module under `analyzer/`.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** S    **Risk:** low    **Depends on:** none
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** Index row 2243 verified: `INDEX_COLUMNS = [` is at analyzer/emit.py:2243.

### IMP-128 — Guard the author rows `fillAuthorSelect` renders without a check

- Guard the author rows `fillAuthorSelect` renders without a check

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** viewer/js/main.js:3412-3418 (`fillAuthorSelect`), where :3417 reads `row.lines.toLocaleString()` with no guard; `viewer/js/main.js:3413` already guards `manifest.stats.authors` itself
- **Intent:** One author row without a `lines` number throws `TypeError` inside `boot()`'s tail, and the page is left with no minimap, no palette and no lens - a single malformed manifest row disables the whole HUD.
- **Acceptance criteria:** 1. The label is built from `Number(row.lines) || 0` (or the row is skipped), so a row with no `lines` key cannot throw. 2. A new `?selftest=1` check `author-rows-never-throw` builds a manifest with one author row carrying no `lines`, runs the fill path, and asserts it completes with zero console errors. 3. `python3 zion.py selftest --check` still derives the total, and Playwright step `01-default-desktop` at 1280x900 shows the same author pills as the baseline.
- **Verification method:** Python test only - a new test in `tests/test_architecture.py` reads `viewer/js/main.js`, extracts the `fillAuthorSelect` body and asserts `row.lines` is read through a `Number(...)` or inside a guard; then `python3 zion.py selftest --check && python3 -m unittest discover -s tests -p 'test_*.py'`
- **Effort:** S    **Risk:** low    **Depends on:** none
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C2.3. Verified: main.js:3417 is `options.push({ value: name, label: `${name} (${row.lines.toLocaleString()} lines)` });`.

### IMP-129 — Guard the district ids City Hall indexes out of the manifest

- Guard the district ids City Hall indexes out of the manifest

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** viewer/js/main.js:1587 (`districtItem`: `const d = manifest.districts[id];`, then `.buildings` and `.ca` are read), viewer/js/main.js:1698-1706 (`mainSequencePlot`: `const d = manifest.districts[id];` at :1699, then `a.toFixed(2)` / `px(i)` at :1703-1704), viewer/js/main.js:4091 (`raycastDistricts`), viewer/js/main.js:2380 (`miniMapNavigate`), viewer/js/main.js:4788 (`teleportTo`)
- **Intent:** Four call sites index `manifest.districts[id]` with an id that came out of `deps.matrix`, `deps.coupling` or a `mainSequence` row. An id with no matching district reads `undefined`, and the read that follows it throws inside `boot()`'s tail - the same total-HUD failure as IMP-128, from a different field.
- **Acceptance criteria:** 1. `districtItem`, `mainSequencePlot`, `raycastDistricts`, `miniMapNavigate` and `teleportTo` each read the district through one shared guarded accessor, and a missing district returns the shared "unknown district" label rather than `undefined`. 2. A new `?selftest=1` check `unknown-district-id-is-survivable` passes an out-of-range id to each of the five and asserts zero console errors and zero page errors. 3. A short `mainSequence` row (fewer than five fields) paints at its own coordinates rather than at `NaN`, asserted by the same check.
- **Verification method:** Python test only - a new test in `tests/test_architecture.py` reads `viewer/js/main.js` and asserts none of the five sites contains a bare `manifest.districts[id]` dereference and that the guarded accessor name occurs in all five; then `python3 zion.py selftest --check`
- **Effort:** S    **Risk:** med    **Depends on:** IMP-066
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, findings C2.4 and C2.5. Depends on IMP-066, which guards the camera and `maxHeightOf` on the same boot path; do the two together or IMP-066 first.

### IMP-130 — Stop `detail.js` rendering a wall of `undefined` for a building with no chunk

- Stop `detail.js` rendering a wall of `undefined` for a building with no chunk

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** viewer/js/detail.js:150 (`const building = buildings.find((b) => b.id === id) || {};`, then `building.floors`, `building.loc` and friends are read as if the record existed), viewer/js/detail.js:143-147 (the index lookup that produced `id`)
- **Intent:** An id present in `index.json` with no matching chunk record renders every field of the detail page as `undefined` instead of saying the building is not in this city - the same class of silent failure as IMP-068, on the other half of the same function.
- **Acceptance criteria:** 1. `renderBuilding` branches on a missing record before reading any field of it, and renders the same "That link does not name a building in this city" sentence IMP-068 introduces, with its back link. 2. A new `tests/test_architecture.py` case asserts `detail.js`'s `renderBuilding` contains no `|| {}` fallback followed by an unguarded read, and asserts the not-found branch assigns `title.textContent` before its `return` (the second half is IMP-068's, asserted here so the two cannot drift). 3. Playwright step `38-detail-page-bogus-id` at 1280x900 shows the sentence, not a wall of `undefined`.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_architecture.py'`
- **Effort:** S    **Risk:** low    **Depends on:** IMP-068
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C2.6. Verified: detail.js:150 is exactly the `|| {}` fallback. Depends on IMP-068 so both not-found branches read the same way.

### IMP-134 — Stop walk mode treating a building's roof as standable ground

- Stop walk mode treating a building's roof as standable ground

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** viewer/js/collision.js:117 (`if (feetY >= box.height - 0.05) continue;`, the "standing on the roof is not a collision with the walls" rule), viewer/js/collision.js:118-124 (the resolve that follows)
- **Intent:** A player whose feet are at the exact roof height of a 200 m tower is inside every box below it, so the shallowest-axis resolve pushes them out of the tower's own footprint - standing on a roof ejects you sideways off it.
- **Acceptance criteria:** 1. The roof case skips only the box the player is standing on top of: the test is `feetY >= box.height` **and** the player's `(x, z)` lies within that box's own `[x0, x1] x [z0, z1]`; a box the player is merely beside is still resolved against. 2. A new `tests/test_walk.py::RooftopCollisionTests` builds a `CollisionGrid` over a synthetic placed list, resolves a position at the roof height of the only box, and asserts the resolved position is unchanged; a position beside the box at the same height is still pushed out. 3. Ground-level walk behaviour is unchanged: every existing walk self-test keeps its result.
- **Verification method:** Python test only - a new test in `tests/test_walk.py` reads `viewer/js/collision.js`, asserts the roof guard tests the player's own box bounds and not height alone, and asserts the grid's resolve for the two synthetic positions; then `python3 -m unittest discover -s tests -p 'test_*.py'`
- **Effort:** S    **Risk:** low    **Depends on:** IMP-065
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C10.2. Verified: collision.js:117 is exactly `if (feetY >= box.height - 0.05) continue;` under the comment on :116. Depends on IMP-065 for the same non-finite-position reason as IMP-133.

### IMP-135 — Frame a building when it is clicked from fly mode

- Frame a building when it is clicked from fly mode

- **Status:** TODO
- **Category:** interaction    **Type:** bug-fix
- **Area / files:** viewer/js/main.js:4479-4480 (`function orbitAround(target) { if (state.mode !== 'orbit') return; }`), viewer/js/main.js:4481-4487 (the orbit path it guards), viewer/js/main.js:2640 (`context.grid`), viewer/js/cameras.js:276-284 (`frame(bounds)`, the framing helper that already exists)
- **Intent:** Clicking a building in fly mode inspects it without moving the camera, so the inspector fills with facts about a tower the reader cannot see. The same click in orbit mode frames the building - the difference reads as "the click did nothing".
- **Acceptance criteria:** 1. A click on a building from fly mode runs the same `frame(bounds)` call orbit mode runs; `orbitAround` either serves both modes or is split so each mode gets the behaviour it should have. 2. A new `?selftest=1` check `click-frames-from-fly` clicks a building with `state.mode = 'fly'` and asserts the camera target moved and the building's bounds are inside the frustum. 3. The orbit-mode click path and the interior self-test step are unchanged.
- **Verification method:** Python test only - a new test in `tests/test_architecture.py` asserts the `state.mode !== 'orbit'` guard at main.js:4479-4480 is gone or no longer the only entry point, and asserts the string `click-frames-from-fly` appears in `runSelfTest`; then `python3 zion.py selftest --check`
- **Effort:** S    **Risk:** low    **Depends on:** IMP-075
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C10.3. Verified: main.js:4479 is `function orbitAround(target) {` and :4480 is the mode guard. Depends on IMP-075, which makes the default framing something a click can reuse.

### IMP-136 — Guard the districts stream against a missing `rect` and a missing `bounds`

- Guard the districts stream against a missing `rect` and a missing `bounds`

- **Status:** TODO
- **Category:** robustness    **Type:** bug-fix
- **Area / files:** viewer/js/stream.js:26-28 (`district.rect` read per district with no default), viewer/js/main.js:8036 (`manifest.bounds` destructured in `boot()` before any validation), viewer/js/main.js:8172-8177 (the camera setup that consumes it)
- **Intent:** Both reads happen on the boot path before anything has been validated, so a manifest missing `bounds` or a district missing `rect` produces `undefined` coordinates for every label, district marker and camera frame rather than one named error.
- **Acceptance criteria:** 1. `stream.js` reads `district.rect` through a default of `[0, 0, 0, 0]` (or skips the district and counts it), and the count is exposed on the streamer. 2. `boot()` reads `manifest.bounds` through a guard and falls back to a bounding box derived from `manifest.districts[]`, so a city with no `bounds` still frames. 3. A new `?selftest=1` check `boot-survives-a-manifest-without-bounds` deletes `bounds` and one district's `rect` from a copy of the demo manifest, reloads, and asserts zero console errors and zero page errors.
- **Verification method:** Python test only - a new test in `tests/test_architecture.py` reads `viewer/js/stream.js` and asserts `district.rect` is read with a default, reads `viewer/js/main.js` and asserts `manifest.bounds` is not destructured bare, and asserts the string `boot-survives-a-manifest-without-bounds` appears in `runSelfTest`; then `python3 zion.py selftest --check`
- **Effort:** S    **Risk:** low    **Depends on:** none
- **Priority score:** 12  (3 × 4 ÷ 1)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C2.7. Distinct from IMP-066, which guards `camera.far`/`fov` and `maxHeightOf` in the same function: this item is the two reads that happen *before* those.

### IMP-024 — Exclude secret-shaped filenames from `.src` emission

- Exclude secret-shaped filenames from `.src` emission

- **Status:** TODO
- **Category:** security    **Type:** new-feature
- **Area / files:** analyzer/emit.py:2962-2976 (the `f/{index}.src` write, gated only on `options.include_source`), analyzer/emit.py:2628-2637 (`_floor_payload`), analyzer/emit.py:2852-2857 (`flags.notes` assembly), zion.py (a note when a file is withheld)
- **Intent:** `.src` emission writes the whole text of every source file up to 32 MB, with no deny-list, so a tracked `.pem`, `.key`, `id_rsa`, `.npmrc`, `.netrc` or `tests/**/fixtures/**` credential is copied verbatim into the published `_site`.
- **Acceptance criteria:** 1. One named `SECRET_SHAPED` predicate (basename in a fixed list, or a suffix in `.pem/.key/.p12/.pfx/.env/.npmrc/.netrc/.keystore`) suppresses the `.src` blob for that file while the building and its floors still exist. 2. Every suppressed file produces one `flags.notes` line naming the pattern, and the note count equals the number of suppressed files (asserted in the test). 3. A new `tests/test_emit.py::SecretShapedSourceTests` builds a scratch repo containing `id_rsa` and `app.pem` with sentinel secrets and asserts no `f/*.src` contains either sentinel, and that a normal `.py` file's `.src` is still byte-identical to its source.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** M    **Risk:** med    **Depends on:** IMP-001    **Depends on:** IMP-001
- **Priority score:** 10

### IMP-025 — Exclude the output directory from the analyzed walk so in-repo `-o` cannot self-amplify

- Exclude the output directory from the analyzed walk so in-repo `-o` cannot self-amplify

- **Status:** TODO
- **Category:** data-integrity    **Type:** bug-fix
- **Area / files:** zion.py:275-278 (`explicit = bool(args.output)`; `out_dir = args.output or cache_dir_for(root)`), zion.py:39-46 (`cache_dir_for`), analyzer/walk.py:171-182 (`_git_files`, `git ls-files --cached --others --exclude-standard`), analyzer/walk.py:185-201 (`_disk_walk`), zion.py:416-424 (serve reuses the build's `out_dir`)
- **Intent:** There is no guard on `-o` pointing inside the analyzed repo, and `--others` picks up the fresh output, so three consecutive builds grew 142 → 334 → 718 files and 14 MB — a violation of the rule that the analyzer never writes into the repository it analyzes.
- **Acceptance criteria:** 1. When `out_dir` resolves inside `root`, its relative path is excluded from the walk (both the git and disk paths) and the exclusion is recorded in the manifest; when it is outside, behaviour is byte-identical to today. 2. A new `tests/test_cli.py::InRepoOutputDoesNotAmplifyTests` builds a scratch repo three times with `-o out` inside it and asserts the three builds report the same file count and the same `districts` count. 3. `python3 zion.py build . -o .improve/artifacts/demo-city` still exits 0 and reports the same building count as before the change.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 10

### IMP-026 — Exit 2 with a plain message when the analyzed path is not a directory

- Exit 2 with a plain message when the analyzed path is not a directory

- **Status:** TODO
- **Category:** error-handling    **Type:** bug-fix
- **Area / files:** zion.py:738-741 (`main` dispatch, no path validation), zion.py:144, 266, 330, 376 (`cmd_stats`, `cmd_build`, `cmd_report`, `cmd_serve`), analyzer/walk.py:218-224 (`Walker.__init__` raises `NotADirectoryError`)
- **Intent:** `zion stats|build|report|serve /nonexistent` each print `NotADirectoryError: not a directory: /nonexistent` with a full stack trace and exit 1 (reproduced for all four), so a usage mistake reads as a crash.
- **Acceptance criteria:** 1. `main()` validates `args.repo` before dispatch and, when it is not a directory, prints `error: not a directory: <path>` to stderr and exits 2. 2. None of the four subcommands emits a Python traceback for that input. 3. A new `tests/test_cli.py::BadPathExitCodeTests` runs all four subcommands against a nonexistent path and asserts exit 2, the message on stderr and empty stdout; an existing-path run still exits 0.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 10

### IMP-027 — Build the manifest once per build and cache `_readme_purpose`

- Build the manifest once per build and cache `_readme_purpose`

- **Status:** TODO
- **Category:** performance    **Type:** improvement
- **Area / files:** analyzer/emit.py:2828 (`manifest = build_manifest(analysis, layout, strings, options, crypto_meta)`), analyzer/emit.py:3009 (the second call with `measured_caps`), analyzer/emit.py:1644 (`_readme_purpose(analysis, layout)` called twice inside one `build_manifest`, so 4× per build), analyzer/emit.py:1636-1650 (the `orientation` dict)
- **Intent:** Measured on this repo: `build_manifest: 2`, `_readme_purpose: 4`, and everything transitively built — `_district_extras`, `_grade_fields`, `_stats`, `_quality`, the whole `districts` list — is computed twice, with `_readme_purpose` re-reading and re-splitting every district README from disk on each call.
- **Acceptance criteria:** 1. `build_manifest` is called once per build and its result reaches `BuildResult`; the second call either passes the first result forward or is eliminated by computing `measured_caps` before the single call. 2. `_readme_purpose` is bound to a local before the `orientation` dict is built, and a counter-instrumented build shows `build_manifest: 1` and `_readme_purpose: 1`. 3. The emitted `city.json` is byte-identical to the pre-change output for the same repository (asserted against a pinned key/manifest digest in `tests/test_emit.py`), so no legend row, index column or district changes.
- **Verification method:** python3 -m unittest discover -s tests -p 'test_*.py'
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 10

### IMP-028 — Drive the JSON row scan from `bytes.find` instead of per character

- Drive the JSON row scan from `bytes.find` instead of per character

- **Status:** TODO
- **Category:** performance    **Type:** improvement
- **Area / files:** analyzer/parse/tabular.py:112-194 (`count_json_rows`), analyzer/parse/tabular.py:124 (`for ch in text:` over a decoded chunk), analyzer/parse/tabular.py:68-69 (`except csv.Error: pass`), analyzer/parse/tabular.py:210-226 (`parse_data_file` confidence)
- **Intent:** The module's premise is that a multi-gigabyte data asset costs constant memory, but the JSON row scan is a pure-interpreter character loop at roughly 10 M chars/s, so a 1 GB JSON spends 100+ seconds in that loop alone.
- **Acceptance criteria:** 1. `count_json_rows` advances using `bytes.find` over the delimiter set (`"`, `{`, `[`, `,`) on the raw chunk instead of iterating characters, keeping the same in-string / escape / depth state machine. 2. A new `tests/test_parsers.py::JsonRowCountParityTests` asserts the row count is identical to the current implementation over a pinned fixture set (empty object, nested arrays, escaped quotes, escaped backslashes, truncated tail). 3. A 5 MB single-line JSON fixture reports the same `rows` in under 2 seconds, and a 200 MB fixture still streams in chunks (the test asserts peak RSS does not scale with file size). 4. `physical_lines` and `confidence` are unchanged for every fixture.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_parsers.py'` then `python3 -m unittest discover -s tests -p 'test_scale.py'`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 10
- **Notes:** Absorbed IMP-045 (the same per-character JSON scan, cited to the same `tabular.py:124`). Its concrete timing and byte-equivalence criteria are now 3 and 2 here.

### IMP-030 — Bind every emitted note to one `FLAG_NOTES` anchor, and fix the three broken anchors

- Bind every emitted note to one `FLAG_NOTES` anchor, and fix the three broken anchors

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** zion.py:93-118 (`FLAG_NOTES`, 24 flags x lowercase substrings; `hubs` :110 and `clones` :114 are empty tuples, `hotspots` :100 and `trend` :109 share one string), analyzer/emit.py:1427-1451 (`BLIND_NOTE_ANCHORS`, the analyzer's own flag-keyed table), analyzer/health.py:291, analyzer/architecture.py:869, 880, analyzer/report.py (the note consumers)
- **Intent:** `zion stats` prints `[no note from the analyzer]` for `hubs` and `clones` even though the analyzer emits those notes, because their anchors are empty tuples; the answer to "why is this row off?" lives in two tables in two modules, so one flag can carry two different reasons. Measured: 8 of the 24 `FLAG_NOTES` entries are empty, and two anchor strings are shared by more than one flag.
- **Acceptance criteria:** 1. `zion.FLAG_NOTES` is deleted and `stats` resolves a note through `emit.BLIND_NOTE_ANCHORS`, so one flag cannot carry two answers. 2. No entry in that table is an empty tuple: `layering`, `complexity`, `delta`, `hubs`, `abstractness`, `hiddenCoupling`, `clones` and `teams` each name their own reason string. 3. No anchor string appears under two flags, and the `knowledge` anchor no longer depends on `flags.authorship`. 4. A new `tests/test_cli.py::NoteAnchorCoverageTests` builds a scratch repo that triggers each anchor, asserts `zion stats` prints no `[no note from the analyzer]` line, and asserts every string passed to `flags.notes.append` in `analyzer/health.py` and `analyzer/architecture.py` matches at least one anchor.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_cli.py'` then `python3 zion.py report . -f markdown`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 10
- **Notes:** Absorbed IMP-040 ("one reason table, and no flag allowed to map to none"); it required deleting `zion.FLAG_NOTES` too, which contradicted this item's "bind every note" criterion. Corrected: all 24 keys of `FLAG_NOTES` are real and `knowledge` is at :101.

### IMP-047 — Give `.rb`, `.sh`, `.lua`, `.pl`, `.r`, `.jl`, `.sql`, `.vue`, `.svelte` a floor plan

- Give `.rb`, `.sh`, `.lua`, `.pl`, `.r`, `.jl`, `.sql`, `.vue`, `.svelte` a floor plan

- **Status:** TODO
- **Category:** code-health    **Type:** new-feature
- **Area / files:** analyzer/parse/__init__.py:149-153 (`BRACE_EXTS`, 27 extensions), analyzer/parse/__init__.py:176-206 (`EXT_LANGS`), analyzer/parse/__init__.py:239-242 (`CODE_LANGUAGES`, 27 languages), analyzer/parse/__init__.py:330-349 (the dispatch), analyzer/parse/brace.py:29-31 (`_FUNC_KEYWORDS` already lists `def`/`sub`), analyzer/parse/__init__.py:171-174 (the comment-prefix table)
- **Intent:** Twenty extensions that the analyzer already calls code fall through to `generic_parse`, so their buildings have no floors, no complexity and `confidence="low"` — the language list promises structure the dispatcher cannot deliver.
- **Acceptance criteria:** 1. The nine extensions named in the title - `.rb`, `.sh`, `.lua`, `.pl`, `.r`, `.jl`, `.sql`, `.vue`, `.svelte` - route to a reader that returns at least one `Floor` and `confidence != "low"`, asserted by one fixture per extension in a new `tests/test_parsers.py::FloorPlanForEveryCodeExtension`. 2. Every remaining `EXT_LANGS` extension with no reader is named in one new constant `UNPARSED_CODE_EXTS`, and a test asserts that constant is disjoint from the nine in 1 and from `BRACE_EXTS`. 3. Existing JavaScript/TypeScript floor counts are unchanged.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_parsers.py'`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)
- **Notes:** Sharpened: the original criterion 2 was an either/or that an implementer could satisfy by declaring an extension non-code, so both branches are now pinned. Corrected: `BRACE_EXTS` holds 27 extensions, not 17 languages.

### IMP-048 — Give a notebook cell a real span, and attribute its debt markers once

- Give a notebook cell a real span, and attribute its debt markers once

- **Status:** TODO
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** `analyzer/parse/notebook.py:76-84` (`line = end_line = 0`, `complexity = 0`), `analyzer/health.py:651-656` (`start = max(1, floor.line or 1)`), `analyzer/health.py:666` (`"churn": -1`), `analyzer/health.py:683-685` (`floor_risks`, `floor_risks_truncated`, `busiest_floor`)
- **Intent:** One debt marker in a two-cell notebook is attributed to both cells, because every cell is recorded at line 0 and `floor_risks` clamps every span to `[1,1]`.
- **Acceptance criteria:** 1. a two-cell notebook with one marker yields `sum(e["debtMarkers"] for e in risks) <= 1`; 2. a notebook cell carries `line > 0`, `end_line >= line`, and a non-zero `complexity` for a cell containing one `if`; 3. floors with no addressable span are excluded from the risk list with a stated reason rather than clamped to `[1,1]`.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_health.py::test_a_notebook_marker_is_attributed_once_or_not_at_all`, new `tests/test_parsers.py::test_a_notebook_cell_carries_a_line_and_a_branch_count`)
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)

### IMP-050 — Produce all eleven `manifest.caps` rows

- Produce all eleven `manifest.caps` rows

- **Status:** TODO
- **Category:** code-health    **Type:** improvement
- **Area / files:** `analyzer/emit.py:966-970` (`CAP_ORDER`, "a closed set"), `analyzer/emit.py:1133` (`_caps`), `analyzer/gitmeta.py:173-190` (`coupling_capped`, `_skipped_commits`, `_pairs_dropped`), `analyzer/architecture.py:1072-1074` (`hidden_pairs_*`), `analyzer/architecture.py:1093` (`hidden_per_file`), `analyzer/clones.py:274` (`clone_partners`)
- **Intent:** Five of the eleven ids `CAP_ORDER` declares are unreachable, so the co-change pass's own 400-skipped-commit cost and the hidden-pair cut are computed every build and disclosed to nobody.
- **Acceptance criteria:** 1. every id in `CAP_ORDER` has a `_cap(` producer or a row recording why it cannot have one; 2. with `MAX_COUPLING_PAIRS` forced to 1, `manifest.caps` has a `coupling` row with a non-null `dropped`; 3. `gitmeta.py:165-166`'s promise that `emit` turns the cap into that row becomes true, or the comment is corrected in the same commit.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_emit.py::test_every_cap_order_id_has_a_producer_or_a_reason_it_cannot`)
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)

### IMP-081 — Make City Hall, the detail overlay and the vault real dialogs

- Make City Hall, the detail overlay and the vault real dialogs

- **Status:** TODO
- **Category:** accessibility    **Type:** improvement
- **Area / files:** `viewer/index.html:158`, `viewer/index.html:168`, `viewer/index.html:230`, `viewer/index.html:211`, `viewer/js/main.js:3227-3233`, `viewer/js/tour.js:35-44`
- **Intent:** Stop Tab walking a keyboard user out of a full-cell panel into the guide behind it, and stop City Hall and the detail overlay being indistinguishable from the non-modal inspector they overlap.
- **Acceptance criteria:** 1. `#cityhall`, `#detail-overlay` and `#vault` each carry `role="dialog"`, `aria-modal="true"` and an `aria-labelledby` pointing at their existing heading, and `#palette` gains `aria-modal="true"`. 2. While any of them is open, `inert` is set on `#guide` and `#inspector`; `CityHall.show()` records the invoker and `hide()` restores focus to it, as does the detail overlay.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts `viewer/index.html` contains `id="cityhall" hidden role="dialog"`, `id="detail-overlay" hidden role="dialog"` and `role="dialog" aria-modal="true"`, and reads `viewer/js/main.js`/`viewer/js/tour.js` to assert `.inert = true` and `this.invoker.focus()` inside `hide()`; Playwright step `10-city-hall` at 1280x900 is the visual confirmation.
- **Effort:** M    **Risk:** med    **Depends on:** IMP-064    **Depends on:** IMP-064
- **Priority score:** 10  (4 × 5 ÷ 2)

### IMP-112 — Publish the exit-code table, the pipeline overview, and Troubleshooting

- Publish the exit-code table, the pipeline overview, and Troubleshooting

- **Status:** TODO
- **Category:** documentation    **Type:** new-feature
- **Area / files:** new sections after `README.md:45` and after `## Assumptions and limits` (`README.md:1529`); exit codes from `zion.py:181`, `:234`, `:322`, `:367`, `:386`, `:391`, `:409`, `:412`, `:439`, `:456`, `:613`, `:632`, `:657`; pipeline from `CLAUDE.md:99-104`; troubleshooting from the observed failures at `zion.py:51`, `zion.py:427`, `viewer/js` WebGL fallback cited at `README.md:1221`
- **Intent:** a CI author must read `zion.py` to learn that gate failure is 1 and a usage error is 2, a user has no data-flow overview (the one at `CLAUDE.md:99` is agent-facing), and there is no entry for a missing `git`, a non-git target, a busy port or `bench/tmp` filling the disk.
- **Acceptance criteria:** 1. README.md carries a table mapping 0, 1 and 2 to their meanings, naming the uncaught-traceback path explicitly. 2. A `## Troubleshooting` section has one entry per symptom - missing `git`, target is not a git repository, no WebGL, port already in use, `bench/tmp` filling the disk, each exit code - and each entry quotes the exact string the tool emits today. 3. The pipeline one-liner is **not** part of this item: it is IMP-126.
- **Verification method:** new `tests/test_docs.py::SectionTests` asserts the three headings exist, that the pipeline arrow chain appears verbatim, and that every exit code named in the table occurs in `zion.py`; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)
- **Notes:** Trimmed: the original criterion 2 folded in the pipeline overview, which is now its own item (IMP-126) because an architect had merged it here and it is the most-read line in the README.

### IMP-113 — Make every `--help` surface complete and self-enforcing

- Make every `--help` surface complete and self-enforcing

- **Status:** TODO
- **Category:** cli-ergonomics    **Type:** improvement
- **Area / files:** `zion.py:667` (`prog="zion"`, a command that does not exist); no `epilog` and no `RawDescriptionHelpFormatter` on any subparser; missing `help=` at `zion.py:712` (`--format`), `:726` (`--files`), `:727` (`--dir`), `:706` (`--port`, whose 8765 default is invisible); the only `--help` assertion in the suite is `tests/test_cli.py:327-333`
- **Intent:** every usage line names a program the user never types, three options render as bare `  --files FILES`, and nothing prevents the next bare option.
- **Acceptance criteria:** 1. `prog` is derived from `sys.argv[0]`, so `python3 zion.py badcommand` prints `usage: zion.py …`. 2. The top-level `--help` carries an `examples:` epilog with three worked commands. 3. Every option in all six subparsers has non-empty `help=` and a visible default. 4. A new test iterates `zion.build_parser()._subparsers` and asserts no action has empty help.
- **Verification method:** `python3 zion.py --help` and `python3 zion.py build --help`, plus `python3 -m unittest discover -s tests -p 'test_cli.py'` (new `HelpShapeTests`)
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)

### IMP-114 — Add a stdlib-only `lint` job

- Add a stdlib-only `lint` job

- **Status:** TODO
- **Category:** ci    **Type:** new-feature
- **Area / files:** `.github/workflows/pages-vllm.yml:19-42` (no lint step exists); the checks it would run are `python3 -m compileall` over `analyzer/`, `viewer/`, `tools/`, `zion.py`, and `python3 zion.py selftest --check`
- **Intent:** nothing in CI or locally compiles the Python, checks the 23 `viewer/js` modules for syntax, or verifies the documented self-test totals.
- **Acceptance criteria:** 1. A `lint` job runs `python3 -m compileall -q analyzer viewer tools zion.py`, `python3 zion.py selftest --check`, and — only when `node` is already on the runner `PATH` — `node --check` over every file in `viewer/js/`. 2. It installs no package and needs no network beyond the Zion checkout. 3. `deploy` gains `lint` in `needs`.
- **Verification method:** new `tests/test_workflow.py` asserts a `lint` job exists, that no step in it contains `pip install` or `npm`, and that `python3 -m compileall -q analyzer viewer tools zion.py` exits 0 locally; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_workflow.py -q`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)

### IMP-115 — Make every cited number reproducible and delete machine-specific paths

- Make every cited number reproducible and delete machine-specific paths

- **Status:** TODO
- **Category:** documentation    **Type:** bug-fix
- **Area / files:** `README.md:1196-1212` (the two `/Users/denimpatel/Desktop/git/…` reference repositories the README tells the reader to reproduce) and every number derived from them at `README.md:943`, `:951`, `:1142`, `:1515-1516`, `:1537`; `README.md:1220`, `:1232` (`/Applications/Google Chrome.app/…`); `README.md:1303`, `docs/FEATURES.md:1853` (`/Users/pvrun/.nvm/versions/node/v24.21.0/bin`); `docs/FEATURE_IMPROVEMENTS.md:1623`, `:1635`, `:1699` (`cd /Users/pvrun/Desktop/Denim/git/zion`); `tools/verify_city.mjs:49`; `tests/support.py:29-30` (`DEMO_SMALL`/`DEMO_LARGE`, imported by `tests/test_golden.py:153`)
- **Intent:** the entire numeric spine of the README is quoted from two repositories that only exist on the maintainer's machine, so nothing a reader is asked to trust can be checked.
- **Acceptance criteria:** 1. Every `python3 zion.py stats <path>` in README.md points at a path a reader can substitute (this repository, or a named `$ZION_DEMO_REPO` variable), and the block carries the literal marker line `> Numbers below were measured on the author's machine`. 2. No number in README.md, CLAUDE.md, docs/, tools/ or tests/ is presented as independently reproducible unless it is derived from this tree. 3. `grep -rn "/Users/denimpatel\|/Users/pvrun" README.md CLAUDE.md docs/ tools/ tests/` returns 0. 4. `tests/support.py:29-30` (`DEMO_SMALL`, `DEMO_LARGE`) is deleted and its one importer, `tests/test_golden.py:153`, is updated in the same commit.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests -q`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)
- **Notes:** Sharpened: the original criterion 2 was an either/or. The literal marker line is now the thing the test asserts, so the choice is forced.

### IMP-116 — Add table-driven tests for every `--fail-on` key and the stats JSON shape

- Add table-driven tests for every `--fail-on` key and the stats JSON shape

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `analyzer/report.py:68-86` (`TOTAL_KEYS`) and `analyzer/report.py:693` (`evaluate_gates`); `zion.py:349` (gate evaluation) and `zion.py:357` (silent skip); `zion.py:160-181` (the 17-key `stats --json` payload, of which only `flags` is pinned at `tests/test_cli.py:141-146`)
- **Intent:** 23 of 461 tests assert an exit code, none covers every gate condition, and a rename in the `stats --json` payload is a silent breaking change for anyone scripting against it.
- **Acceptance criteria:** 1. A table-driven test in `tests/test_cli.py` runs every key of `report.TOTAL_KEYS` (26 keys today) through `evaluate_gates` on a purpose-built analysis and asserts both `gate.failures` and `gate.unevaluated`. 2. A separate case asserts an unrecognised name produces a non-empty `unevaluated` rather than a silent pass. 3. A test pins the full key set of the `stats --json` payload (derived from the code, with `flags` pinned at `tests/test_cli.py:141-146`), so renaming one key fails the suite.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_cli.py'` and `python3 -m unittest discover -s tests -p 'test_deeper.py'`
- **Effort:** M    **Risk:** low    **Depends on:** IMP-010 (absorbs merged IMP-097)
- **Priority score:** 10  (4 × 5 ÷ 2)
- **Notes:** Corrected: `TOTAL_KEYS` holds 26 keys today, not 23 conditions. The unknown-condition *exit code* is IMP-004's; this item only pins the payload shape.

### IMP-117 — Add tests/test_history.py for the traversal guard and CENSUS_LIMIT

- Add tests/test_history.py for the traversal guard and CENSUS_LIMIT

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** analyzer/history.py:522-545 (`_extract`, the tree's only hand-written tar reader and only path-traversal guard at :534-536), analyzer/history.py:44 (`CENSUS_LIMIT = 30`) and :335 (its only reader), analyzer/history.py:301-303 (`census`), no `tests/test_history.py` exists
- **Intent:** the traversal guard and the census retention cap have never executed in any test, and the guard is the boundary that stops a hostile archive writing outside the scratch directory.
- **Acceptance criteria:** 1. A test builds a `tarfile` containing a `../escape` member, runs `history._extract`, and asserts no file appears outside `target` and that the member is skipped. 2. A test writes 31 census entries through `history.census` and asserts `len(entries) == 30` and that the oldest is the one dropped. 3. A test asserts a link or device member in the archive is ignored (`analyzer/history.py:530-532`).
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_history.py -q` (new file)
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 10  (4 × 5 ÷ 2)
- **Notes:** Corrected: `CENSUS_LIMIT` is at history.py:44, not :41 (`:41` is `SUMMARY_FILE = "summary.json"`).

### IMP-131 — Evaluate each legend-row query once per filter change in `syncGuideCounts`

- Evaluate each legend-row query once per filter change in `syncGuideCounts`

- **Status:** TODO
- **Category:** performance    **Type:** bug-fix
- **Area / files:** viewer/js/main.js:344-380 (`syncGuideCounts`), viewer/js/main.js:328-333 (`countFor`, which compiles and runs one query per call), viewer/js/main.js:2988 (`applyActiveFilter` calls it on every keystroke), viewer/js/main.js:374-380 (the per-row counter loop)
- **Intent:** Every distinct legend row that carries a `query` triggers a full `index.json` pass, so a filter keystroke costs roughly 20 full passes over the whole city - and on a 50,000-file city that is 20 x 50,000 predicate evaluations per character typed.
- **Acceptance criteria:** 1. The legend counts are computed in a single pass over `context.facetIndex`, evaluating each row's predicate once and accumulating every counter in that one traversal. 2. A new `?selftest=1` check `guide-counts-cost-one-pass` counts predicate evaluations during one `syncGuideCounts` call on the demo city and asserts the total is at most `context.facetIndex.length * 2`, not multiplied by the legend row count. 3. Every count the guide displays is byte-identical to the pre-change count for the same filter, asserted by comparing against a pinned expectation in the check.
- **Verification method:** Python test only - a new test in `tests/test_architecture.py` reads the `syncGuideCounts` body and asserts it contains a single traversal construct and no per-row `countFor(` call; then `python3 zion.py selftest --check && python3 -m unittest discover -s tests -p 'test_*.py'`
- **Effort:** S    **Risk:** med    **Depends on:** none
- **Priority score:** 9  (3 × 3 ÷ 1)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C4.3. Verified: `syncGuideCounts` is at main.js:344 and `countFor` at :328; `applyActiveFilter` calls it per keystroke at :2988.

### IMP-051 — Mark pass-through modules and corridors (Z-028)

- Mark pass-through modules and corridors (Z-028)

- **Status:** TODO
- **Category:** new-signal    **Type:** new-feature
- **Area / files:** analyzer/metrics.py:1276-1362 (`import_edges`), analyzer/metrics.py:1416-1417 (`imports_resolved` accumulation), analyzer/health.py:362-370 (the orphan test that reads `import_in_degree`), analyzer/architecture.py:333 (`Ca`/`Ce` per folder), analyzer/emit.py:51-302 (legend contract), docs/FEATURE_IMPROVEMENTS.md:318 (Z-028)
- **Intent:** "A module that only forwards" is a real architectural finding and is invisible: a corridor has no rooms of its own, which is the one thing the building form is good at showing.
- **Acceptance criteria:** 1. a fixture with a module whose only body is re-exports is marked `corridor` and a folder of them is marked as one; 2. the gate is zero own definitions AND high fan-in AND fan-out — not merely "imports something"; 3. the new legend id has exactly one `LEGEND_KEYS` row, no new flag bit, and `python3 zion.py selftest --check` passes.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_insights.py::test_a_pure_re_export_module_is_a_corridor`), then `python3 zion.py selftest --check`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)
- **Notes:** Corrected: `analyzer/health.py:369` was cited as "the import-edge build"; :369 is `if any(fl.is_entrypoint for fl in record.floors):` inside the orphan test. Import edges are built in `analyzer/metrics.py:1276`.

### IMP-052 — Compute coupling lift per partner

- Compute coupling lift per partner

- **Status:** TODO
- **Category:** new-signal    **Type:** new-feature
- **Area / files:** `analyzer/gitmeta.py:279-291` (`index.coupling` raw counts + bulk-commit exclusion), `analyzer/gitmeta.py:366-394` (pair counting), `analyzer/architecture.py:1042-1097` (hidden coupling reads the same counts), `analyzer/emit.py:1002` (`INDEX_COLUMNS`), `docs/FEATURE_IMPROVEMENTS.md:342` (Z-031)
- **Intent:** Every co-change ring in the city looks identical, so "these always change together" and "these once did" are indistinguishable, and a bulk-commit-dominated repository's counts are not a measure of anything.
- **Acceptance criteria:** 1. each emitted pair carries a lift `P(A∩B)/P(A)P(B)` computed from the same denominators the count uses; 2. lift is `None` (not 0) on a repository where every commit is bulk, per the existing bulk rule at `gitmeta.py:366-370`; 3. `lift` is appended to `INDEX_COLUMNS` only — no reordered or reused column, bit 31 untouched; 4. `bridges.json` keeps its existing element order.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_gitmeta.py::test_lift_is_withheld_when_the_denominator_is_invalid`), then `python3 zion.py build . -o .improve/artifacts/demo-city`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)

### IMP-053 — Zone districts by declared role from `.zion/rules.json`

- Zone districts by declared role from `.zion/rules.json`

- **Status:** TODO
- **Category:** new-signal    **Type:** new-feature
- **Area / files:** `analyzer/architecture.py:144` (the hard-coded `.zion/rules.json` path), `analyzer/architecture.py:163` (`load_rules`), `analyzer/architecture.py:180` (`_RuleSet`, today only `layer_of`), `analyzer/architecture.py:528-587` (main sequence, `zone`), `analyzer/emit.py:459` (`_district_extras`), `docs/FEATURE_IMPROVEMENTS.md:642` (Z-067)
- **Intent:** A repository that declares "this folder is domain, that one is adapter" gets no check that the declaration is true, so an architectural boundary exists only in prose.
- **Acceptance criteria:** 1. a rules file with a `zones` map assigns each matching folder a declared role, and a folder whose imports cross its role's allowed direction is reported as a violation; 2. the existing main-sequence `zone` field keeps its current name and its `zone:pain` query word keeps working; 3. the declared role is published in `districts[]` alongside, not in place of, the current zone; 4. a rules file with no `zones` key produces exactly today's output.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_architecture.py::test_a_declared_role_is_checked_against_the_imports`)
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)

### IMP-054 — Paint CODEOWNERS teams as wards

- Paint CODEOWNERS teams as wards

- **Status:** TODO
- **Category:** new-signal    **Type:** new-feature
- **Area / files:** `analyzer/owners.py:236-420` (`load_codeowners`, `parse_codeowners`), `analyzer/owners.py:346-357` (folder-level roll-up), `analyzer/emit.py:737-866` (`_district_extras`), `analyzer/owners.py:175-229` (`folder_authors`, dead), `docs/FEATURE_IMPROVEMENTS.md:650` (Z-068)
- **Intent:** A repository's own statement of who owns which folder is resolved, checked for drift, and then dropped — so the one ground truth about team boundaries never reaches the city.
- **Acceptance criteria:** 1. every district carries `ward`, `wardShare` and `wardDrift`, with the team's name interned through the existing string table so a locked city reveals nothing; 2. a district whose named owners wrote less than half its lines reports a non-zero `wardDrift`; 3. the new legend id has exactly one `LEGEND_KEYS` row, no new flag bit, and `python3 zion.py selftest --check` passes.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_people.py::test_a_district_names_its_codeowners_ward`)
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)

### IMP-082 — Say what a building is, once, on first run

- Say what a building is, once, on first run

- **Status:** TODO
- **Category:** onboarding    **Type:** new-feature
- **Area / files:** `viewer/js/main.js:907-1010`, `viewer/index.html:36`, `viewer/index.html:49-56`
- **Intent:** Give a first-time visitor one sentence naming what a building is and what the colour lens does, instead of dropping them into a 57-row legend with no way in.
- **Acceptance criteria:** 1. With no `zion-onboarded` flag in `localStorage`, the guide's first card is an orientation card, one sentence naming the height encoding and the lens, dismissible, and the dismissal writes the flag. 2. On a second load the card is absent and the guide starts at the legend, and the card is announced once through `#hud-live` (`main.js:3258-3270`) rather than appearing silently.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/main.js` and asserts `renderOrientation` writes to `hud-live` and reads a `zion-onboarded` localStorage key; Playwright step `01-default-desktop` at 1280x900 shows the card on a cleared profile and step `44-guide-top` after dismissal.
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)

### IMP-083 — Give the interior camera its own aim

- Give the interior camera its own aim

- **Status:** TODO
- **Category:** interaction    **Type:** bug-fix
- **Area / files:** `viewer/js/main.js:5256`, `viewer/js/main.js:5235-5255`, `viewer/js/interior.js:157`
- **Intent:** Stop the outside walk camera's yaw and pitch overwriting the interior camera's every frame, which is what leaves a reader facing the ceiling with no correction but `Esc` (`33-interior.png`, `34-interior-floor2.png`).
- **Acceptance criteria:** 1. The interior owns a yaw/pitch pair seeded from `_placeCamera`'s framing; `driveInterior` no longer passes `walk.yaw`/`walk.pitch` in, and `lookDelta` in interior mode updates the interior's own pair. 2. Leaving interior mode hands the pair back to the walk camera so the outside view is unchanged, and the existing self-test's interior step still passes.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/main.js` and asserts the `driveInterior` body no longer contains `interior.look(walk.yaw, walk.pitch)` and that the interior's yaw/pitch are written somewhere in the same module; Playwright step `33-interior` at 1280x900 confirms the framing.
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)

### IMP-084 — Split the overloaded `E` and `Space` bindings

- Split the overloaded `E` and `Space` bindings

- **Status:** NEEDS-HUMAN
- **Category:** interaction    **Type:** improvement
- **Area / files:** `viewer/js/main.js:4952-4955`, `viewer/js/main.js:4885-4890`, `viewer/js/cameras.js:157`, `viewer/index.html:263-276`
- **Intent:** Stop one keystroke meaning three things — `E` ascends in fly, zooms in plan, and tries to enter a building; `Space` ascends, spins in orbit, and stops the tour.
- **Acceptance criteria:** 1. A written decision on which binding owns ascend and which owns enter, reflected in the footer `.keys` legend and in `docs/FEATURES.md` in the same change. 2. Pressing the ascend key in fly mode never calls `handleEnter()`, and pressing enter never changes altitude, asserted by a new `?selftest=1` check.
- **Verification method:** Human decision first; then a new test in `tests/test_architecture.py` asserting the `.keys` block mentions the chosen enter binding and no longer claims `E` alone means enter, plus a new `?selftest=1` check `one-key-one-action` whose result is captured at 1280x900 and 390x844.
- **Effort:** M    **Risk:** high    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)
- **Notes:** NEEDS-HUMAN: this changes a published, documented binding. `index.html:263-276` teaches `E` as "up, or enter" and `cameras.js:157` puts `Space` in the fly ascend set; three agents have now documented the conflict without resolving it, and renaming either key changes muscle memory for existing users and the README's screenshots. Needs a product call, not a code call — and it should land with the IMP-085 help overlay so the new bindings are taught in one place.

### IMP-119 — Add tests/test_viewer_modules.py that every viewer/js module parses and resolves

- Add tests/test_viewer_modules.py that every viewer/js module parses and resolves

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** new `tests/test_viewer_modules.py`; `viewer/js/*.js` (22 modules) and `viewer/js/parts/*.js` (7 modules), 1,210,785 bytes in total; the only existing check is `MirrorTests` reading `main.js` and `facets.js` as text (`tests/test_third_layer.py:307`, `:312`, `:332`)
- **Intent:** Not one line of the viewer is executed by any test, so a renamed module or a typo'd import is a 404 at page load rather than a red suite.
- **Acceptance criteria:** 1. The test parses every `import ... from './x.js'` in `viewer/js/**/*.js`, resolves each target and asserts the file exists and exports each named symbol. 2. When `node` is on `PATH` it runs `node --check` over all 29 modules; when it is not, that half skips cleanly and the import-graph half still runs. 3. Renaming `viewer/js/labels.js` fails the suite. 4. The module count the test pins is derived with `glob`, not hardcoded.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_viewer_modules.py -q`; the node half is exercised with `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH"`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)
- **Notes:** Corrected: there are 29 modules (22 in `viewer/js/`, 7 in `viewer/js/parts/`), not 23, and they total 1,210,785 bytes, not ~490 KB. The "23" and "490 KB" figures appear in `.improve/REPO_PROFILE.md` section 10 and should be corrected there too.

### IMP-120 — Replace the stale demo images and move them below the tagline

- Replace the stale demo images and move them below the tagline

- **Status:** TODO
- **Category:** documentation    **Type:** improvement
- **Area / files:** `README.md:3` (`sample-zion.gif`, 6.6 MB), `README.md:5` (`sample-zion.png`, 2.9 MB) — both autoplay above the tagline at `README.md:6`, and both predate the City Guide redesign (the PNG shows a `LEGEND` panel and a `KEYS` panel that no longer exist, and an old footer with no `R`, `M`, `L` or `K`)
- **Intent:** the first thing on the page is 9.5 MB of media showing a UI that no longer exists, for a tool whose entire argument is visual legibility.
- **Acceptance criteria:** 1. `sample-zion.png` is a capture of the current viewer (City Guide visible, current footer with `R`, `M`, `L` and `K`, current title-bar buttons), produced by the existing Playwright drivers in `.improve/artifacts/`. 2. The hero line `**Turn any repository into an explorable 3D city.**` (README.md:6) has a lower line index than every `![` line in the file. 3. `sample-zion.gif` is either absent from the tree or under 5 MB (`stat -f %z`). 4. No generated city is committed - only images.
- **Verification method:** new `tests/test_docs.py::HeroOrder` asserts the tagline line index is lower than every `!\[` line index and that `sample-zion.png`/`sample-zion.gif` are under 5 MB; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)
- **Notes:** Sharpened: the original criterion 3 was an either/or ("compressed or dropped") with no threshold test; the size check is now a single command.

### IMP-121 — Add tests/test_metrics.py and tests/test_report.py

- Add tests/test_metrics.py and tests/test_report.py

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `analyzer/metrics.py` (1520 lines: `RepoFlags`, `district_rollup`, `folder_rollup`, `debt_*`, all reached only indirectly) and `analyzer/report.py` (961 lines: `render_markdown`, `evaluate_gates`, `BUDGETS`, `CAPS`); no `tests/test_metrics.py` or `tests/test_report.py` exists
- **Intent:** two of the three largest modules in the analyzer have no dedicated test, so a change to a flag ladder, a budget or the Markdown renderer's headings is caught only by whichever other test happens to touch it.
- **Acceptance criteria:** 1. `tests/test_metrics.py` asserts `set(RepoFlags().to_dict())` equals its own derived field list (25 names today, `notes` included) and pins `district_rollup` / `folder_rollup` / `debt_*` on a committed fixture. 2. `tests/test_report.py` asserts `render_markdown` emits one section per top-level signal and that `evaluate_gates` returns a non-empty `unevaluated` for an unknown key. 3. Neither file hardcodes a count that `python3 zion.py selftest --check` derives.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_metrics.py tests/test_report.py -q` (both new files), then `python3 -m unittest discover -s tests -p 'test_*.py'`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)
- **Notes:** Corrected: `RepoFlags().to_dict()` has 25 keys including `notes`; the 24 the existing test asserts is that set minus `notes` (`tests/test_cli.py:146`).

### IMP-122 — Add pyproject.toml, vendor/__init__.py and __version__

- Add pyproject.toml, vendor/__init__.py and __version__

- **Status:** TODO
- **Category:** packaging    **Type:** new-feature
- **Area / files:** new `pyproject.toml` at the repo root (absent); `vendor/` has no `__init__.py`, so `analyzer/crypto.py:61` (`from vendor.aes_gcm import gcm_encrypt`) resolves only via the `sys.path.insert` at `zion.py:26`; `zion.py` has no `__version__` and no `--version`
- **Intent:** the analyzer is not importable outside `zion.py`, and the published Pages artifact gives no indication which Zion built it — with no packaging, `git clone` is the whole install story.
- **Acceptance criteria:** 1. `pyproject.toml` declares `name = "zion"`, `requires-python = ">=3.9"`, `py-modules = ["zion"]` and `[project.scripts] zion = "zion:main"`, with **no** runtime dependency list. 2. `vendor/__init__.py` exists, so `cd /tmp && PYTHONPATH=<repo> python3 -c "import analyzer.crypto"` exits 0. 3. `python3 zion.py --version` exits 0 printing a `\d+\.\d+` version and the same string appears in the generated `manifest.json`. 4. `python3 -m unittest discover -s tests -p 'test_*.py'` still passes unchanged on 3.9.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` plus a new `tests/test_packaging.py` that runs the import and `--version` checks in a subprocess; then `python3 zion.py selftest --check && python3 zion.py build . -o .improve/artifacts/demo-city`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)
- **Notes:** Dependency on the deleted IMP-110 (ruff config) removed - this item creates `pyproject.toml` for packaging only, with no tool configuration in it.

### IMP-123 — Delete `verify_city.mjs`'s hardcoded path and document all seven flags

- Delete `verify_city.mjs`'s hardcoded path and document all seven flags

- **Status:** TODO
- **Category:** ci    **Type:** new-feature
- **Area / files:** `tools/verify_city.mjs` (628 lines, 15 states, exit 1 on failure; runs green today on node v24.21.0 with 153/153 self-test) has no workflow reference; `CLAUDE.md:48-56` documents its behaviour imprecisely and none of its seven flags (`--city`, `--out`, `--port`, `--budget`, `--only`, `--state-budget`, `--skip-selftest`); `tools/verify_city.mjs:49` hardcodes a `/Users/pvrun/.nvm/...` playwright path; `.github/workflows/pages-vllm.yml` has no job for it
- **Intent:** a green, exit-code-1, self-test-gated 15-state harness exists and nothing runs it, so the viewer's only executable check is manual.
- **Acceptance criteria:** 1. `tools/verify_city.mjs:49`'s hardcoded absolute playwright path is deleted; the module resolves playwright from `ZION_PLAYWRIGHT` or a bare `playwright` on `PATH`, and `grep -c "/Users/" tools/verify_city.mjs` returns 0. 2. `CLAUDE.md:48-56` documents all seven flags (`--city`, `--out`, `--port`, `--budget`, `--only`, `--state-budget`, `--skip-selftest`) and states the exit condition exactly as `tools/verify_city.mjs:617-618` implements it: a console error inside a state window reds that state, one outside every window does not fail the run. 3. The same seven flags appear in README.md or CLAUDE.md, so there is one place to look. 4. A new `tests/test_workflow.py` case asserts `/Users/` does not occur in `tools/`, and a new `tests/test_docs.py` case asserts all seven flag names occur in `CLAUDE.md`.
- **Verification method:** `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH" && python3 zion.py build tests/fixtures/tiny-repo -o .improve/artifacts/demo-city && node tools/verify_city.mjs --city .improve/artifacts/demo-city --out .improve/artifacts/shots` (15 states, 0 red, exit 0)
- **Effort:** M    **Risk:** med    **Depends on:** IMP-107    **Depends on:** none
- **Priority score:** 8  (4 × 4 ÷ 2)
- **Notes:** Promoted from NEEDS-HUMAN. Three of its four criteria are ordinary verifiable work in `tools/` and `CLAUDE.md` and never touch CI. The original criterion 2 - a CI job that installs node and Playwright - changes what CI fetches and stays parked: it is recorded here as a human decision and must not be implemented under this item.

### IMP-055 — Resolve the seven declared-but-unused analyzer stubs

- Resolve the seven declared-but-unused analyzer stubs

- **Status:** TODO
- **Category:** code-health    **Type:** improvement
- **Area / files:** `analyzer/parse/__init__.py:82` (`ParseResult.balanced`), `analyzer/parse/__init__.py:96` (`import_alts`), `analyzer/parse/__init__.py:105` (`debt_markers`), `analyzer/parse/__init__.py:117-125` (`classes`/`abstract_classes`), `analyzer/parse/__init__.py:60` (`Floor.truncated`), `analyzer/gitmeta.py:173-190` (coupling cap disclosure)
- **Intent:** Seven fields are declared with a docstring promising a consumer that does not exist, including `Floor.truncated` — the flag that says a floor's `end_line` is a bound rather than a reading, which no viewer can act on.
- **Acceptance criteria:** 1. A new `analyzer/parse/__init__.py` constant `CONSUMED_FIELDS` names every `ParseResult`/`Floor` field the pipeline actually reads, and a new `tests/test_deeper.py::ContractTests::test_every_stub_field_is_consumed_or_deleted` asserts each of the five named fields - `ParseResult.balanced` (:82), `ParseResult.import_alts` (:96), `ParseResult.debt_markers` (:105), `ParseResult.classes`/`abstract_classes` (:117-125), `Floor.truncated` (:60) - is either in that constant or deleted from the dataclass in the same commit. 2. `Floor.truncated` either reaches `f/<n>.json` per floor or is removed - its per-floor form is not silently dropped while only its count reaches `flags.notes`. 3. `gitmeta.py:165-166`'s promise that `emit` turns the coupling cap into a `caps` row becomes true, or that comment is corrected in the same commit.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_deeper.py'`
- **Effort:** M    **Risk:** low    **Depends on:** IMP-050    **Depends on:** IMP-050
- **Priority score:** 7.5  (3 × 5 ÷ 2)
- **Notes:** Sharpened: the original criterion 1 was an either/or per field with no named verdict, so the five fields are now named individually and the verdict is written into one constant.

### IMP-056 — Publish the thresholds in force, the reach population and the review populations

- Publish the thresholds in force, the reach population and the review populations

- **Status:** TODO
- **Category:** code-health    **Type:** improvement
- **Area / files:** `analyzer/architecture.py:625` (`arch.thresholds`), `analyzer/architecture.py:334-339,660-684` (`reach_in`/`reach_out`/`widened`), `analyzer/architecture.py:822-824` (`flag_gaps`, names not count), `analyzer/health.py:862-881` (`review()["populations"]`), `analyzer/emit.py:512-553` (`_review`, copies 17 of 18 keys), `analyzer/emit.py:737-866` (`_district_extras`)
- **Intent:** Three numbers that change what a district's numbers mean — which bar was applied, which population the instability was measured over, and how large each shortlist's population was — are computed and never shipped.
- **Acceptance criteria:** 1. `manifest["architecture"]["thresholds"]` equals `analysis.architecture.thresholds` for a repo with a rules file; 2. a district placed on the reach population carries `instabilityPopulation == "reach"`; 3. `set(manifest["review"]["populations"]) == set(health.review(analysis)["populations"])`.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_emit.py::test_the_manifest_publishes_the_thresholds_and_populations_in_force`)
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 7.5  (3 × 5 ÷ 2)

### IMP-085 — Add a `?` help overlay listing every binding

- Add a `?` help overlay listing every binding

- **Status:** TODO
- **Category:** onboarding    **Type:** new-feature
- **Area / files:** `viewer/index.html:150-160`, `viewer/js/main.js:4874-4976`, `viewer/index.html:262-277`
- **Intent:** Give the app a discoverable help affordance — the capture log's `anyHelpButton` is `[]` and the footer is the only reference — so a new reader is not left hunting.
- **Acceptance criteria:** 1. A `Help` button in the titlebar opens a dialog with `id="help"` listing every key the global handler recognises, one line each, generated from the same table the handler dispatches through so the two cannot drift. 2. `?` opens the same dialog from anywhere outside a text field, and Escape closes it.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts `viewer/index.html` contains `id="help"` and `viewer/js/main.js` contains `setupHelp`, and asserts the help list is built from the same key table the `switch (event.code)` dispatch reads rather than from a hand-written list; Playwright step `01-default-desktop` at 1280x900 opens it.
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 7.5  (3 × 5 ÷ 2)

### IMP-086 — Give boot a progress fraction, a cancel and a retry

- Give boot a progress fraction, a cancel and a retry

- **Status:** TODO
- **Category:** ux    **Type:** improvement
- **Area / files:** `viewer/js/main.js:8013-8014`, `viewer/js/main.js:8027-8033`, `viewer/index.html:293`, `viewer/css/hud.css:579-597`
- **Intent:** Turn the bare spinner and five phrases of `43-boot-loading.png` into a state that reports how much is left, can be abandoned, and can be retried after a failure.
- **Acceptance criteria:** 1. `progress(text, done, total)` writes a fraction into `#loading-progress` alongside the text, and `#loading` carries a Cancel control that aborts the boot and shows the existing "serve over http" hint. 2. The error path renders a `Retry` button that re-runs `boot()` instead of leaving a dead `<pre>`-shaped message.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` asserts `viewer/css/hud.css` contains `#loading-progress`, that `main.js`'s `progress(` takes three parameters, that `viewer/index.html` contains `id="loading-cancel"`, and that the error path renders a button whose label is `Retry`; Playwright step `43-boot-loading` at 1280x900 is the visual check.
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 7.5  (3 × 5 ÷ 2)

### IMP-057 — Compute a churn slope over the activity series

- Compute a churn slope over the activity series

- **Status:** TODO
- **Category:** new-signal    **Type:** new-feature
- **Area / files:** `analyzer/health.py:442-514` (`_finalize_trend`, quarter-over-quarter), `analyzer/health.py:70` (`MIN_HISTORY_COMMITS`), `analyzer/gitmeta.py:431-451` (`_finalize_activity`, 24 × 30-day buckets), `analyzer/emit.py:1002` (`INDEX_COLUMNS`), `docs/FEATURE_IMPROVEMENTS.md:350` (Z-032)
- **Intent:** The city says how much work a file got and whether the last 90 days beat the 90 before, but never whether the rate of change is accelerating — which is the question a crane asks.
- **Acceptance criteria:** 1. a file with ≥6 populated 30-day buckets reports a least-squares slope over them; 2. a file below the stated minimum window reports `slope = 0`, not a fitted number on three points; 3. `slope` is appended to `INDEX_COLUMNS` only, with no reordered or reused column and bit 31 untouched.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_health.py::test_a_rising_file_carries_a_positive_slope`), then `python3 zion.py build . -o .improve/artifacts/demo-city`
- **Effort:** M    **Risk:** med    **Depends on:** none    **Depends on:** none
- **Priority score:** 6  (3 × 4 ÷ 2)

### IMP-087 — Pinch-zoom and two-finger pan the camera on touch

- Pinch-zoom and two-finger pan the camera on touch

- **Status:** TODO
- **Category:** interaction    **Type:** new-feature
- **Area / files:** `viewer/js/main.js:4394-4435`, `viewer/js/main.js:4419`, `viewer/js/cameras.js:152-158`
- **Intent:** Make the 3D view usable on a touchscreen at all, for anyone opening a city on a phone.
- **Acceptance criteria:** 1. `pointerdown`/`pointerup` track a `Set` of active `pointerId`s; with two or more down, the change in inter-pointer distance scales the dolly and the change in midpoint pans, and the gesture suppresses the look-drag path. 2. The mouse path is byte-identical in behaviour — a single-pointer drag still looks, a single click still inspects — and a new `?selftest=1` check `two-pointers-dolly` exercises it through synthetic `PointerEvent`s.
- **Verification method:** Python test only — a new test in `tests/test_walk.py` reads `viewer/js/main.js` and asserts the pointer handlers reference a `pointers` set and a `size >= 2` branch, and asserts the string `two-pointers-dolly` appears in `runSelfTest`; `python3 zion.py selftest --check` derives the new total.
- **Effort:** M    **Risk:** med    **Depends on:** IMP-073    **Depends on:** IMP-073
- **Priority score:** 6  (3 × 4 ÷ 2)

### IMP-088 — Name a file in every tour caption

- Name a file in every tour caption

- **Status:** TODO
- **Category:** ux    **Type:** improvement
- **Area / files:** `viewer/js/tour.js:864-930`, `viewer/js/tour.js:1082-1100`, `viewer/js/palette.js:381`
- **Intent:** Let a first-time viewer land on a named file at each tour stop, instead of only a folder and a ladder of counts.
- **Acceptance criteria:** 1. `districtCaption` consults the already-loaded spotlight table and names one concrete file per stop, chosen by the same ranking `spotlightTable` uses, and says why that file is worth the stop. 2. A stop with no file to name falls back to the current caption rather than printing a placeholder, and a locked city still tours on the district record alone.
- **Verification method:** Python test only — a new test in `tests/test_architecture.py` reads `viewer/js/tour.js` and asserts the `districtCaption` body references `spot` / the spotlight rows and calls the source's string resolver, and asserts the caption text is written with `escapeHtml` as `tour.js:720` already requires; Playwright step `11-tour` at 1280x900 shows a filename in the caption.
- **Effort:** M    **Risk:** low    **Depends on:** IMP-082    **Depends on:** IMP-082
- **Priority score:** 6  (3 × 4 ÷ 2)

### IMP-124 — Add CONTRIBUTING.md

- Add CONTRIBUTING.md

- **Status:** TODO
- **Category:** onboarding    **Type:** new-feature
- **Area / files:** new `CONTRIBUTING.md` at the repo root; the practical knowledge it must carry lives only in agent-facing `CLAUDE.md:207-397`, `README.md:1159-1185` and `zion.py:469-474`
- **Intent:** the rules that actually govern a change — run one test, add a legend row, `selftest --check`, append-only `INDEX_COLUMNS`/`FLAG_*`, never commit a generated city, stdlib only — are addressed to an agent, so a human contributor rediscovers each by breaking it.
- **Acceptance criteria:** 1. `CONTRIBUTING.md` covers: how to run one test (`python3 -m unittest discover -s tests -p 'test_golden.py' -k town_hall`), how to add a legend row, the `python3 zion.py selftest --check` rule and why counts are derived, the append-only flag/index rule, the stdlib-only rule, and "no generated cities in git". 2. It links to `CLAUDE.md:207` for the full invariant list rather than duplicating it. 3. It does not restate the ~90 lines README.md and CLAUDE.md already duplicate.
- **Verification method:** new `tests/test_docs.py::ContributingTests` asserts `CONTRIBUTING.md` exists and contains each of the six topics by heading; run `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_docs.py -q`
- **Effort:** M    **Risk:** low    **Depends on:** none    **Depends on:** none
- **Priority score:** 6  (3 × 4 ÷ 2)

### IMP-125 — Pin the vLLM checkout to an explicit revision

- Pin the vLLM checkout to an explicit revision

- **Status:** TODO
- **Category:** ci    **Type:** improvement
- **Area / files:** `.github/workflows/pages-vllm.yml:26-31` (`actions/checkout@v4` of `vllm-project/vllm` with `fetch-depth: 0`, no cache, no `ref:` pin, replayed every Monday at 06:00)
- **Intent:** the weekly job re-downloads vLLM's entire history every run to compute authorship and churn, and the artifact silently changes content each Monday with no diff surfaced.
- **Acceptance criteria:** 1. The vLLM checkout step in `.github/workflows/pages-vllm.yml:26-31` carries an explicit `ref:` (a tag or a 40-hex SHA) instead of tracking the default branch, and the resolved SHA is written to `$GITHUB_OUTPUT` and saved as a build artifact. 2. A new `tests/test_workflow.py` asserts the vLLM checkout step carries a `ref:` input and that its `uses:` is not an unpinned `@vN` tag. 3. No other job's behaviour changes, and the `test` and `lint` jobs still run with no vLLM checkout and no network fetch.
- **Verification method:** `PATH="$HOME/Library/Python/3.9/bin:$PATH" pytest tests/test_workflow.py -q`
- **Effort:** M    **Risk:** high    **Depends on:** IMP-107    **Depends on:** IMP-107
- **Priority score:** 6  (3 × 4 ÷ 2)
- **Notes:** Promoted from NEEDS-HUMAN and narrowed to the reproducible-revision half, which is a one-line workflow edit plus a test. The caching half of the original finding (keying a cache on the SHA, and agreeing the runner's time budget) is still parked: it changes what CI fetches and how long the Pages job may take, and needs a maintainer.

### IMP-089 — Delete the six unreferenced viewer symbols and the `globalThis.zion` back door

- Delete the six unreferenced viewer symbols and the `globalThis.zion` back door

- **Status:** TODO
- **Category:** robustness    **Type:** tooling
- **Area / files:** `viewer/js/labels.js:169-172` (the `globalThis.zion` back door), `viewer/js/main.js:280-285` (`layerOff`), `viewer/js/main.js:4745-4757` (`startTour`), `viewer/js/cameras.js:167-170`, `viewer/js/cameras.js:577-580`, `viewer/js/main.js:7915` (`state.tourFrozen`)
- **Intent:** Six symbols and one global back door are shipped and never called, so the next reader cannot tell dead code from live code. The eight duplicated JS helpers and the five unreferenced exports are a second, separate piece of work and are deliberately not in this commit.
- **Acceptance criteria:** 1. Each of the seven findings is deleted. 2. A new `tests/test_architecture.py::DeadSymbolTests` asserts each name has exactly one occurrence left in `viewer/js/` (its own definition site is gone), and names the file it was removed from. 3. `python3 zion.py selftest --check` still derives the same total and the full suite passes.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_architecture.py'` then `python3 zion.py selftest --check`
- **Effort:** M    **Risk:** med    **Depends on:** IMP-080    **Depends on:** IMP-080
- **Priority score:** 5  (2 × 5 ÷ 2)
- **Notes:** Narrowed. The original bundled 23 findings (5 unreferenced exports, 7 uncalled functions, 3 unreachable blocks, 8 duplicated helpers) across 12 files into one M item, which is not one commit. The 8 duplicated JS helpers (two `escapeHtml` copies, two `el()` copies, two pluralisers) are deliberately left for a follow-up item; folding a cross-file dedup into this one would exceed a single commit.

### IMP-132 — Compute the chip and histogram counts in one pass instead of fourteen

- Compute the chip and histogram counts in one pass instead of fourteen

- **Status:** TODO
- **Category:** performance    **Type:** improvement
- **Area / files:** viewer/js/main.js:3141-3187 (`renderChips`: 5 separate `context.facetIndex.filter(...)` passes at :3167-3186), viewer/js/main.js:3090-3140 (`renderHistogramChips`: 9 histogram dimensions, each with its own `sort`), viewer/js/main.js:2988 (the call that re-runs both on every chip re-render)
- **Intent:** Each chip and histogram re-render costs five full filter passes plus nine sorted histograms over the whole city. On a 50,000-file city that is ~15 passes and 9 sorts per interaction, for numbers that are all derived from the same rows.
- **Acceptance criteria:** 1. One traversal produces every chip count and every histogram bucket; `context.facetIndex.filter(` no longer appears inside `renderChips` or `renderHistogramChips`. 2. Each histogram's counts are bucketed in the same traversal and sorted once at the end, not once per dimension. 3. Every count and every rendered histogram bin is byte-identical to the pre-change output for the same manifest, asserted against a pinned expectation in a new `?selftest=1` check `chip-counts-match-the-previous-implementation`.
- **Verification method:** Python test only - a new test in `tests/test_architecture.py` asserts neither function contains `facetIndex.filter(` and that the total number of `.sort(` calls in the module does not increase; then `python3 zion.py selftest --check && python3 -m unittest discover -s tests -p 'test_*.py'`
- **Effort:** M    **Risk:** med    **Depends on:** IMP-131
- **Priority score:** 4.5  (3 × 3 ÷ 2)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C4.5. Verified: `renderChips` is at main.js:3141, `renderHistogramChips` at :3090, and the five `filter` passes are at :3167-3186. Do IMP-131 first - it is the same traversal and the same file.

### IMP-133 — Give the fly camera collision so street-level flight does not pass through buildings

- Give the fly camera collision so street-level flight does not pass through buildings

- **Status:** TODO
- **Category:** interaction    **Type:** new-feature
- **Area / files:** viewer/js/main.js:4618 (`setMode`, where the fly camera takes over), viewer/js/cameras.js:109-116 (`FlyCamera.clamp`, which only keeps the eye above `y = 1.2` and inside a `span * 1.5 + 200` envelope), viewer/js/main.js:2640 (`context.grid = new CollisionGrid(shown)`), viewer/js/collision.js:112-124 (`resolve`)
- **Intent:** Walk mode resolves collisions and orbit mode does not need them, but the fly camera - the mode a first visitor uses - has none. Flying at street level puts the near plane inside buildings with no fade, no push-out and no prompt, which is the cheapest way for the tool to look broken.
- **Acceptance criteria:** 1. The fly camera's position goes through `CollisionGrid.resolve` after each move, with the same eye-height and player-radius constants walk mode uses. 2. A new `?selftest=1` check `fly-camera-never-enters-a-solid` flies the camera through the densest district in the demo city and asserts the reported fraction of frames inside a solid box is 0. 3. The existing `escape-closes-inspector` and interior self-test steps are unchanged, and `python3 zion.py selftest --check` derives the new total.
- **Verification method:** Python test only - a new test in `tests/test_architecture.py` reads `viewer/js/cameras.js` and asserts `resolve` (or `grid.resolve`) is called inside the fly camera's update path, and asserts the string `fly-camera-never-enters-a-solid` appears in `runSelfTest`; then `python3 zion.py selftest --check`
- **Effort:** M    **Risk:** med    **Depends on:** IMP-065
- **Priority score:** 4.5  (3 × 3 ÷ 2)
- **Notes:** Found in `.improve/reports/recon-viewer.md` section C, finding C10.1. Depends on IMP-065, which is what makes `resolve` safe to call: today a non-finite position yields a `NaN` cell key and the grid silently reports no collision.

### IMP-060 — Add a bounded secret/credential scan

- Add a bounded secret/credential scan

- **Status:** TODO
- **Category:** new-signal    **Type:** new-feature
- **Area / files:** `analyzer/clones.py` (a new pass beside the fingerprint pass), `analyzer/parse/__init__.py:256-271` (`scan_debt`, the existing marker path), `analyzer/metrics.py:585-621` (`compute_flags`, `RepoFlags`), `analyzer/emit.py:309` (`StringTable`, the interning path), `analyzer/emit.py:51` (legend contract), `docs/FEATURE_IMPROVEMENTS.md:366` (Z-034)
- **Intent:** A committed credential has no representation in the city at all, and the one secret this repo is known to publish leaks through `walk.py` into `out/f/0.src`.
- **Acceptance criteria:** 1. a finding is file + line + marker *category* only — never the matched text, never the value — and every emitted name goes through `StringTable` so a locked city reveals nothing; 2. the pattern set is a short allowlisted list shipped in the source, with its false-positive behaviour stated in the legend row; 3. the new flag is a new appended bit with bit 31 reserved and no existing bit reordered; 4. the new legend id has exactly one `LEGEND_KEYS` row.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_*.py'` (new `tests/test_health.py::test_a_secret_is_reported_by_category_and_never_by_value`), then `python3 zion.py selftest --check`
- **Effort:** L    **Risk:** high    **Depends on:** none
- **Priority score:** 4  (4 × 3 ÷ 3)

### IMP-090 — Ship a colour-blind-safe palette alongside the archetype colours

- Ship a colour-blind-safe palette alongside the archetype colours

- **Status:** NEEDS-HUMAN
- **Category:** visual-design    **Type:** new-feature
- **Area / files:** `viewer/js/city.js` (`ARCHETYPE_COLORS`), `viewer/js/city.js:441-457`, `viewer/js/main.js:116` (lens `<select>`), `docs/VISUALIZATION_ROADMAP.md` (J4)
- **Intent:** Give a colour-blind reader a second, distinguishable archetype palette, so districts are separable without relying on hue alone.
- **Acceptance criteria:** 1. A written decision on which alternative palette (and whether it is opt-in via the lens dropdown or a `#palette-variant` URL parameter). 2. Once chosen, every archetype, the 12 language swatches and the 12 health bands have a second set of fills that stay >= 3:1 against `--panel` and are separable in greyscale, with the redundant cue from IMP-077 carrying the rest.
- **Verification method:** Human decision first; then a new test in `tests/test_architecture.py` asserts the chosen palette table exists, that every archetype has an entry in it, and that the 12 language swatches in the two sets differ pairwise; Playwright steps `05-lens-health` and `32-legend-row-open` at 1280x900 re-captured.
- **Effort:** L    **Risk:** high    **Depends on:** IMP-077    **Depends on:** IMP-077
- **Priority score:** 4  (4 × 3 ÷ 3)
- **Notes:** NEEDS-HUMAN: this is a subjective visual redesign, not a defect. It is roadmap item J4 in `docs/VISUALIZATION_ROADMAP.md` and is still labelled NOT DONE, but every one of its eleven archetypes and twelve language fills is a colour choice a designer has to make, and the answer changes the look of every screenshot in `.improve/artifacts/baseline/`. The cheap, non-subjective half of the same problem — a redundant non-colour cue for every one of those bands — is IMP-077 and should land first and unconditionally.

### IMP-137 — Keep tracked symlinks on the `--compare` history path

- **Status:** TODO
- **Category:** correctness    **Type:** bug-fix
- **Area / files:** `analyzer/history.py:533` (the comment `# no links... from an archive`), `analyzer/history.py:566-568` (`link_cache`), `analyzer/history.py` (`_extract`), discovered while implementing IMP-001
- **Intent:** `git archive` emits SYMLINK members, so the comment at `history.py:533` is false. `_extract` drops them, which silently drops every tracked symlink from `--compare` (`analyze_revision(repA)` returned 3 files where the disk walk returned 8). That makes IMP-001's new docstring promise — symlinks are "enumerated and drawn" — false on the compare path, and leaves `link_cache` inert.
- **Acceptance criteria:** 1. `_extract` keeps SYMLINK members as classified-but-unread entries, matching the disk walk. 2. The comment at `history.py:533` no longer claims an archive contains no links. 3. A test builds two revisions where the only difference is a tracked symlink and asserts both sides enumerate it. 4. The `--compare` file count for a repo with tracked symlinks equals the `build` file count.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_history.py' -q` plus a new test; `python3 zion.py build . --compare <rev> -o .improve/artifacts/imp137`
- **Effort:** S    **Risk:** low    **Depends on:** none
- **Priority score:** 12.5
- **Notes:** Discovered by the IMP-001 attempt-2 verifier. Pre-existing, safe, but IMP-001 edited the same function.

### IMP-138 — Re-check for a symlink between classification and payload emission

- **Status:** TODO
- **Category:** security    **Type:** improvement
- **Area / files:** `analyzer/walk.py` (`_classify`, `crosses_symlink`), `analyzer/emit.py` (`_floor_payload`), discovered while verifying IMP-001
- **Intent:** `_classify` decides at walk time but `_floor_payload` opens the path much later. A symlink swapped in between the two would be followed, reopening the exact hole IMP-001 closed. The window is small and requires a hostile or concurrently-writing working tree, so this is hardening rather than a live exploit.
- **Acceptance criteria:** 1. `_floor_payload` re-checks the path with `crosses_symlink` before opening it and emits an empty payload if the check now fails. 2. A test monkeypatches the classification result to simulate the swap and asserts no target bytes reach `f/*.src`. 3. The check costs no measurable build-time regression on this repository.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_walk.py' -q`; `python3 zion.py build . -o .improve/artifacts/imp138` timed before and after
- **Effort:** S    **Risk:** low    **Depends on:** IMP-001
- **Priority score:** 10
- **Notes:** Filed by the IMP-001 attempt-2 verifier as out of scope for that item.

### IMP-139 — Recover a Markdown tail hidden by a second stray fence opener

- **Status:** TODO
- **Category:** correctness    **Type:** bug-fix
- **Area / files:** `analyzer/parse/markup.py` (the abandoned-opener recovery), `CLAUDE.md` (the documented limitation), discovered while verifying IMP-033
- **Intent:** IMP-033's recovery abandons exactly one unterminated opener, because peeling until stable was quadratic and invented false `parse_error` counts. When a file contains **two or more** stray openers, everything below the second — headings, prose, `doc_lines` — is still discarded, so those buildings still under-report. This is the same defect class IMP-033 exists to remove, just narrower.
- **Acceptance criteria:** 1. A Markdown file with two unterminated fences reports every heading and a `logical_loc` that includes all non-fenced prose. 2. The recovery stays linear — the structural match-count bound already used by IMP-033's regression test still holds, and the per-doubling growth stays near 2x. 3. `parse_error` reports a true count for every case. 4. The documented limitation in `CLAUDE.md` is replaced by the real behaviour, and a test pins it.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` with a new two-opener fixture; the IMP-033 structural bound test must still pass
- **Effort:** M    **Risk:** med    **Depends on:** IMP-033
- **Priority score:** 12.5
- **Notes:** Filed by the IMP-033 attempt-2 verifier, which required it before marking IMP-033 done. Reproduced there: `## Later` and `### Deep` both lost, `floors=['T']` only.

### IMP-140 — Make the recovery size guard measure what it is named after

- **Status:** TODO
- **Category:** code-health    **Type:** bug-fix
- **Area / files:** `analyzer/parse/markup.py` (`MAX_RECOVERY_BYTES`, added by IMP-033), `CLAUDE.md:122`, discovered while verifying IMP-033
- **Intent:** `MAX_RECOVERY_BYTES` is named and documented as a byte limit, and the user-facing message says bytes, but it measures **characters**. A file of 400,104 characters (763,814 bytes) trips a limit documented as 400,000 bytes. Same class of defect as the invariant IMP-033 attempt 2 had to retract: code, doc and message disagree about a number. Safe direction — it truncates earlier than advertised — but wrong, and it will mislead whoever tunes it.
- **Acceptance criteria:** 1. The guard measures what its name, its docstring and the user-facing message all say it measures. 2. A test asserts the guard trips at the documented boundary for a multi-byte input, and does not trip just below it. 3. `CLAUDE.md` and the message agree with the implementation.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` with a new boundary test on a multi-byte file
- **Effort:** S    **Risk:** low    **Depends on:** IMP-033
- **Priority score:** 8
- **Notes:** Filed by the IMP-033 attempt-2 verifier.

### IMP-141 — Close the two mutation gaps in the disposal tests

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `tests/test_architecture.py` (`tests/test_architecture.py:970-1060`, added by IMP-061), `viewer/js/main.js:2568-2590`
- **Intent:** IMP-061's four source-level tests fail on 5 of the 7 mutations tried, but a verifier found two that stay green: one that **silently restores the exact leak** IMP-061 fixed, and one that produces 83 page errors per session while still passing. A regression test that cannot see the regression it was written for is worse than no test, because it reports confidence it has not earned.
- **Acceptance criteria:** 1. Each of the two surviving mutations fails at least one test in `tests/test_architecture.py`. 2. The tests assert the *relationship* between minting and freeing (every minted depth material is freed exactly once, on every disposal path), not merely that the strings `customDepthMaterial` and `dispose` appear near each other. 3. `python3 zion.py selftest --check` and `node tools/verify_city.mjs` stay green.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_architecture.py' -q`; re-run the full mutation battery and show 7/7
- **Effort:** S    **Risk:** low    **Depends on:** IMP-061
- **Priority score:** 10
- **Notes:** Filed by the IMP-061 verifier. The full mutation list is in `.improve/reports/verify-IMP-061.md`.

### IMP-142 — Cap the payload size in `getBuffer` before it is downloaded

- **Status:** TODO
- **Category:** security    **Type:** bug-fix
- **Area / files:** `viewer/js/loader.js` (`getBuffer`), discovered while verifying IMP-062
- **Intent:** IMP-062 bounded the *record count* in `strings.bin` but only **after** the payload was fetched. A city file that advertises a multi-gigabyte payload is still downloaded in full before the guard rejects it, so the memory-exhaustion hole is narrowed but not closed. The same applies to every other payload the boot path fetches.
- **Acceptance criteria:** 1. `getBuffer` refuses a payload whose declared `Content-Length` exceeds a defensible maximum, before any of it is read, and reports the same kind of named message the count guard produces. 2. The maximum is derived from something measurable, not asserted, and is documented with its derivation. 3. Every valid city build mode (`build`, `--single-file`, `--encrypt` + unlock) still loads. 4. A test pins the boundary from both sides and fails if the pre-fetch check is removed.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_architecture.py' -q`; a browser check that an oversized payload is refused without being read, with 0 console and 0 page errors
- **Effort:** S    **Risk:** low    **Depends on:** IMP-062
- **Priority score:** 12.5
- **Notes:** Disclosed and correctly scoped out by the IMP-062 verifier, which confirmed the item's own acceptance criteria were satisfied.

### IMP-143 — Assert the legend's rendered heading count in the node harness

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `tools/verify_city.mjs` (the `02-legend-rows` state), `viewer/js/main.js:629-641` (`groupLegendRows`), `tests/test_emit.py` (the 4 source-shape tests added by IMP-063)
- **Intent:** IMP-063 fixed 18 legend headings for 7 groups, but only **one of its four** Python tests actually goes red on the buggy code, because Python cannot execute JS. The regression proof lives only in a manual browser run. `tools/verify_city.mjs` already drives a real browser over 15 states and can host the assertion that actually bites, turning this class of viewer bug from unverifiable-by-CI into something the harness fails on.
- **Acceptance criteria:** 1. The `02-legend-rows` state asserts the rendered `.guide-group` heading count equals the number of distinct `group` values in `manifest.legend` (currently 7), and that the total entry count is unchanged. 2. Reverting `groupLegendRows` to the previous adjacency logic makes `tools/verify_city.mjs` exit non-zero with a clear message. 3. The check runs at both 1280x900 and 390x844. 4. `python3 zion.py selftest --check` and the full Python suite stay green.
- **Verification method:** `export PATH="/Users/pvrun/.nvm/versions/node/v24.21.0/bin:$PATH" && node tools/verify_city.mjs --city .improve/artifacts/demo-city --out .improve/artifacts/shots` must go red when the fix is reverted and green with it
- **Effort:** S    **Risk:** low    **Depends on:** IMP-063
- **Priority score:** 12
- **Notes:** Filed by the IMP-063 verifier, which found the Python tests too weak to catch the regression they were written for. Note this requires node, so CI wiring is a separate concern (see IMP-123).

### IMP-144 — Derive the documented counts and pointers instead of hardcoding them

- **Status:** TODO
- **Category:** documentation    **Type:** docs
- **Area / files:** `analyzer/parse/markup.py:64`, `docs/FEATURES.md` (28 off-by-one `README.md:NNN` pointers), `docs/FEATURES.md` (the `Where:` pointers for Z-244 and others), `viewer/js/main.js` (the 153/161/200 self-test counts)
- **Intent:** Hardcoded counts and line-number pointers rot silently. IMP-091's verifier found `README.md:1181` and `CLAUDE.md:37` claiming "458 tests across 20 modules" after the new test file made it 21, `analyzer/parse/markup.py:64` carrying a stale figure, and **28** off-by-one `README.md:NNN` pointers across `docs/`. IMP-033 left `docs/FEATURES.md`'s Z-244 `Where:` pointers ~50 lines stale for the same reason. Nothing catches any of this today.
- **Acceptance criteria:** 1. Every documented test count and module count in `README.md` and `CLAUDE.md` is either corrected or replaced by a test that derives it from the tree, so it cannot drift. 2. `docs/` `Where:` pointers are either refreshed or replaced by a symbol name that does not move when lines shift. 3. A test fails when a documented count stops matching what the suite actually runs. 4. `analyzer/parse/markup.py:64`'s stale figure is corrected. 5. `python3 zion.py selftest --check` stays green.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_docs.py' -q`; `python3 zion.py selftest --check`
- **Effort:** M    **Risk:** low    **Depends on:** none
- **Priority score:** 12
- **Notes:** Filed by the IMP-091 verifier. This is the recurring root cause behind at least four separate stale-count findings (IMP-033's Z-244 pointers, IMP-091's module count, IMP-120's stale demo images). Fixing the derivation once beats fixing each number.

### IMP-145 — Stop reporting `posixpath` and `ntpath` as third-party on Python 3.9

- **Status:** TODO
- **Category:** correctness    **Type:** bug-fix
- **Area / files:** `analyzer/deps.py` (the stdlib fallback path used on 3.9), discovered while verifying IMP-092
- **Intent:** On Python 3.9 the stdlib-detection fallback is used instead of `sys.stdlib_module_names` (3.10+). That fallback omits `posixpath` and `ntpath`, so **zion's own dependency report on this repository lists two standard-library modules as third-party packages**. The tool misreports itself, which undermines every dependency signal it shows a reader and would look like a real finding to anyone running `zion report` or `--fail-on deps` on their own repo.
- **Acceptance criteria:** 1. On a Python with no `sys.stdlib_module_names`, the fallback classifies `posixpath` and `ntpath` as standard library. 2. A test asserts these two names are never reported as third-party, on either code path. 3. Running `python3 zion.py report .` (or the dependency section of `stats`) on this repository reports no stdlib module as external. 4. No other module's classification changes.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_deeper.py' -q` or whichever file covers deps; `python3 zion.py report . -f json` grepped for `posixpath`/`ntpath`
- **Effort:** S    **Risk:** low    **Depends on:** none
- **Priority score:** 12
- **Notes:** Found by the IMP-092 verifier while checking whether the new prerequisites text was true.

### IMP-146 — Derive or gate the documented prose, not just the numbers

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `tests/test_docs.py` (the derivation tests added by IMP-092), `README.md` (the `## Install and requirements` section), `CLAUDE.md`
- **Intent:** IMP-092's tests derive every **number** (Python floor, subcommand list, CI pin, suite size, named paths), but the **prose** is ungated: a verifier's mutation battery showed that deleting the whole `-o` caveat, deleting the whole "never writes into the analyzed repo" guarantee, or inverting the node requirement all leave the suite green. The section makes strong promises; none is under test.
- **Acceptance criteria:** 1. Tests assert the presence of each substantive claim in the prerequisites section — the version floor, "no packages to install", node being dev-only, and the no-writes-into-the-analyzed-repo guarantee **with its `-o` exception**. 2. Removing or inverting any one of them fails a test. 3. `python3 zion.py selftest --check` stays green.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_docs.py' -q`, with the mutations re-run
- **Effort:** S    **Risk:** low    **Depends on:** IMP-092
- **Priority score:** 10
- **Notes:** Filed by the IMP-092 verifier: 9 of 17 prose mutations passed undetected. Numbers drift loudly; promises do not.

### IMP-147 — Make `_RE_PURE_VIRTUAL` in `brace.py` non-quadratic

- **Status:** TODO
- **Category:** security    **Type:** bug-fix
- **Area / files:** `analyzer/parse/brace.py:494` (`_RE_PURE_VIRTUAL`), found while implementing IMP-002
- **Intent:** The same ambiguous-quantifier shape IMP-002 fixed in `_RE_METHOD_FORM` is present in `_RE_PURE_VIRTUAL`, which is **not tracked anywhere** in the backlog. Measured at 4.0x growth per doubling and **7.5 s on a 136 KB input**, so a crafted file in an analyzed repository can stall the analyzer. Reported by the IMP-002 implementer rather than fixed there, because it was out of that item's scope.
- **Acceptance criteria:** 1. The pattern is made unambiguous, preserving every match it currently produces — proven by a differential run over this repository's sources plus exhaustive fuzz, with **zero** disagreements in both match span and captured group. 2. Growth is linear on adversarial input of increasing size, measured and reported. 3. A regression test fails against the old pattern, using a structural assertion plus a generous bounded-execution test. 4. `python3 zion.py selftest --check` and the full suite stay green.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_parsers.py' -q`; the differential script and growth table recorded in the report
- **Effort:** S    **Risk:** low    **Depends on:** none
- **Priority score:** 20
- **Notes:** Found by the IMP-002 implementer. Note that Python 3.9's `re` has **no** atomic groups or possessive quantifiers (both are 3.11+), so the fix must be structural rather than a regex-engine flag. `_RE_ABSTRACT_DECL` at `brace.py:490-492` is the same class and is already tracked as IMP-021.

### IMP-148 — Test the UTC stamp helper that labels a build-time date

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `analyzer/report.py` (`utc_stamp`, added while implementing IMP-005), `analyzer/report.py:879` (its call site), `analyzer/history.py:334` (a secondary sort key that is still a zone-formatted string)
- **Intent:** IMP-005 added `utc_stamp` to normalise the build-time label in the Markdown report to UTC, so a human-facing date no longer carries a machine-chosen offset. **It shipped with no unit test**, so a later edit could reintroduce a machine-dependent date in a human-facing report without any suite noticing — which is precisely the class of bug IMP-005 existed to remove. The same gap applies to `history.py:334`'s secondary sort key, still a zone-formatted string.
- **Acceptance criteria:** 1. A test asserts `utc_stamp` returns a UTC-labelled value for an offset-bearing, an offset-free and an unparseable input. 2. A test asserts the emitted Markdown report is byte-identical when analysed under two very different `TZ` values. 3. `history.py:334`'s secondary sort key is either made zone-independent or documented as order-stable-only, with a test.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_gitmeta.py' -q`; analyse the same repo under `TZ=UTC` and `TZ=Pacific/Kiritimati` and compare the Markdown report
- **Effort:** S    **Risk:** low    **Depends on:** IMP-005
- **Priority score:** 10
- **Notes:** Disclosed by the IMP-005 attempt-2 implementer.

### IMP-149 — Close two blind spots in the FLAG2 mirror test

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `tests/test_third_layer.py::Flag2MirrorTests` (added by IMP-006), `viewer/js/facets.js:345`, `analyzer/emit.py`
- **Intent:** IMP-006's mirror test catches 24 of 29 drift injections, but a review found two kinds of drift it still misses. **(a) Shadowing:** appending a new `FLAG2_*` entry consistently to `FLAG2_BITS` and `FLAG_ALIASES` while the viewer's own `FLAG_BITS` does not learn the bit — `facets.js:345` checks `FLAG_BITS` first, so the new bit is silently **unreachable** in the viewer while every test stays green. **(b) Non-integer:** a `FLAG2_` entry whose value is not an `int` is skipped rather than rejected, so a malformed bit slips through.
- **Acceptance criteria:** 1. The test fails when a `FLAG2_*` entry is added without the viewer mirror learning it. 2. The test fails when a `FLAG2_*` value is not an integer. 3. Both are proven by mutation: introduce each in a scratch tree copy and observe a failure. 4. No existing test is weakened.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_third_layer.py' -q` with the mutation battery re-run
- **Effort:** S    **Risk:** low    **Depends on:** IMP-006
- **Priority score:** 10
- **Notes:** Found by the IMP-006 verifier, left open by the IMP-006 corrective pass.

### IMP-150 — Assert every single-file module specifier, not a sample

- **Status:** TODO
- **Category:** testing    **Type:** test
- **Area / files:** `tests/test_emit.py::SingleFileContractTests` (added by IMP-008), `analyzer/emit.py` (`build_single_file`, module-specifier rewriting)
- **Intent:** IMP-008's criterion 2 sampled only **3 of 29** module specifiers. A drift in any of the other 26 is invisible — exactly the failure mode the item exists to prevent, just narrowed. The specifier map is a table; a table should be checked in full, not sampled.
- **Acceptance criteria:** 1. The test asserts every module specifier in the emitted single-file city, not a sample, including the exact target each one must resolve to. 2. Removing or renaming any one of the 29 specifiers fails the test. 3. A dropped key cannot pass. 4. `python3 zion.py selftest --check` and the full suite stay green, and a `--single-file` city's skeleton is unchanged.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_emit.py' -q`; drop each of the 29 specifiers in turn in a scratch tree copy and confirm a failure for each
- **Effort:** S    **Risk:** low    **Depends on:** IMP-008
- **Priority score:** 12
- **Notes:** Found by the IMP-008 verifier; sampling judged inadequate by the implementer too. A related residual: a truncation *inside* an already-balanced literal (a URL-shaped one) is still uncaught.

### IMP-151 — Surface why a building is low-confidence, not just that it is

- **Status:** TODO
- **Category:** observability    **Type:** improvement
- **Area / files:** `analyzer/metrics.py:704` vs `analyzer/emit.py:2336` (`parse_error` is never exported to `city.json`), `analyzer/parse/brace.py` (the `balanced` field), `viewer/js/` (`parseConfidence` → inspector/interior), `analyzer/report.py`
- **Intent:** IMP-009 taught the parser to flag unbalanced source, but a review measured that the flag **cannot reach the reader**: `parse_error` appears in **0 of 159** emitted buildings, `balanced` is read by nothing, and `report` ignores both. A reader therefore sees a "low confidence" badge that is **byte-identical** to the badge on a file whose floors were merely capped — so the fault is *ranked* but never *communicated*. Diagnosing a wrong analysis is currently impossible from the product.
- **Acceptance criteria:** 1. The emitted city carries enough information for a reader to tell *why* confidence is low — unbalanced braces, an unterminated Markdown fence, or a capped floor — without opening a file. 2. The inspector and the detail view render that reason. 3. `report` includes it too. 4. A test asserts a file with unbalanced braces and a file with a capped floor are **distinguishable** in the emitted output, not just both "low". 5. `city.json` stays plaintext-safe under `--encrypt`.
- **Verification method:** `python3 -m unittest discover -s tests -p 'test_emit.py' -q`; a browser check that the two cases read differently at 1280x900
- **Effort:** M    **Risk:** med    **Depends on:** IMP-009
- **Priority score:** 12
- **Notes:** Found by the IMP-009 verifier and deliberately left out of that item's scope.
