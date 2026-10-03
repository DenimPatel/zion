# verify-IMP-002 — independent review of "Bound the quadratic `_RE_METHOD_FORM` method-shape pattern"

Reviewer: independent verifier (did not write the change).
Diff base: `b38c54a`. Interpreter: CPython 3.9.6 (macOS, single machine, all timings one box).
Authoritative spec: `git show b38c54a:.improve/FEATURES.md` → `### IMP-002`.
Rulebook: `.improve/REPO_PROFILE.md`. Implementer report: `.improve/reports/impl-IMP-002.md`.

**VERDICT: PASS.** All three acceptance criteria are met. Every load-bearing measurement in the
implementer's report reproduced (one figure is understated — finding 2; one comment in the shipped
code is inaccurate — finding 1). Five non-blocking findings, none of which reopens an AC.

---

## 1. Criteria audit, one by one

| # | Criterion (verbatim intent from the spec) | Verdict | Evidence |
|---|---|---|---|
| AC1 | `_RE_METHOD_FORM` no longer contains an unbounded quantifier over a character class that includes `\s` (either the modifier prefix and return-type/name shape are matched in two passes, or the middle class is bounded to `[^\n]{0,200}`) | **MET** | `analyzer/parse/brace.py:59-65`. The four classes in the shipped pattern are `[A-Za-z_]` (×2) and `[\w:<>,\[\]\.\?\*&]` (×2); `\w` is `[a-zA-Z0-9_]` and excludes `\s`. **No `[...]` in the pattern contains `\s` at all.** `\s` survives only as the standalone `\|` branch of the modifier alternation (`brace.py:62`) and as the two explicit separators `\s+` (`brace.py:63,64`) — never inside a quantified class. The spec's parenthetical offered two *ways*; the implementer used a third (structural disjointness) that satisfies the normative clause without needing a bound. |
| AC2 | A new `tests/test_parsers.py` test parses a synthetic 200-line Java file whose every line is 4,000 spaces and completes in under 2 seconds on the same machine where the pre-change pattern takes more than 30 seconds | **MET, with a documented and verified input deviation** | `tests/test_parsers.py:562-655`. The literal AC2 input never reaches the pattern: `brace.py:537` is `if not raw.strip(): continue`. Measured with the **OLD** pattern injected: 200 lines × 4,000 literal spaces = **0.367 s** — provably vacuous, so the AC as literally written cannot fail on the old code. The substitute `" " * 3999 + "}"` (`test_parsers.py:640`) is 4,000 chars, is not blank, and with the OLD pattern costs **129.62 s** (> 30 s ✓) against **0.62 s** with the shipped pattern (< 2 s ✓). Both halves of the AC's substantive requirement hold. See finding 3 for the test's threshold deviation (5.0 s limit, not 2 s). |
| AC3 | Existing floor extraction for java, cpp, csharp, kotlin, dart, groovy and scala still finds the same floors (existing `tests/test_parsers.py` unchanged and green) | **MET** | `git diff` shows the test change is a **pure insertion** of one new class at line 562 — no existing test method touched. `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` → **Ran 69 … OK** (base file has 65 `def test_`, current 69). Beyond the suite: (a) a `parse_text` floor differential over all nine `METHOD_FORM_LANGS` × 11 sources = **99 (language, sample) pairs, 0 disagreements** on `(name, kind, line, end_line, loc, depth)`; (b) the city comparison in §7 shows **141 of 144 building payloads byte-identical** after resolving interned indices, and `analyzer/parse/brace.py`'s 13 floors are identical in name/kind/loc/complexity/doc/srcLength with only `line`/`endLine`/`srcOffset` shifted +9. |

Intent check — the ReDoS stall is genuinely closed at the level a user sees: `analyze()` on a
one-file repository whose only file is 200 × 4,000 whitespace+`}` characters: **OLD 130.11 s →
NEW 0.64 s (203×)**; full `python3 zion.py build` of that repository: **0.71 s total**.

---

## 2. The 3.11 claim — CONFIRMED

The implementer's reason for the structural fix is correct, so the rationale does not collapse.

On this interpreter (CPython 3.9.6, `re.__version__` 2.2.1):

```
>>> re.compile(r"(?>a)")     re.error: unknown extension ?> at position 1
>>> re.compile(r"a*+")       re.error: multiple repeat at position 2
>>> re.compile(r"a++")       re.error: multiple repeat at position 2
>>> re.compile(r"(?|(a)|b)")  re.error: unknown extension ?| at position 1
```

