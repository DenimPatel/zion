# IMP-002 — Bound the quadratic `_RE_METHOD_FORM` method-shape pattern (attempt 2)

**STATUS: implemented, independently verified, corrected. Not committed, not pushed.**
`.improve/FEATURES.md` still reads `TODO` for this item (instructed not to edit it).

Attempt 2 is a **corrections-only** pass. The pattern text and all four test bodies are unchanged
from attempt 1; the call site moved down 17 lines without a character of its code changing. Attempt 2
touched comment and docstring lines in code, plus the rulebook in `.improve/REPO_PROFILE.md`, so
every behavioural result in §5 still stands as measured. What changed is four claims that were false
or overstated, plus one note that was missing:

| # | What was wrong | What attempt 2 does | Where |
|---|---|---|---|
| 1 | The shipped comment ended "Same language, **linear search**". The pattern is not linear: a modifier chain is still 4.0× per doubling. | Replaced with what actually changed (whitespace 4.0× → 2.0× per doubling, 2.59 s → 0.00067 s at 8k, measured to 512k), what is still quadratic and by how much (4.0×/doubling, 0.33 s at 8k), and the constant that got worse (1.29×, 2.07×). | `analyzer/parse/brace.py:50-75` |
| 2 | A **2.07× constant regression** on a `"public"×k` input was undisclosed; only the 1.29× half was reported. | Measured it myself (0.1258 s → 0.2600 s, 2.066×), put it in the code comment and in §6 here, and showed the ratio is flat in *k* — the signature of a constant factor, not a complexity change. | `brace.py:64-68`, §6 |
| 3 | The end-to-end test's headroom was claimed as **~1,500×**. Measured: **8.1×**. | The test now says 8× and says why, and points at the test that does carry the large margin. | `tests/test_parsers.py:614-664` |
| 4 | The prescribed `git archive HEAD \| tar -x` city comparison **cannot work** here, and was prescribed anyway. | Reproduced both ways it fails, verified a scratch **worktree** and a scratch **clone** instead, re-ran the comparison with them, and rewrote the recipe in the rulebook so the next person does not repeat the dead end. | `.improve/REPO_PROFILE.md` §5, §9 here |
| + | The pattern is **match-only by design** and nothing said so. | Added: one call site, `.match`, and under `.search()` the new pattern is 174×–347× slower than the old one. | `brace.py:70-75` |

---

## 1. Files changed

| File | Change |
|---|---|
| `analyzer/parse/brace.py:50-75` | The comment block above `_RE_METHOD_FORM`: 9 lines → 26. **The pattern itself is unchanged from attempt 1.** The single call site moved from `:556` to `:573` because of the comment growth and is otherwise untouched. |
| `tests/test_parsers.py:614-664` | Docstring corrections in two of the four new tests: the real headroom of each. **No test body changed.** |
| `.improve/REPO_PROFILE.md` §5 | New subsection "Pre-change city comparison — use a worktree or a clone, never `git archive`", replacing the dead recipe with a verified one. |
| `README.md:1257`, `README.md:1575`, `CLAUDE.md:37` | Suite size `533` → `537`, from attempt 1. Required: `tests/test_docs.py::DocumentedNumbersTests::test_the_documented_suite_size_is_the_suite` pins the number and fails without it. |
| `.improve/reports/impl-IMP-002.md` | This report. |

`git diff --stat` = 6 files, +186 / −5, not counting this report (untracked, as an uncommitted
report should be). No reformatting, nothing written into `vendor/`, `out/` or the analysed tree.

**Attempt 2 moved no building's height, by construction.** Python's logical line count is
`total − blank − comments − docstrings` (`analyzer/parse/python_ast.py:353`), so the 17 comment
lines and the 8 docstring lines it added are invisible to it: `analyzer/parse/brace.py` measures
`logical_loc` **371 → 372** both before and after this pass — the `+1` is attempt 1's one net code
line — while the file grew 1,576 bytes. Height is logical source lines, never bytes.

---

## 2. The ambiguity (unchanged from attempt 1)

The old pattern, verbatim from `b38c54a:analyzer/parse/brace.py:51-56`:

```python
r"^\s*(?:(?:public|private|…|extern|\s)+)"      # (a) leading whitespace
r"[A-Za-z_][\w:<>,\[\]\.\?\*\s&]*?\s+([A-Za-z_]\w*)\s*\("   # (b) type, (c) separator
```

