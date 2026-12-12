"""Gate vocabulary: `SIGNALS`, `TOTAL_KEYS`, `SIGNAL_ALIASES`, `--help` agree.

IMP-010 (#31) made `zion.py report --help` derive from
`report.accepted_conditions()` and pinned help -> accepted -> `evaluate_gates`
in `tests/test_cli.py::FailOnHelpCompletenessTests`.  That lane iterates the
*derived* set, so it cannot see a table that stopped feeding it.  This module
pins the table -> table relations instead, deriving every name from the
tables themselves:

- every `TOTAL_KEYS` key (bare and `-up`) and every `new-<alias>` resolves in
  `evaluate_gates` and appears in the rendered help (the tokens are reused
  from test_cli's `_help_segment`, not re-tokenised here);
- every `history.SIGNALS` name is a `TOTAL_KEYS` key or is named in
  `UNGATED_SIGNALS` -- exactly the measured exceptions, no more, no fewer;
- every `grades.WEIGHTS` key is a signal or is named in `RESERVED_WEIGHTS`.

Measured at 35b0ecd (this file's pins): SIGNALS 15 names; TOTAL_KEYS 29 keys
(the #11 filing said 26 -- #131's `loc`/`lines`/`rows` joined since);
SIGNAL_ALIASES 25 keys whose 15 values are exactly the SIGNALS names;
BUDGETS 4 rules keys surfacing as the two spellings `budget`/`budgets`;
WEIGHTS 17 keys; `accepted_conditions()` 85 = 29 + 29 `-up` + 25 `new-` + 2.

The four `UNGATED_SIGNALS` -- `cycle`, `hotspot`, `orphan`, `violation` --
have no same-spelling TOTAL_KEYS gate: the bare singular is "unknown" to
`evaluate_gates` and absent from `--help`.  They are gateable through their
plural totals (`cycles`, `hotspots`, `orphans`, `violations`) and through
`new-<signal>`, so "ungated" here means only "no bare same-spelling form";
the exact-set pin below is what keeps a fifth such name from arriving
unnoticed.  The same measured fact, read from the alias side, is pinned as
`SIGNAL_ALIASES` keys minus `TOTAL_KEYS` keys ==
{`code`, `cycle`, `hotspot`, `orphan`, `violation`} (`code` is the alias for
`codes`, not itself a signal).

Append-only contract (`history.SIGNALS`, CLAUDE.md): a future signal that
also joins TOTAL_KEYS and SIGNAL_ALIASES -- the normal path -- passes here
untouched.  A signal appended alone fails naming itself, in whichever lane
its missing half belongs.  That failure is the point of the gate.

`RESERVED_WEIGHTS` lives here and is cross-asserted equal to
`test_grades.RESERVED` (that module's name for the same measured pair): two
literals, one asserted equality, so drift in either home fails here naming
both.  Only the `--help` tokenisation is imported from a sibling module --
`tests/` is on `sys.path` under discovery and under `tools/run_tests.py`
shards, and `test_docs.py` already imports `test_emit` the same way.
"""

from __future__ import annotations

import os
import unittest

from analyzer import grades, history, report

SIGNAL_NAMES = {name for name, _ in history.SIGNALS}

# SIGNALS with no same-spelling TOTAL_KEYS entry, measured at 35b0ecd.
UNGATED_SIGNALS = frozenset({"cycle", "hotspot", "orphan", "violation"})

# WEIGHTS keys no summary can record yet -- exactly test_grades.RESERVED.
RESERVED_WEIGHTS = frozenset({"debt", "unowned"})

# SIGNAL_ALIASES keys with no bare form: aliases whose name is no TOTAL_KEYS
# key, so only `new-<alias>` resolves.  Measured at 35b0ecd.
BARELESS_ALIASES = frozenset({"code", "cycle", "hotspot", "orphan", "violation"})


def _stub() -> dict:
    """The empty-baseline stub test_cli's accepted lanes use: a real
    condition is skipped for needing a baseline or budgets, never unknown."""
    return {"totals": {}, "budgets": None, "overBudgetCount": 0, "delta": None}


def _unknown(name: str) -> bool:
    _failures, skipped = report.evaluate_gates(_stub(), [name])
    return any("unknown" in line for line in skipped)