And the documented availability, from the official *What's New In Python 3.11* → `re`:

> "Atomic grouping `((?>...))` and possessive quantifiers (`*+`, `++`, `?+`, `{m,n}+`) are now
> supported in regular expressions. (Contributed by Jeffrey C. Jacobs and Serhiy Storchaka in
> bpo-433030.)"

So atomic groups and possessive quantifiers are 3.11+ features and are genuinely unavailable to
this repo, which REPO_PROFILE §6 pins to 3.9 (CI pins 3.12). **No 3.11+ interpreter exists on this
machine** (`python3.10`–`python3.14`, `/usr/local/bin`, `/opt/homebrew`, pyenv, conda and `uv` all
absent), so the 3.11+ side is verified from the language documentation rather than executed. The
implementer's decision — a structural rewrite that also removes the *second* quadratic, rather than
an engine flag that would have fixed only one — is the right call and is confirmed correct here.

---

## 3. Is the NEW pattern genuinely unambiguous? (and does anything still blow up?)

Shipped pattern (`analyzer/parse/brace.py:59-65`), with `T` = `[\w:<>,\[\]\.\?\*&]`:

```
(?:(?:public|…|extern|\s)+)  [A-Za-z_]T*  (?:\s+T+)*?  \s+  ([A-Za-z_]\w*)  \s* \(
```

**Structural reasoning, construct by construct.**

1. *Modifier prefix `(?:MOD|\s)+`.* The tokens are (a) a keyword literal or (b) exactly one
   whitespace character. No keyword is a prefix of another keyword, and a keyword's first byte is a
   letter, disjoint from `\s`. So the tokenisation of any prefix is **unique** — there is nothing to
   give back into a second consumer. The removed `^\s*` was the second consumer, and deleting it is
   what removes quadratic source (a).
2. *Type head `[A-Za-z_]T*`.* `T` excludes `\s`, so this cannot eat into a whitespace run.
3. *Type continuation `(?:\s+T+)*?`.* Every iteration must consume ≥1 whitespace **and** ≥1
   non-whitespace character, and those two classes are disjoint, so an iteration cannot be re-split
   internally. This removes quadratic source (b)+(c): the old lazy class could end *inside* a run and
   `\s+` re-took the remainder, for every one of the n interior positions.
4. *Separator `\s+`, name `([A-Za-z_]\w*)`, tail `\s*\(`.* `\w*` can give back one character at a
   time, but each give-back costs O(1) and the number of give-backs is bounded by the current word
   length. No run is shared by two quantifiers.
5. *The group end position.* The prefix group may end at any token boundary, so the shape is
   attempted from O(n) positions. That alone is linear **provided each attempt is O(1)-amortised**.

**Adversarial results** (29 shapes × 1k/2k/4k/8k, then the linear ones at 16k→512k;
`re.match` — the production call; per-call timings by repetition; 25–30 s `SIGALRM` cap):

| shape | OLD ratios | NEW ratios | NEW at 8k |
|---|---|---|---|
| `" "*n` (ws run) | 4.0 / 4.0 / 4.1× | 1.9 / 1.8 / 1.9× | 0.00074 s |
| `" "*(n-1)+"}"` | 4.0 / 4.0 / 4.1× | 1.8 / 1.9 / 2.0× | 0.00075 s |
| tab run + `}` | 4.0 / 4.0 / 4.0× | 1.9 / 1.9 / 2.0× | 0.00076 s |
| mixed `" \t"` run + `}` | 3.5 / 4.0 / 4.0× | 1.9 / 1.9 / 2.0× | 0.00074 s |
| `" "*k + "x("` | 4.0 / 4.0 / 4.1× | 1.9 / 2.0 / 1.9× | 0.00075 s |
| `" "*k + "int("` | 4.0 / 4.0 / 4.0× | 1.9 / 1.9 / 1.9× | 0.00074 s |
| `" \t \n"` repeats | 4.0 / 4.1 / 4.0× | 1.8 / 1.9 / 2.0× | 0.00075 s |
| nested parens `a(a(a(` | 1× (fails at once) | 1× | ~0 s |
| generics `List<Map<String,`×k | 1× | 1× | ~0 s |
| `"a "×k + "("` | 1× | 1× | ~0 s |
| `"a"*L + " " + "b"*L` | 1× | 1× | ~0 s |
| `" "*k + "int "×k + "foo"` | 1× | 1× | ~0 s |
| **`"public "×k` (modifier chain)** | **4.0 / 4.1 / 4.0×** | **4.0 / 4.0 / 4.1×** | **0.332 s** |
| **`"public \t "×k`** | **4.0 / 4.0 / 4.0×** | **3.9 / 4.0 / 4.0×** | **0.196 s** |
| **`"public"×k` (no whitespace)** | **4.0 / 4.0 / 4.0×** | **4.0 / 4.0 / 4.1×** | **0.261 s** |