`\s` was reachable from **three** quantifiers on the same line: `^\s*` (a), the `|\s` branch inside
the modifier group's `+` (a), and the `\s` **inside the type character class** (b), which is then
followed by the `\s+` separator (c). Three consumers of one character is the textbook
nested-quantifier shape, and a run of *n* spaces has Θ(n²) valid partitions that the engine walks
because the continuation fails.

### Why not an atomic group or a possessive quantifier

Re-measured on this interpreter (CPython 3.9.6, `re.__version__` 2.2.1):

```
>>> re.compile(r"(?>a)")        re.error: unknown extension ?> at position 1
>>> re.compile(r"a*+")          re.error: multiple repeat at position 2
>>> re.compile(r"a++")          re.error: multiple repeat at position 2
>>> re.compile(r"(?|(a)|b)")     re.error: unknown extension ?| at position 1
>>> re.compile(r"a{2,3}+")      re.error: multiple repeat at position 6
```

Atomic grouping `((?>…))` and possessive quantifiers (`*+`, `++`, `?+`, `{m,n}+`) are documented as
Python 3.11 additions in *What's New In Python 3.11* → `re`, and REPO_PROFILE §6 pins this repo to
3.9. So the fix had to be structural, which is also the only option that could remove the *second*
quadratic. The 3.11+ side is documented, not executed: no 3.10–3.14 interpreter exists on this
machine.

---

## 3. The fix (unchanged from attempt 1)

```python
_RE_METHOD_FORM = re.compile(
    r"(?:(?:public|private|…|extern|\s)+)"                  # was: ^\s*(?:(?:…|\s)+)
    r"[A-Za-z_][\w:<>,\[\]\.\?\*&]*(?:\s+[\w:<>,\[\]\.\?\*&]+)*?"
    r"\s+([A-Za-z_]\w*)\s*\("                               # \s dropped from the class
)
```

**(i) The prefix.** `^\s*` is deleted; the `+` group is anchored at 0 and is the only consumer of
whitespace in the prefix. Its tokens are a keyword literal or one whitespace character — disjoint on
their first byte — so the tokenisation of a prefix is unique and there is nothing to give back
into. This removes quadratic (a).

**(ii) The shape** is now `type (whitespace type)* whitespace NAME (`, with `\s` deleted from the
type class. Every iteration of `(?:\s+TYPE+)*?` must consume ≥1 whitespace *and* ≥1 non-whitespace
character, so the split between "type tokens" and "the separator" is forced. This removes quadratic
(b)+(c) and satisfies acceptance criterion 1 literally: **no `[...]` in the pattern contains `\s`
at all**. `\s` survives only as the `|` branch of the modifier alternation and as two explicit
separators.

The group stayed `(?:…)+` on purpose: a `*` would let the shape start at offset 0 and silently
*add* matches (`int main(int argc)` would become a floor where it is not one today).

### Rejected candidates, with evidence

`.improve/artifacts/imp002_diff.py` ran four candidates over the whole corpus plus 299,457 fuzz
cases. Zero disagreements was not enough — two zero-disagreement candidates were still rejected on
time:

| Candidate | Disagreements | Why rejected |
|---|---|---|
| `^\s*(?:(?:MOD)\s+)+` + old shape | **4,402** | the group now needs ≥1 *keyword*, so the old "group satisfied by whitespace alone" path is gone; loses 4,402 corpus lines |
| `(?:\s\|(?:MOD)\s+)+` + old shape | 3 | rejects `publicstatic void glued()` — glued keywords |
| `(?:\s\|(?:MOD)\s*)+` + old shape | **0** | **catastrophic**: 1.09 s at 140 chars on a modifier chain, over 8 s at 280 |
| **shipped** | **0** | — |

---

## 4. Rejected: an "obvious" cheaper alternative

Bounded the type class instead (`[^\n]{0,200}`), which acceptance criterion 1 also allows. Not
taken: it caps matching rather than making it unambiguous, it invents a line-length limit the parser
does not otherwise have, and it keeps the give-back that makes the `search` regression in §7
possible. The structural fix is also the one that removes both quadratics.

---

## 5. Differential — behaviour is preserved