def _help_tokens() -> list[str]:
    from test_cli import FailOnHelpCompletenessTests

    return FailOnHelpCompletenessTests._help_segment()


class GateVocabularyTests(unittest.TestCase):
    def test_every_table_name_resolves_and_appears_in_help(self):
        """TOTAL_KEYS (bare, `-up`) and SIGNAL_ALIASES (`new-`) against the gate.

        `accepted_conditions()` is derived from these tables, so membership
        in that set proves nothing here; each name is fed to
        `evaluate_gates` itself and looked for in the rendered help tokens.
        """
        tokens = set(_help_tokens())
        for key in sorted(report.TOTAL_KEYS):
            for name in (key, f"{key}-up"):
                with self.subTest(condition=name):
                    self.assertFalse(_unknown(name), f"{name} does not resolve")
                    self.assertIn(name, tokens)
        for alias in sorted(report.SIGNAL_ALIASES):
            name = f"new-{alias}"
            with self.subTest(condition=name):
                self.assertFalse(_unknown(name), f"{name} does not resolve")
                self.assertIn(name, tokens)

    def test_bareless_aliases_are_exactly_the_measured_five(self):
        """An alias key outside TOTAL_KEYS has no bare gate -- pinned exactly.

        The derived set (aliases minus totals keys) is asserted equal to the
        measured five, so deleting or renaming any shared TOTAL_KEYS key
        (e.g. `cycles`) fails here even though every derived help/evaluate
        lane would follow the rename silently.
        """
        bareless = {a for a in report.SIGNAL_ALIASES if _unknown(a)}
        self.assertEqual(bareless, set(BARELESS_ALIASES),
                         "aliases with no bare gate changed")
        self.assertEqual(set(report.SIGNAL_ALIASES) - set(report.TOTAL_KEYS),
                         set(BARELESS_ALIASES))

    def test_signals_are_gated_or_named_ungated_exactly(self):
        """SIGNALS ⊆ TOTAL_KEYS ∪ UNGATED_SIGNALS, with exact equality.

        Exact, not the filing's "superset": an exception named here that no
        longer exists is drift too, and a gate that only grows weaker as
        names are added to it stops being a gate.
        """
        measured = SIGNAL_NAMES - set(report.TOTAL_KEYS)
        self.assertEqual(measured, set(UNGATED_SIGNALS),
                         "signals with no same-spelling TOTAL_KEYS gate: "
                         f"measured {sorted(measured)}, named {sorted(UNGATED_SIGNALS)}")
        self.assertTrue(SIGNAL_NAMES <= set(report.TOTAL_KEYS) | set(UNGATED_SIGNALS))
        # The alias table names exactly the signals, so every signal -- the
        # four ungated spellings included -- resolves as `new-<signal>`.
        self.assertEqual(set(report.SIGNAL_ALIASES.values()), SIGNAL_NAMES,
                         "SIGNAL_ALIASES values != history.SIGNALS names")
        for name in sorted(SIGNAL_NAMES):
            with self.subTest(signal=name):
                self.assertFalse(_unknown(f"new-{name}"))

    def test_weights_reserved_are_exactly_the_measured_pair(self):
        """WEIGHTS ⊆ SIGNALS ∪ RESERVED_WEIGHTS, pinned exactly both ways.

        Stronger than test_grades' subset assert (<= RESERVED): the measured
        difference must BE the pair, so a reserved name that becomes a real
        signal -- the day SIGNALS appends it -- shrinks the difference and
        fails here until this constant shrinks with it.
        """
        self.assertEqual(set(grades.WEIGHTS) - SIGNAL_NAMES, set(RESERVED_WEIGHTS),
                         "weights naming no signal changed")
        self.assertTrue(SIGNAL_NAMES <= set(grades.WEIGHTS),
                        "signals with no weight: "
                        f"{sorted(SIGNAL_NAMES - set(grades.WEIGHTS))}")
        for spelling in ("budget", "budgets"):
            with self.subTest(condition=spelling):
                self.assertFalse(_unknown(spelling))
                self.assertIn(spelling, set(_help_tokens()))
        self.assertTrue(report.BUDGETS, "BUDGETS is empty but budgets still gate")

    def test_reserved_weights_agrees_with_test_grades(self):
        """One measured pair, two homes: drift in either fails here."""
        import test_grades

        self.assertEqual(set(test_grades.RESERVED), set(RESERVED_WEIGHTS),
                         f"test_grades.RESERVED={sorted(test_grades.RESERVED)} "
                         f"!= RESERVED_WEIGHTS={sorted(RESERVED_WEIGHTS)}")