Scale ladder for the NEW pattern on the shapes that matter (16k → 512k): `" "*n` 1.9×/doubling,
0.0592 s at **512,000** chars; `" int"+spaces+"x"` a clean 2.0× at every step, 0.0208 s at 512k;
nested parens, generics, two-long-words, `"a "*k+"("` all flat. **No hidden superlinear case at
scale** on any whitespace/type shape.

**Answer: the whitespace ambiguity is genuinely gone, not merely faster — but the new pattern is
NOT "linear search", and a quadratic case remains.**

The residual quadratic is the **modifier-chain shape**, and its mechanism is worth naming because
it is not what the fix targeted: the lazy `(?:\s+T+)*?` explores *every* iteration count 0…m, and
the prefix group offers O(n) end positions. On a keyword-shaped line the shape can start at every
keyword and chain across all the remaining ones, so attempts × chain length = O(n²). Both OLD and
NEW are Θ(n²) there, so **this is not a complexity regression** — but the NEW constant is larger:
`"public "×k` 0.258 s → 0.332 s (**1.29× slower**), `"public"×k` 0.126 s → 0.261 s
(**2.07× slower** — see finding 2, this half is undisclosed).

**Caps I armed, and where they fired:** 25 s `SIGALRM` on every large-n and `search`/`findall`
measurement, 2 s per differential case, 5 s per test-shaped run. Fired **only** on the keyword-chain
shapes at ≥128,000 chars (3 caps per shape in the 512k ladder) and on the disclosed `search`
measurements at 2,800 chars. Nothing ran uncapped and nothing hung.

---

## 4. The disclosed `search()` regression — verified, and the trade is acceptable

**Call sites: exactly one.** A whole-repo search for `_RE_METHOD_FORM` /
`METHOD_FORM_LANGS` returns, in `analyzer/`, only the definition (`brace.py:59`), the language set
(`brace.py:67`) and one use: `brace.py:555-558`

```python
if language in METHOD_FORM_LANGS:
    match = _RE_METHOD_FORM.match(raw)
```

`.match`, not `.search`/`.findall`. (`tests/test_parsers.py:608,622` use the compiled object
directly and also call `.match`.) So the regression lives on a path production never takes.