Unchanged by attempt 2 and not re-run for it, because no code line changed. Attempt 1 measured
**0 disagreements** over 132 corpus files / 177,075 lines / 299,457 fuzz cases / 89 hand-written
strings, comparing the full match **and** `group(1)`. The verifier re-derived it independently with
its own harness over a larger corpus — **150 files / 185,175 lines, 299,457 + 355,141 exhaustive +
60,000 randomized + 114 adversarial = 655,585 cases, 0 disagreements on match span and `group(1)`**
— plus a 99-pair `parse_text` differential over all nine `METHOD_FORM_LANGS` × 11 sources.

**Why zero is credible rather than lucky.** The prefix rewrite is language-preserving *by
construction*: old = `^\s*` then ≥1 tokens of `{keyword, single whitespace}`. The set of positions
the group can end at — and so the set of positions the shape can start at — is `{1 … len(line)}`
under both spellings, because a single-whitespace token can end anywhere. The shape rewrite is
language-preserving because `T` is disjoint from `\s`, so every string the new shape matches is a
string over the old class `T ∪ {ws}` ending in a whitespace run, which the old lazy class could
reach with the same name and the same span.

**One caveat, unchanged.** The repo has **zero** files in `METHOD_FORM_LANGS`, so the corpus proves
the rewrite did not disturb a path production does not take. The evidence that matters for the
languages that do reach it is the exhaustive fuzz and the hand-written set.

---

## 6. Growth, re-measured by me this pass

`.match` — the production call. OLD pattern transcribed from `b38c54a`; per-call timings by
repetition (fast shapes) or single call (slow shapes); a 30 s `SIGALRM` cap armed on every
measurement and **nothing was capped**. One machine, CPython 3.9.6.

**The targeted shape — whitespace. This is what the fix removed.**

| chars | OLD s | × | NEW s | × |
|---:|---:|---:|---:|---:|
| 1,000 | 0.04065 | — | 0.00008 | — |
| 2,000 | 0.16198 | 3.98× | 0.00017 | 2.03× |
| 4,000 | 0.65016 | 4.01× | 0.00033 | 1.98× |
| 8,000 | **2.59078** | 3.98× | **0.00067** | 2.02× |

**3,866× at 8,000 characters**, and the old shape's clean 4.0× per doubling reproduces to two
digits. NEW continued to scale, which is what "the ambiguity is gone" actually means:

| chars | 16,000 | 32,000 | 64,000 | 128,000 | 256,000 | **512,000** |
|---|---:|---:|---:|---:|---:|---:|
| NEW s | 0.00139 | 0.00283 | 0.00721 | 0.01401 | 0.03012 | **0.05895** |
| × | — | 2.04× | 2.55× | 1.94× | 2.15× | **1.96×** |

**The shape the fix did *not* remove — the modifier chain.** A line of `public ` with nothing after
it. Both patterns are quadratic here and both stay so:

| chars | `"public "`×k OLD | × | `"public "`×k NEW | × | NEW/OLD |
|---:|---:|---:|---:|---:|---:|
| 994 | 0.0044 | — | 0.0050 | — | 1.13× |
| 1,995 | 0.0160 | 3.65× | 0.0207 | 4.17× | **1.29×** |
| 3,997 | 0.0646 | 4.03× | 0.0826 | 3.99× | **1.28×** |
| 7,994 | **0.2562** | 3.96× | **0.3312** | 4.01× | **1.29×** |

And without whitespace between the keywords — **the undisclosed half, now measured and disclosed**:

| chars | `"public"`×k OLD | × | `"public"`×k NEW | × | NEW/OLD |
|---:|---:|---:|---:|---:|---:|
| 996 | 0.0020 | — | 0.0041 | — | 2.12× |
| 1,998 | 0.0083 | 4.26× | 0.0164 | 3.97× | 1.97× |
| 3,996 | 0.0313 | 3.75× | 0.0660 | 4.02× | 2.11× |
| 7,998 | **0.1255** | 4.01× | **0.2608** | 3.95× | **2.08×** |

Repeated single-call runs at 7,998 characters: OLD 0.1258 s, NEW 0.2600 s → **2.066×**.

### Is the 2.07× a constant-factor trade, and is it worth it?

**It is a constant factor, and the ratio is the evidence.** Both patterns run at 4.0× per doubling
on this shape — OLD 4.01× at the top step, NEW 3.95× — and NEW/OLD is flat in *k* across four
sizes (2.12×, 1.97×, 2.11×, 2.08×). A flat ratio on a shape whose growth is identical in both is
what a constant factor looks like; a complexity change would not stay flat.