# ---------------------------------------------------------------------------
# Direct pins for `fix_vocabulary` and `over_budget` (#139)
# ---------------------------------------------------------------------------
#
# `fix_vocabulary` derives the report's published fix-commit vocabulary from
# `gitmeta.FIX_RE` itself; the hand list below is the pattern expanded by
# reading the regex, not by running the function:
#
#   ^(?:fix|hotfix|bugfix)(?:\([^)]*\))?!?:      -> fix, hotfix, bugfix
#   \b(?:fix(?:e[sd])?|fixing|bug|bugs|hotfix|bugfix|regression|
#        revert(?:s|ed)?|patch(?:e[sd])?|crash(?:es)?)\b
#        -> fix, fixes, fixed, fixing, bug, bugs, hotfix, bugfix,
#           regression, revert, reverts, reverted, patch, patches,
#           patched, crash, crashes
#   \b(?:close[sd]?|resolve[sd]?)\s+#\d+         -> forms (need the issue no.)
#
# Union of the two word branches, in pattern order, first occurrence wins
# (hotfix/bugfix repeat and are de-duplicated): 17 words.  The expected list
# is asserted exactly, in order, below.
EXPECTED_FIX_WORDS = [
    "fix", "hotfix", "bugfix",
    "fixes", "fixed", "fixing", "bug", "bugs",
    "regression", "revert", "reverts", "reverted",
    "patch", "patches", "patched", "crash", "crashes",
]
EXPECTED_FIX_FORMS = ["close #12", "resolve #12"]


class FixVocabularyTests(unittest.TestCase):
    """`report.fix_vocabulary` expands FIX_RE deterministically (#139)."""

    def test_default_expansion_matches_the_hand_list(self):
        words, forms = report.fix_vocabulary()
        self.assertEqual(words, EXPECTED_FIX_WORDS)
        self.assertEqual(forms, EXPECTED_FIX_FORMS)

    def test_every_published_word_is_one_the_matcher_counts(self):
        # The contract in the docstring (report.py:292-297): anything the
        # expander produces that `is_fix` disagrees with is dropped, so the
        # published vocabulary can only under-claim.  Re-check independently
        # here against `gitmeta.is_fix`, not only against the hand list.
        from analyzer.gitmeta import is_fix

        words, forms = report.fix_vocabulary()
        for word in words:
            self.assertTrue(is_fix(word), word)
        for form in forms:
            self.assertTrue(is_fix(form), form)

    def test_unknown_words_are_not_in_the_vocabulary(self):
        # Hand negatives from the pattern's own boundary rule (gitmeta.py):
        # "prefix" and "debug" merely contain fix/bug and are not fixes.
        from analyzer.gitmeta import is_fix

        words, _forms = report.fix_vocabulary()
        for word in ("prefix", "debug", "feature", "refactor"):
            self.assertNotIn(word, words)
            self.assertFalse(is_fix(word), word)


class _BudgetFile:
    """The smallest record `report.over_budget` measures.

    `over_budget` reads `rel`, `is_binary`, `rows`, `logical_loc`,
    `max_complexity`, `brace_complexity`, `imports_resolved` and
    `import_depth` -- the four BUDGETS measures (report.py:97-102) plus the
    three exclusions (report.py:169).
    """

    def __init__(self, rel, **over):
        self.rel = rel
        self.is_binary = False
        self.rows = None
        self.logical_loc = 0
        self.max_complexity = 0
        self.brace_complexity = 0
        self.imports_resolved = []
        self.import_depth = 0
        for name, value in over.items():
            setattr(self, name, value)


class _BudgetAnalysis:
    def __init__(self, root, files):
        self.root = root
        self.files = files