**Measured (reproduced the implementer's ~170× and then some):**

| input | `OLD.search` | `NEW.search` | NEW/OLD |
|---|---|---|---|
| `"public "×k`, 1,400 chars | 0.00802 s | **1.36381 s** | **170×** |
| `"public "×k`, 2,800 chars | 0.03234 s | 10.91255 s | 337× (25 s-capped beyond) |
| whitespace run, 1,400–2,800 | 0.078–0.318 s | 0.079–0.337 s | 1× |
| `findall("public "×k)`, 1,400 | 0.0080 s | 1.3768 s | 172× |

**Root cause, which the report does not state and which matters for the fix decision:** the OLD
pattern begins with `^`, and CPython's `SRE_SEARCH` short-circuits a `^`-anchored non-multiline
pattern to offset 0. Deleting `^\s*` therefore makes `search` retry at every offset. The
implementer's explanation ("the give-back lets the shape be re-attempted from every keyword
boundary") is right in effect but the `^` removal is the actual cause, and it is also *why* the
structural fix was possible.

**Judgement.** Acceptable: 170× on a path with zero callers is not a live risk, and the fix is a
net 200×-to-3,500× win on the path that is live. But **it must be documented in-code as match-only**,
because the next person to call this pattern over a whole file inherits it, and nothing in the
current comment warns them. The shipped comment (`brace.py:50-58`) instead asserts "Same language,
linear search", which is both inaccurate (finding 1) and silent about the contract. Recommendation:
amend the comment — no code change needed.

---

## 5. Differential reproduction — 0 disagreements, span included

My own harness, built independently of `.improve/artifacts/imp002_diff.py`, importing the live
`_RE_METHOD_FORM` (asserted equal to my transcription) and the OLD pattern taken from `b38c54a`.
Comparison key is the **full match span plus `group(1)`** — a span change would move source
attribution, so span is compared, not just the captured name. 2 s cap per case; **no case was capped**.

| corpus | size | disagreements |
|---|---:|---:|
| repo sources (`.py .js .mjs .ts .java .rb .go .cs .cpp .cc .c .h .hpp .kt .scala .groovy .dart .md .json`; `.git`, `out`, `_site`, `.improve`, `node_modules` skipped) | **150 files / 185,175 lines** | **0** |
| exhaustive, 6-token alphabet (`public`, `static`, ` `, `int`, `(`, `a`), all strings length ≤ 6 | 55,986 | **0** |
| exhaustive, 11-token punctuation/whitespace alphabet (` `, `\t`, `*`, `&`, `a`, `(`, `)`, `<`, `>`, `_`, `1`), length ≤ 5 | 177,155 | **0** |
| exhaustive, 11-token method-shaped alphabet (`public `, `static `, `void `, `List<`, `> `, `*`, `(`, `a`, ` `, `&`, `\t`), length ≤ 5 | 177,155 | **0** |
| randomized over the union alphabet incl. every modifier, `::`, `,`, `[`, `]`, `?`, `.`, `=`, `0`, `;`, `\n`, `foo/bar/compute` (seed 20261003) | 60,000 | **0** |
| hand-written method-shaped + adversarial (nested parens, `List<…>`, `>>`, `List <String>`, `int **`, `const &`, `constexpr`, `inline`, `synchronized`, `@throws`, `operator==`, tab indentation, NBSP, `\r`, glued `publicstatic void glued()`, `zzpublic foo(`, `publicx static`, 100×`public `, 100×`int `, 200×`a(`, 100×`a*b*c*`, 200-char word + ` (`) | 114 | **0** |
| **TOTAL** | **655,585** | **0** |

Plus the pipeline-level differential in §1/AC3: **99 (language, source) pairs through `parse_text`
with the OLD pattern injected, 0 disagreements** on name/kind/line/end_line/loc/depth.

The zero is credible rather than lucky, and the reason is structural: the prefix rewrite is
language-preserving *because* a single-whitespace token lets the group end at any position ≥ 1, so
the set of shape start positions is identical under both spellings; and the shape rewrite is
language-preserving because `T` is disjoint from `\s`, so every string the new shape matches is a
string over the old class `T ∪ {ws}` ending in a whitespace run, which the old lazy class could
reach with the same name and the same span. The exhaustive sweeps are what confirm the two
reasonings actually hold.

---

## 6. Growth measurement — both quadratics confirmed, both fixed

`.match`, the production call, 1k/2k/4k/8k. Per-call timings by repetition (fast shapes) or single
call (slow shapes). **Caps: 25–30 s `SIGALRM` per measurement; none fired below 8k**; OLD at 8k is
2.63 s, so the ladder stops there.

| chars | OLD ws-run | NEW ws-run | OLD `public int`+spaces+`x` | NEW same |
|---:|---:|---:|---:|---:|
| 1,000 | 0.04065 | 0.00011 | 0.00788 | 0.00004 |
| 2,000 | 0.16221 | 0.00021 | 0.03145 | 0.00008 |
| 4,000 | 0.64755 | 0.00038 | 0.12622 | 0.00016 |
| 8,000 | **2.62615** | **0.00074** | **0.50331** | **0.00032** |
| **× per doubling** | **4.0 / 4.0 / 4.1×** | **1.9 / 1.8 / 1.9×** | **4.0 / 4.0 / 4.0×** | **2.0 / 2.0 / 2.0×** |

* **Old is ~4.0× per doubling on the whitespace run: confirmed** (2.63 s at 8k vs the report's
  2.596 s — same machine, 1 % apart).
* **New is ~1.8–2.0× per doubling: confirmed.**
* **"Two independent sources, both 4.0×" is confirmed.** The `"public int" + spaces + "x"` column is
  constructed so the *first* source cannot fire (the whitespace run sits *after* the modifier group,
  and the leading group ends in exactly one place) — it isolates the type-class/`\s+` overlap and
  still measures a clean 4.0×/doubling on OLD. So source (b) is independent of source (a), exactly
  as claimed; a fix for (a) alone would not have removed it.
* Speedup at 8k: **3,405×–3,549×** on every whitespace shape, **1,551×** on the isolated (b) shape.
* End to end on the regression test's input (200 lines × 4,000 chars): `parse_text` **129.62 s →
  0.62 s**; whole-pipeline `analyze()` on a 1-file repo **130.11 s → 0.64 s**; `zion.py build`
  **0.71 s total**.

---

## 7. Regression test — non-vacuous, and the AC2 deviation is justified

`MethodFormBacktrackingTests` re-run with the **OLD** pattern injected into the live module
(4 tests, 142 s):

| test | against OLD | against NEW |
|---|---|---|
| `test_no_character_class_absorbs_whitespace` (structural) | **FAIL** — `['[\\w:<>,\\[\\]\\.\\?\\*\\s&]'] != []` | pass |
| `test_the_pattern_walks_a_whitespace_run_once` (16,000 spaces) | **FAIL** — `10.555 not less than 5.0` | pass (≈0.0015 s) |
| `test_two_hundred_wide_java_lines_stay_fast` | **FAIL** — `130.825 not less than 5.0` | pass (≈0.62 s) |
| `test_a_wide_line_still_finds_its_floor` | pass by design | pass |

**3 of 4 fail against the old code: confirmed.** The fourth passes on both on purpose — it exists so
the fix cannot be "make the pattern stop matching", and a guard against *that* failure should not
fail on the old code. That reasoning is sound.

* **`brace.py:537` really does skip blank lines**: `for idx, raw in enumerate(masked_lines, 1):`
  / `if not raw.strip(): continue`, and `_RE_METHOD_FORM` is consulted at `:555-556`, after the
  skip. Verified by reading, and by measurement: the literal AC2 input (200 × 4,000 spaces) costs
  **0.367 s with the OLD pattern** — so AC2's literal input is fast on the broken code and would
  have been a test that cannot fail.
* **`" " * 3999 + "}"` genuinely reaches the regex**: it is not blank, and it costs **129.62 s with
  the OLD pattern** (vs 0.616 s with NEW). The cost can only come from the pattern.
* The deviation is therefore not a weakening; it is the only way to make AC2 test anything. One
  caveat (finding 3): the end-to-end test's 5.0 s limit has ~8× headroom, not the ~1,500× the
  report claims, because only 0.060 s of its 0.62 s is regex-attributable (0.559 s is the
  strip/mask pipeline, measured by substituting an impossible pattern). It still fails 130.8 s vs
  5 s on the old code, so it is solidly non-vacuous; it is the *headroom* claim that is wrong.

---

## 8. City stability — every differing file accounted for

**The prescribed method does not work, and the implementer's workaround was necessary.**
`git archive b38c54a | tar -x -C .improve/artifacts/pre002-v` produces a tree with no `.git`;
`git -C <that dir> ls-files -z --cached --others --exclude-standard` then resolves the **outer**
repository while the path is covered by `.improve/.gitignore` (`.improve/artifacts/`), so it
returns **0 bytes** → building it gives `buildings 0 in 0 districts`, `analyze 0.07s`. Measured,
not assumed. Giving the extracted tree its own `.git` (the implementer's approach, and the same one
`impl-IMP-061.md` §8 already documents) restores a real 144-file repo.

Two more facts a naive comparison gets wrong, both measured:

* Building the **live** tree yields **145** buildings, not 144: `git ls-files --others` picks up the
  untracked, non-ignored `.improve/reports/impl-IMP-002.md` (145 = 144 tracked + 1). The
  implementer's own `.improve/artifacts/verify-imp002` has 144 `f/*.json`, i.e. it was built before
  that report existed.
* For an apples-to-apples pair I built the current tree from a copy of the working tree with the
  same `.git` and that one untracked report removed: **144 vs 144 buildings, 21 vs 21 districts,
  identical path sets, 0 building-id→path mismatches.**

`diff -rq pre002-v-city cur002-v-city` → **157 differing files, 0 "Only in" lines**:

| group | count | why |
|---|---:|---|
| `f/*.json` | 126 | 123 differ **only** by interned *indices*; 3 are real (§ below) |
| `f/*.src` | 5 | `43` tests/test_parsers.py, `98` CLAUDE.md, `99` README.md, `113` .improve/FEATURES.md, `119` analyzer/parse/brace.py — the real content |
| `d/*.json` | 21 | layout coordinates recomputed (the 47-logical-line-taller test file moves its neighbours) |
| `strings.bin` | 1 | 4,865 → 4,878 entries; **15 new strings, 13 of them the new test's class/method names and docstrings** |
| `city.json`, `census.json`, `summary.json`, `index.json` | 4 | timestamps, root tree hash, `totals.loc` 91,703 → 91,761, the 3 edited files' `loc`, `stringTable.*`, and 4 build-stage timings |
| `imports.json`, `bridges.json`, all other `f/*.src` | 0 | byte-identical |

**The load-bearing result, re-derived rather than trusted.** Decoding both `strings.bin` tables with
the emitter's own format (`ZIONSTR1` + count + length-prefixed entries, `emit.py:344-355`) and
resolving the interned fields (`path`, `floors[].name`, `floors[].doc`) before comparing:

> **141 of 144 building payloads are byte-for-byte identical. The 3 that differ are exactly the
> 3 edited files.**

* `analyzer/parse/brace.py` — **13 floors before, 13 after**; identical names, kinds, `loc`,
  depth, complexity, docstrings and `srcLength`; only `line`/`endLine`/`srcOffset` moved **+9**,
  which is precisely the 9 added comment lines. Nothing gained, nothing lost.
* `tests/test_parsers.py` — 77 → 83 floors: `MethodFormBacktrackingTests`, `_bracket_bodies`, and the
  4 test methods; every later floor shifted +96 lines.
* `.improve/FEATURES.md` — 134 → 135 headings: the appended `IMP-147` block (the orchestrator's edit,
  which did not exist when the implementer built). `floorRisksTruncated` 129 → 130.

So the implementer's "**142 of 144 byte-identical, the 2 exceptions being the 2 files I edited**"
reproduces exactly for their tree state; my third difference is the IMP-147 block that landed after
their build, and the same +9/+96/+1 line shifts account for the whole delta. `summary.json`/`census.json`
changed in nothing else — `documented 119`, `hotspots 7`, `oversized 7`, `cycles 1`, `violations 7`,
`clones 0` and every other census figure are identical.

**Why 172 files differ when the floors are identical.** Three independent reasons, none of them a
behavioural change: (1) `f/*.json` stores interned *indices*, so adding 13 strings to the table
shifts every later index and rewrites nearly every payload even when nothing semantic moved;
(2) two buildings changed logical height, which moves `d/*.json` layout coordinates and the
`city.json` camera/bounds recomputed from the city's extent (the same effect IMP-061 measured for a
7-line change); (3) `generated` timestamps and the root tree hash are in `summary.json`,
`census.json`, `city.json` and `index.json`. `imports.json` and `bridges.json` did not differ at all,
which is the strongest single piece of evidence that no architectural signal moved. 157 vs 172 is the
same accounting at an earlier tree state (one fewer differing payload, 15 fewer index shifts).