**It is worth it, and here is the whole trade in one line:** on the whitespace shape that ordinary
minified/generated input actually produces, the new pattern is **3,866× faster**; on a modifier
chain — a line containing nothing but the keyword `public`, repeated — it is 1.29×–2.07× slower,
in the same complexity class as before, at 0.33 s per 8,000-character line. The keyword chain is
the narrower case (it needs a keyword-dense line, not an indent), and closing it needs `(?>…)` or a
possessive quantifier, which Python 3.9 does not have. Keeping the structural fix and paying 2× on
the narrow case is the right side of that trade; the alternative — reintroducing an ambiguous class
to recover a constant — is what produced the 3,866× in the first place.

**What this does not claim.** The DoS class is **narrowed, not closed**: 4,000 keyword characters
still cost 0.33 s where the targeted whitespace shape now costs 0.0007 s, so a ~1,000-line crafted
Java file of keyword chains would still stall a build. That is out of scope for this item and is
already tracked (verify-IMP-002 §13.5; the loop's backlog carries IMP-021 and IMP-147).

---

## 7. The `search` regression — disclosed, and why the comment now says MATCH ONLY

Re-measured, because the comment now cites numbers. `"public "×k`, same box:

| chars | OLD `.search` | NEW `.search` | NEW/OLD | OLD `.match` | NEW `.match` |
|---:|---:|---:|---:|---:|---:|
| 1,400 | 0.00797 | 1.38769 | **174×** | 0.00821 | 0.01071 |
| 1,995 | 0.01672 | 3.96449 | **237×** | 0.01721 | 0.02167 |
| 2,800 | 0.03167 | 10.97576 | **347×** | 0.03413 | 0.04196 |

**The cause is the `^`, not the give-back** (attempt 1 attributed it to the latter). CPython's
`SRE_SEARCH` short-circuits a `^`-anchored non-multiline pattern to offset 0. Deleting `^\s*` — which
is what made the structural fix possible — makes `search` retry at every offset instead.

**It is unreachable today.** `grep -rn -E '_RE_METHOD_FORM' analyzer tests zion.py` returns the
definition (`brace.py:76`), the language set, and exactly one use — `brace.py:573`,
`match = _RE_METHOD_FORM.match(raw)`, inside the `language in METHOD_FORM_LANGS` guard. The two test
references also call `.match`. So the judgement stands: 174×–347× on a path with no callers is not
a live risk, and the pattern is a net 3,866× win on the path that is live. **But it is now recorded
in the code** (`brace.py:70-75`), because the next person to point this pattern at a whole file
inherits it and nothing else would warn them.

---

## 8. The regression test, and its corrected headroom claim

`tests/test_parsers.py:562-664`, `MethodFormBacktrackingTests`, 4 tests. Bodies unchanged by
attempt 2.

| test | kind | guard |
|---|---|---|
| `test_no_character_class_absorbs_whitespace` | **structural** | A small scanner walks the pattern source and collects each `[...]`; asserts none contains `\s`, and that ≥3 classes remain so an emptied-out pattern cannot pass. |
| `test_the_pattern_walks_a_whitespace_run_once` | bounded execution | 16,000 spaces through `.match` under a 5 s limit. |
| `test_two_hundred_wide_java_lines_stay_fast` | bounded execution | 200 lines × 4,000 chars through `parse_text` under a 5 s limit. |
| `test_a_wide_line_still_finds_its_floor` | capability | The rewrite still finds `compute` on a wide line. |

### Correction 3, with the measurement behind it

Attempt 1 claimed both limits had "~1,500× headroom … so they are not a flake risk". **Wrong for
the end-to-end test.** Measured on the current tree, best of 3:

| quantity | seconds |
|---|---:|
| `parse_text("Wide.java", 200 × 4,000)` with the shipped pattern | 0.6138 |
| the same call with the pattern replaced by `(?!)` (matches nothing) | 0.5433 |
| **regex-attributable** | **0.0704** |

So the end-to-end test's real margin is `5.0 / 0.6138` = **8.1×**, not ~1,500×: 0.543 s of its
0.61 s is the strip/mask pipeline, not the regex. A machine ~8× slower fails that test whatever the
pattern does. The pattern-level test is the one with the large margin — 16,000 spaces measure
**0.001407 s**, so `LIMIT` is **3,554×** its real cost, and nothing but the regex is inside its
timed region.

Both docstrings now say which is which, instead of implying a margin neither has. The test is still
solidly non-vacuous, and that was measured — by attempt 1 and again independently by the verifier,
not by me today, since it needs the OLD pattern injected and ~2.5 minutes: `Ran 4 tests … 3 failed,
1 passed`, with `10.407 not less than 5.0` and `130.58 not less than 5.0` (verify-IMP-002 §7:
`10.555` and `130.825`). The fourth passes on both on purpose, because it exists so the fix cannot
be "make the pattern stop matching".

### The AC2 input deviation, unchanged

FEATURES.md AC2 says "200 lines whose every line is 4,000 spaces". **That input never reaches the
pattern**: `parse_brace` does `if not raw.strip(): continue` before consulting it, so a
whitespace-only file is fast on the *old* pattern too (0.367 s — measured by the verifier,
verify-IMP-002 §7; attempt 1 hit the same wall, its first draft of this test passed against the old
pattern in 1.0 s and was worthless). The test uses `" " * 3999 + "}"` per line instead — same 4,000
characters, same 200 lines, but not blank, so it is parsed.

The OLD-pattern costs on that input are attempt 1's and the verifier's, **not re-measured this
pass** (each run is ~2.5 minutes and attempt 2 changed no code line, so re-running it would measure
the same code twice): **130.58 s** (attempt 1 §5, run to completion rather than extrapolated) and
**130.82 s** (verify-IMP-002 §7) against a 30 s claim in AC2 — both confirm it. With the shipped
pattern **0.61 s** (< 2 s), which I did measure today. The pattern-level test keeps AC2's literal
whitespace-only shape (16,000 spaces; OLD 10.41 s / 10.56 s by attempt 1 and the verifier) so the
shape stays pinned.

---

## 9. Verification recipe — the prescribed one is a dead end, and this one works

### 9.1 Why `git archive HEAD | tar -x` cannot work here

An archive carries **no `.git`**, and the analyzer enumerates **git-tracked** files
(`analyzer/walk.py:171-182`, `git ls-files --cached --others --exclude-standard`). So what gets
built depends on where the extract lands. **Both outcomes measured:**

| where the extract sits | `git ls-files` returns | what `zion` builds |
|---|---|---|
| inside this repo's gitignored `.improve/artifacts/` (the recipe's own default) | **0 bytes** — the enclosing repo's exclude covers the path | **0 buildings in 0 districts** |
| `/tmp`-style scratch, no enclosing repository | fails, so the walker falls back to a disk walk | 139 files, but **no history**: `summary.json` `head: ""`, `headTs: 0.0` |