class OverBudgetTests(unittest.TestCase):
    """`report.over_budget` verdicts under, at, and over each limit (#139).

    A budget fires only when `value > limit` (report.py:174) -- equality is
    compliance, so the boundary case is pinned alongside both sides.
    """

    def _analysis(self, tmp, rules, files):
        import json as _json
        import os as _os

        with open(_os.path.join(tmp, ".zion", "rules.json"), "w",
                  encoding="utf-8") as fh:
            _json.dump(rules, fh)
        return _BudgetAnalysis(tmp, files)

    def _tmp(self):
        import os
        import shutil
        import tempfile

        tmp = tempfile.mkdtemp(prefix="zion-budget-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, ".zion"), exist_ok=True)
        return tmp

    def test_at_the_limit_is_not_over_and_over_is(self):
        # Hand: budget max_file_loc = 100. A file at exactly 100 lines is
        # compliant (`100 > 100` is false); 101 lines is over, once.
        tmp = self._tmp()
        analysis = self._analysis(
            tmp, {"budgets": {"max_file_loc": 100}},
            [_BudgetFile("at.py", logical_loc=100),
             _BudgetFile("over.py", logical_loc=101)])
        budgets, over, error = report.over_budget(analysis)
        self.assertEqual(budgets, {"max_file_loc": 100})
        self.assertEqual(error, "")
        self.assertEqual(len(over), 1)
        self.assertEqual(over[0]["path"], "over.py")
        self.assertEqual(over[0]["value"], 101)
        self.assertEqual(over[0]["limit"], 100)

    def test_under_every_budget_is_clean(self):
        tmp = self._tmp()
        analysis = self._analysis(
            tmp, {"budgets": {"max_file_loc": 100, "max_fanout": 3}},
            [_BudgetFile("ok.py", logical_loc=50, imports_resolved=["a", "b"])])
        _budgets, over, error = report.over_budget(analysis)
        self.assertEqual(over, [])
        self.assertEqual(error, "")

    def test_each_budget_measure_reads_its_own_field(self):
        # BUDGETS (report.py:97-102), hand-read:
        # - max_function_cx: max(max_complexity, brace_complexity) -> brace 21
        #   beats py 5, limit 20 -> over by brace.
        # - max_fanout: len(imports_resolved) 4 > 3 -> over.
        # - max_import_depth: import_depth 9 > 8 -> over.
        tmp = self._tmp()
        analysis = self._analysis(
            tmp,
            {"budgets": {"max_function_cx": 20, "max_fanout": 3,
                         "max_import_depth": 8}},
            [_BudgetFile("deep.py", import_depth=9),
             _BudgetFile("wide.py", imports_resolved=["a", "b", "c", "d"]),
             _BudgetFile("hot.py", max_complexity=5, brace_complexity=21)])
        _budgets, over, error = report.over_budget(analysis)
        self.assertEqual(error, "")
        by_path = {row["path"]: row for row in over}
        self.assertIn("deep.py", by_path)
        self.assertIn("wide.py", by_path)
        self.assertIn("hot.py", by_path)
        self.assertEqual(by_path["hot.py"]["value"], 21)

    def test_binary_rows_and_vendored_files_are_never_over(self):
        # report.py:169 excludes all three populations before any measure:
        # a huge binary, a huge data file, and vendored code all pass a
        # limit they would otherwise break.
        tmp = self._tmp()
        analysis = self._analysis(
            tmp, {"budgets": {"max_file_loc": 10}},
            [_BudgetFile("blob.png", is_binary=True, logical_loc=10 ** 6),
             _BudgetFile("data.csv", rows=10 ** 6, logical_loc=10 ** 6),
             _BudgetFile("vendor/lib.py", logical_loc=10 ** 6)])
        _budgets, over, _error = report.over_budget(analysis)
        self.assertEqual(over, [])

    def test_unknown_budget_names_the_error_and_is_not_measured(self):
        # report.py:164-166: an unrecognised budget key is reported by name
        # and dropped from the budgets dict; the known ones still measure.
        tmp = self._tmp()
        analysis = self._analysis(
            tmp, {"budgets": {"max_file_loc": 100, "nonsense_budget": 5}},
            [_BudgetFile("big.py", logical_loc=200)])
        budgets, over, error = report.over_budget(analysis)
        self.assertEqual(budgets, {"max_file_loc": 100})
        self.assertIn("nonsense_budget", error)
        self.assertEqual([row["path"] for row in over], ["big.py"])