---

## 9. The newly filed IMP-147 — claim verified, filing was right

**Measured myself**, `_RE_PURE_VIRTUAL.search` on `"virtual void f() "×k + "x"` (25 s cap):

| chars | 8,501 | 17,001 | 34,001 | 68,001 | **136,001** | 272,001 |
|---|---:|---:|---:|---:|---:|---:|
| seconds | 0.0319 | 0.1197 | 0.4726 | 1.8833 | **7.5593** | 25.0 (capped) |
| × per doubling | — | 3.75× | 3.95× | 3.99× | **4.01×** | — |

**4.0× per doubling and 7.5 s at 136 KB: confirmed to three digits** (report: 4.0× and 7.534 s at
136,002 chars). Mechanism also confirmed: `[^;{]*` is unbounded, so each `virtual` re-scans to the
next `;` or `{`, and *k* occurrences cost Θ(k²). Reached from `_abstractness` at `brace.py:501`,
guarded by `language == "cpp"` — so a `.cpp` file is the trigger.

**One qualification the filed item should carry** (it does not state it): with semicolons — the
shape real C++ has — the same pattern costs **~0.00000 s at every size up to 285,000 chars**
(`virtual void f() = 0;` repeated), because `[^;{]*` stops at the first `;`. The trigger is
therefore *narrower* than IMP-002's (which fires on any whitespace run in any of nine languages):
it needs `virtual` occurrences with no `;` and no `{` after them inside a `.cpp` file — i.e. a
crafted or generated file, not ordinary code. The item's claim ("a crafted file in an analyzed
repository can stall the analyzer") is accurate; "the same class" is accurate; the practical
severity is lower than IMP-002's and the priority score of 20 is defensible but arguably generous.