Neither is the pre-change city of this repository, so a `diff -rq` against one compares a real city
with a wrong one. IMP-061 hit this and worked around it by hand-copying a `.git`; IMP-002 attempt 1
did the same and the verifier could not reproduce it. Two items, one dead end — time to put a
working recipe where the next person will hit it.

### 9.2 The recipe that works — verified, both variants

```bash
S=<scratch dir outside the repo>
git worktree add --detach "$S/pre" b38c54a          # 0.35 s, shares the object store
#   or: git clone -q --local --no-hardlinks . "$S/pre" && git -C "$S/pre" checkout --detach b38c54a
cp <untracked files the walk will pick up> "$S/pre/<same relative paths>"
python3 "$S/pre/zion.py" build "$S/pre" -o "$S/pre-city"
git worktree remove "$S/pre"
```

Verified: straight after creation the worktree is clean (`git status --porcelain` empty,
`HEAD = b38c54a`, `ls-files` = 144), the clone agrees, and **both build 146 buildings in 21
districts**. The two
pre-change cities are byte-identical to each other except `summary.json`, `census.json`,
`city.json` and `strings.bin` — and `strings.bin` differs only because the two scratch trees have
different folder names, which is itself an interned string (`analyzer/emit.py:2037`). `git status`
in the live repo was unchanged after both builds: the analyzer wrote only to `-o`, outside both
trees.

This is now in `.improve/REPO_PROFILE.md` §5, which is where a verify step should live. The two
traps that make even the working recipe produce a false diff are recorded there too: `--others`
picks up untracked non-ignored files (so a freshly written report moves the building count 144 → 146
and renumbers every `f/<id>.json`), and `f/<id>.json` stores **interned string indices**, so one new
name in `strings.bin` rewrites nearly every payload.