**Untracked before, confirmed:** `grep` over `docs/*.md` and `.improve/FEATURES.md` returns no prior
item mentioning `PURE_VIRTUAL` or pure virtual; IMP-021's own scope is
`_RE_ABSTRACT_DECL` at `brace.py:481-483` plus the `findall` over the masked file — it does not name
`_RE_PURE_VIRTUAL` at 494. (IMP-021's quadratic is independently real: `_RE_ABSTRACT_DECL.findall`
measured 0.73 / 2.97 / **11.88 s** at 24k / 48k / 97k chars, 4.05× and 4.01× per doubling, capped at
25 s at 194k.)

**Filing rather than fixing here was the right call.** IMP-002's area is `_RE_METHOD_FORM`; a second
unrelated regex rewrite in the same change would have doubled the differential and the regression
surface of an item whose whole value is a provable, zero-disagreement rewrite, and would have needed
its own corpus. Filing it keeps both claims individually verifiable, which is exactly what the
backlog wants.

---

## 10. Discipline

| file | verdict | detail |
|---|---|---|
| `analyzer/parse/brace.py` | **required** | +9 comment lines, +2 pattern lines, `METHOD_FORM_LANGS` untouched, call site untouched. Comment content is accurate about the whitespace ambiguity; the last clause "Same language, linear search" is **not** (finding 1). |
| `tests/test_parsers.py` | **required** | +96 lines, one new class, **pure insertion** — no existing test method modified, no import churn (`time` and `brace_mod` were already imported at lines 9 and 15). |
| `README.md` | **required, not creep** | `tests/test_docs.py::DocumentedNumbersTests::test_the_documented_suite_size_is_the_suite` (line 1043) derives the suite size and asserts every `README.md`/`CLAUDE.md` statement of it. Verified directly: derived = `(537, 21)`, README claims `537`/`21` + bare `537`. Leaving `533` would have failed the suite. |
| `CLAUDE.md` | **required, not creep** | same test, same reason. |
| `.improve/reports/impl-IMP-002.md` | **required deliverable** | untracked, as expected for an uncommitted change. |
| `.improve/artifacts/imp002_*` (10 files) + `verify-imp002/` | acceptable scratch | `.improve/.gitignore` lists `.improve/artifacts/`; `git status --untracked-files=all` shows nothing new. |
| `.improve/FEATURES.md` | **only the appended `IMP-147` block** | The `IMP-002` entry is byte-identical to `b38c54a`, still `**Status:** TODO`; `git diff -U0` shows 12 added lines and **0 removed lines** in the whole file. The implementer *recommended* the item in report §8 S2; the orchestrator filed it. **The implementer did not edit `FEATURES.md`.** |

Scans over every added line: `TODO/FIXME/XXX/HACK` 0 · `print(`/`pprint(` 0 · `console.log` 0 ·
`pdb`/`breakpoint` 0 · bare `except:` 0 · `eval`/`exec` 0 · secret-shaped tokens 0 (one hit was the
word "keyword tokens" in a comment). No mass reformatting (3 doc lines, all `533`→`537`, and the
byte width is unchanged, which is why README/CLAUDE keep identical floor lists). No writes into
`vendor/`, `out/` or the analysed tree: `git status --porcelain` after five builds shows only the
five expected modifications and the implementer's report.

## 11. Hard rules

| rule | verdict |
|---|---|
| stdlib only, no `regex` module | **PASS** — no new imports at all; `import re` was already there |
| Python 3.9 must keep working | **PASS** — everything ran on 3.9.6; the pattern adds no syntax; no `match`, no runtime `X \| Y` |
| height is logical source lines, never bytes | **PASS** — `brace.py` grew **572 bytes** and 9 comment lines, and its height moved **371 → 372** (`+1`, the one net code line): comment lines correctly excluded from `loc` |
| analyzer never writes into the analysed repo | **PASS** — all six builds wrote only to `-o` outside the analysed tree; `git status` unchanged |
| `city.json` plaintext-safe under `--encrypt` | **PASS** — `ZION_PASSPHRASE=… zion.py build . --encrypt` exits 0 ("encrypted yes, 11.59s of AES-GCM"); no repo path appears in `city.json` or `index.json` (the only `zion` hits are the `zion-city` format tag and static legend/note text mentioning `.zion/rules.json`) |
| no public output-format change | **PASS** — `analyzer/emit.py`, the schema, `INDEX_COLUMNS`, `FLAG_*` and `SIGNALS` are untouched; `imports.json`/`bridges.json` byte-identical; the diff in `city.json`/`index.json` is derived data (loc/timestamp/hash/coordinates) |
| no TODO/debug leftovers, no reformatting | **PASS** — see §10 |