### 9.3 The city comparison, re-run with that recipe

`$S/pre` at `b38c54a` built with its own `zion.py`; the live tree built with the prescribed
`python3 zion.py build . -o .improve/artifacts/verify-imp002`. Both untracked reports copied into
the pre tree so both sides hold the same 146 files.

| | pre (`b38c54a`) | current |
|---|---:|---:|
| buildings / districts | 146 / 21 | 146 / 21 |
| path set | — | **identical** |
| building-id → path map | — | **identical** |
| payloads identical, interned fields resolved | — | **142 of 146** |
| payloads differing | — | **4**: `analyzer/parse/brace.py`, `tests/test_parsers.py`, `.improve/FEATURES.md`, `.improve/REPO_PROFILE.md` |

The 4 are exactly the files this item's tree has edited, and each is accounted for:

- **`analyzer/parse/brace.py`** — **13 floors before, 13 after**, identical names, kinds, docs,
  `depth`, complexity, churn and `srcLength`. Only `line`/`endLine`/`srcOffset` moved, by the
  comment lines added above them. `logical_loc` 371 → 372 (attempt 1's one net code line; the 17
  comment lines this pass added do not count). Nothing gained, nothing lost.
- **`tests/test_parsers.py`** — 77 → 83 floors: `MethodFormBacktrackingTests`, `_bracket_bodies` and
  the 4 test methods. `logical_loc` 848 → 894.
- **`.improve/REPO_PROFILE.md`** — 14 → 15 floors: the new "Pre-change city comparison" heading from
  §9.2. `logical_loc` 158 → 188, i.e. the 30 lines of runbook this pass adds.
- **`.improve/FEATURES.md`** — 134 → 135 headings: the appended `IMP-147` block, which is the
  orchestrator's edit, not this item's. `logical_loc` 1532 → 1542.