## 12. Everything run

| command | result |
|---|---|
| `python3 -m unittest discover -s tests -p 'test_parsers.py' -q` | **Ran 69 … OK** (2.1 s) — base file has 65 test methods, so +4 |
| `python3 -m unittest discover -s tests -p 'test_*.py' -q` | **Ran 537 … OK, exit 0, 131.6 s** — baseline 533 confirmed by the implementer's `imp002-baseline-full.log` and by arithmetic (533 + 4 = 537); **claimed 537 reproduced** |
| `test_walk.py` (IMP-001) | Ran 19 … OK |
| `test_emit.py` (IMP-063) | Ran 97 … OK |
| `test_docs.py` (IMP-091–094) | Ran 26 … OK (pins the suite size; passes only because README/CLAUDE were updated) |
| `test_architecture.py` (IMP-061/062) | Ran 45 … OK |
| `test_trade_and_clones.py` (IMP-032) | Ran 34 … OK |
| `python3 zion.py selftest --check` | **exit 0** |
| `python3 zion.py build . -o …` | exit 0 — **145 buildings / 21 districts**, 9.5 MB, 5.2 s (the implementer's artifact holds 144; the difference is the untracked impl report becoming a building, see §8) |
| `node tools/verify_city.mjs` (nvm node v24.21.0 on PATH) | exit 0 — **15 states, 0 red, 153/153 self-test `complete=true ok=true`, 0 console errors, 0 page errors**, 0 screenshots missing |

---

## 13. Findings (all non-blocking)

1. **The shipped comment overstates the fix.** `analyzer/parse/brace.py:58` says "Same language,
   linear search." The pattern is **not** linear: modifier-chain shapes remain 4.0×/doubling
   (`"public "×k` 0.332 s at 8k, `"public"×k` 0.261 s, capped at 25 s from 128k). This is
   pre-existing in OLD (both Θ(n²)), so it is not a regression, but the comment should say
   "the whitespace run is unambiguous; a keyword chain is still re-walked per modifier" — and it
   should record that **this pattern is `.match`-only**, which is the whole of §4's risk.
   Recommend a comment-only amendment; no code change is warranted in IMP-002.
2. **Undisclosed half of the constant regression.** The report discloses ~26 % on the modifier
   chain (my measurement: 0.258 → 0.332 s = **1.29×**). On the same shape family *without*
   whitespace — `"public"×k` — the new pattern is **2.07× slower** (0.126 → 0.261 s at 8k), i.e.
   two-fold, not a quarter. Same complexity class, still bounded, but it belongs in the disclosure.
3. **Test headroom is ~8×, not ~1,500×.** `test_two_hundred_wide_java_lines_stay_fast` measures
   `parse_text`, and only **0.060 s of its 0.62 s** is the regex (0.559 s is the strip/mask
   pipeline, measured with an impossible pattern). It is still solidly non-vacuous (130.8 s on the
   old code), but a machine ~8× slower fails it regardless of the regex. The report's
   "not a flake risk" argument should be based on the pattern-level test (16,000 spaces, ~0.0015 s),
   which does have huge headroom.
4. **The loop's verify recipe should stop prescribing `git archive | tar -x`.** With no `.git`, and
   with the extract inside the gitignored `.improve/artifacts/`, `git ls-files` yields 0 files and
   the pre-change city is empty (measured: `buildings 0 in 0 districts`). The working recipe is
   `git archive … | tar -x` **plus** a copy of `.git`, and the current-tree build must have any
   newly created untracked non-ignored report removed, or the building count differs by one and
   every `f/<id>.json` is renumbered.
5. **The DoS class is narrowed, not closed.** A 4,000-char keyword chain costs 0.33 s per line where
   the targeted whitespace shape now costs 0.0007 s. A ~1,000-line crafted Java file of keyword
   chains would still stall a build. That belongs in IMP-147's scope (or a sibling), not in IMP-002.

### What I could not check

* No 3.11+ interpreter exists on this machine, so the 3.11 side of the atomic-group claim is
  documented, not executed (§2).
* All timings are one machine, one Python 3.9.6, with a background-free CPU for the growth ladder.
* The prescribed pre-change build is unusable as written (§8); my 144-vs-144 comparison required
  giving both trees their own `.git`, which is the implementer's documented workaround.