Everything architectural is untouched: `imports.json`, `bridges.json` and `ext.bin` are
**byte-identical**. `strings.bin` gained **13 entries** (4,904 → 4,917 in the run quoted here; the
absolute size also moves with this report's own length, it being one of the 146 files).
`summary.json` differs in 7 leaves — the four files' `logical_loc`, `generated`, the salted `root` path hash and `totals.loc`;
`census.json` in 3 (the same, minus the per-file rows). `city.json` and `index.json` differ in
derived coordinates and rows, because three buildings changed logical height and layout is a
function of the city's extent — the same effect IMP-061 measured for a 7-line change.

**Noise floor, measured so the byte differences above mean something.** Two builds of the *same*
tree: **146 of 146 payloads byte-identical**, `strings.bin` and `index.json` byte-identical, and
only `summary.json`, `census.json` and `city.json` differing (timestamps and stage timings). So the
emitter is deterministic and every byte difference in the pre/post comparison comes from the string
table, not from run-to-run noise.

**Note on the byte level:** only 2 of 146 payloads are byte-identical on disk even though 142 are
semantically identical, because 13 new strings shift every later index. That is the interning, not a
behavioural change, and it is why the comparison above resolves `path`/`language` and each floor's
`name`/`doc` (`analyzer/emit.py:2644`, `2645`, `2700`, `2702`) before comparing. A `diff -rq` count
without that step is meaningless in this repo.

### 9.4 What I did not do

I did not rewrite the historical reports of other items that also used `git archive`
(`impl-IMP-001.md:183`, `verify-IMP-032.md:10`, `verify-IMP-033.md:11`). Those are records of what
was actually run, and rewriting them would falsify them; where an item's own report already flags
the dead end (`impl-IMP-032.md:144`, `impl-IMP-061.md` §8) it stays correct.

---

## 10. Out of scope, untouched

- **The keyword-chain DoS is narrowed, not closed** (§6) — already tracked; not this item's job to
  fix, and fixing it needs a 3.11 feature.
- **`_RE_PURE_VIRTUAL` at `brace.py:511`** — already filed as **IMP-147**. Measured by the verifier
  at 4.0× per doubling and 7.5 s on 136 KB; left alone, as filed.

---

## 11. Discipline and hard rules

| rule | verdict |
|---|---|
| stdlib only | **PASS** — attempt 2 adds no import of any kind; my measurement harness lives in scratch, not the repo |
| Python 3.9 must keep working | **PASS** — everything ran on CPython 3.9.6; attempt 2 adds no runtime syntax |
| `from __future__ import annotations` | **PASS** — no new module; the two scratch scripts carry it |
| height is logical source lines, never bytes | **PASS** — +1,576 bytes on `brace.py` and +8 docstring lines on the test moved **no** building's height (§1) |
| analyzer never writes into the analysed repo | **PASS** — every build used `-o` outside the tree; `git status --porcelain` unchanged after all of them |
| no public output-format change | **PASS** — `analyzer/emit.py`, the schema, `INDEX_COLUMNS`, `FLAG_*`, `SIGNALS` untouched; `imports.json`/`bridges.json`/`ext.bin` byte-identical |
| no mass reformatting | **PASS** — attempt 2's diff is comment and docstring lines only |
| no TODO/debug leftovers | **PASS** — 0 `TODO`/`FIXME`/`XXX`/`HACK`/`print(`/`pdb` added. The word "keyword" appears in a comment; it is not a marker. |

---

## 12. Everything run

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` | **Ran 69 … OK**, 2.1 s |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 537 … OK**, 130.4 s, exit 0 — baseline 533 held (attempt 1 measured it), +4 |
| `python3 zion.py selftest --check` | **exit 0** |
| `python3 zion.py build . -o .improve/artifacts/verify-imp002` | exit 0 — **146 buildings / 21 districts**, 5.9 s |
| second build of the same tree, for the §9.3 noise floor | 146/146 payloads byte-identical; only `summary`/`census`/`city` differ |
| measurement harness (scratch, `/var/folders/…/T/kilo/imp002c/measure.py`) | §6 tables; 30 s cap, nothing capped |
| headroom harness (`headroom.py`) | §8 tables |
| `git worktree add --detach` + build | 146 buildings / 21 districts, clean worktree |
| `git clone --local --no-hardlinks` + build | 146 buildings / 21 districts; identical to the worktree city but for 4 files |

Python 3.9.6 (`/usr/bin/python3`).

---

## 13. Uncertain / caveats

1. **One machine, one interpreter.** Every timing here is CPython 3.9.6 on one box. The growth
   ratios (4.0× vs 2.0× vs the flat 2.07×) are far outside timing noise; the absolute constants are
   not portable, and the 8.1× end-to-end margin is a property of *this* machine's strip/mask
   pipeline, not a universal one.
2. **The 3.11+ side is documented, not executed.** No 3.10–3.14 interpreter exists on this machine,
   so "atomic groups are 3.11+" rests on the language documentation, confirmed here only by
   `re.error` on 3.9.
3. **The keyword chain is still a DoS.** 0.33 s per 8,000-character line, Θ(n²). Whether the
   backlog files that specific shape is not something I can settle from here: IMP-021 covers
   `_RE_ABSTRACT_DECL` and IMP-147 covers `_RE_PURE_VIRTUAL`, and neither names the
   `_RE_METHOD_FORM` keyword chain, though verify-IMP-002 §13.5 asks for it to be tracked. I did not
   file anything, and I did not fix it — out of scope.
4. **The 2.07× is a judgement call.** I think a flat 2× on a keyword-only line against 3,866× on
   whitespace is clearly worth it (§6). Someone who expects crafted keyword-chain files to be common
   could reasonably weigh it differently.
5. **`_bracket_bodies` is a hand-rolled scanner over a regex source.** It handles escapes, `[^…]` and
   a leading literal `]` — everything this pattern uses — but it is not a general regex parser. A
   nested class would mis-scan it. Unchanged by attempt 2.
6. **README/CLAUDE were edited** even though they are outside IMP-002's stated area (attempt 1).
   The suite is red otherwise. If a sibling item edits those same three lines, that is the conflict
   point.
7. **The city diff cannot be zero** for any edit to a file in this repository, because the repository
   analyses itself. The meaningful statement is §9.3: 142 of 146 payloads are semantically identical
   and the 4 that are not are the 4 files this tree has edited.
8. **One caveat on my own §9.3 numbers:** the comparison was run with this report already written and
   copied into the pre tree, so the report itself is one of the 142 identical payloads — but it is
   also one of the 146 analysed files, so its own `logical_loc` moves with these words. The stable
   claims are the building/district counts, the 142-of-146 payload identity, which 4 files differ and
   the per-file `logical_loc` figures; `totals.loc` in particular moves with this file's length.