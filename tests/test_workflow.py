"""CI workflow tests: the gate set #124 adds must stay shaped as written.

The suite's own numbers are checked in ``test_docs.DocumentedNumbersTests`` by
counting ``test_`` methods, so a test added here moves two figures in two
documents at once -- update them in the same commit or the suite goes red for
the right reason.

What this module pins, and why each pin exists:

- one new workflow file triggers on ``pull_request`` -- ``pages-vllm.yml``
  deploys on push/weekly and has no ``pull_request`` trigger, which is how the
  production self-test red shipped silently;
- every ``uses:`` in the NEW workflow is a full 40-hex commit SHA, never a
  major tag.  ``pages-vllm.yml`` is deliberately excluded: pinning its actions
  is owner checklist #10 (rule 6 -- the deploy pipeline is off-limits), and
  including it would make this test red until the owner acts;
- both Python floors run the suite (3.9 is the only 3.9 evidence -- there is no
  local 3.9 interpreter), and the gate steps the issue names are present:
  ``selftest --check``, plain + ``--encrypt`` builds, the leak probe, the
  Playwright headless self-test, and ``tools/verify_city.mjs``;
- browser caching is keyed on the pinned Playwright version, and the headless
  leg derives its expected total at runtime (``zion.py selftest``) rather than
  hardcoding 153;
- ``permissions`` is ``contents: read`` only, ``concurrency`` cancels
  in-progress per workflow+ref, and no step installs a runtime dependency --
  the analyzer is stdlib-only, so a ``pip install`` would be a lie the green
  check then believed.
- the 3.9 floor is pinned to ``ubuntu-24.04`` (#157): the
  ``actions/python-versions`` manifest for 3.9.25 publishes linux x64 builds
  for 22.04 and 24.04 only -- there is no 26.04 build and ``ubuntu-latest``
  now resolves to 26.04, so the leg died in setup-python before any test ran.
  3.12 has 26.04 entries and stays on ``ubuntu-latest``. Bumping 3.9 to 3.10
  would silence this by moving the floor, which is an owner decision;
- the builds checkout fetches full history (``fetch-depth: 0``) and the
  geometry step is presence-safe (#157): in a shallow checkout emit.py has
  no co-change data and writes no ``bridges.json``, and the old bare ``cmp``
  crashed on the missing path. Absent in both builds is a noted pass,
  absent in exactly one is a failure naming the file.

The YAML is read with a small indentation-aware scan, not a parser: PyYAML is
not a dependency of this repository and the suite must run stdlib-only.  The
scan is deliberately narrow -- it looks for the shapes above at the indent
levels this workflow uses, and a workflow restructured past recognition fails
here rather than passing silently, which is the point.
"""

from __future__ import annotations

import os
import re
import unittest

from support import ROOT

WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
TEST_WORKFLOW = os.path.join(WORKFLOWS, "test.yml")
DEPLOY_WORKFLOW = os.path.join(WORKFLOWS, "pages-vllm.yml")

SHA_PIN = re.compile(r"@[0-9a-f]{40}$")
USES = re.compile(r"(?:^|\n)\s*uses:\s*([^\s#]+)")
MAJOR_TAG = re.compile(r"@v\d")


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _new_workflows():
    """Workflow files other than the deploy pipeline (excluded per #124)."""
    found = []
    for name in sorted(os.listdir(WORKFLOWS)):
        if name.endswith((".yml", ".yaml")) and os.path.join(WORKFLOWS, name) != DEPLOY_WORKFLOW:
            found.append(os.path.join(WORKFLOWS, name))
    return found


class TestWorkflowTests(unittest.TestCase):
    def test_a_test_workflow_exists(self):
        self.assertTrue(
            os.path.exists(TEST_WORKFLOW),
            "no .github/workflows/test.yml -- the full gate set (#124) lives there",
        )

    def test_the_new_workflow_triggers_on_pull_request(self):
        text = _read(TEST_WORKFLOW)
        head = text.split("\njobs:")[0]
        self.assertRegex(head, r"(?m)^on:\s*$")
        self.assertIn("pull_request", head)
        self.assertIn("push", head)

    def test_every_use_in_the_new_workflow_is_sha_pinned(self):
        for path in _new_workflows():
            with self.subTest(workflow=os.path.basename(path)):
                text = _read(path)
                uses = USES.findall(text)
                self.assertTrue(uses, "%s has no `uses:` steps to pin" % os.path.basename(path))
                for ref in uses:
                    self.assertRegex(ref, SHA_PIN, "%s is not pinned to a full commit SHA" % ref)
                    self.assertIsNone(MAJOR_TAG.search(ref), "%s is a mutable major tag" % ref)

    def test_no_uses_in_the_new_workflow_matches_a_major_tag(self):
        for path in _new_workflows():
            with self.subTest(workflow=os.path.basename(path)):
                for line in _read(path).splitlines():
                    if "uses:" in line:
                        self.assertIsNone(
                            re.search(r"@v[0-9]+$", line.strip()),
                            "unpinned major tag in %s: %s" % (os.path.basename(path), line.strip()),
                        )

    def test_both_python_floors_run_the_suite(self):
        text = _read(TEST_WORKFLOW)
        self.assertIn("3.9", text)
        self.assertIn("3.12", text)
        self.assertIn("python3 -m unittest discover -s tests -p 'test_*.py'", text)
        # #157: 3.9.25 has no linux x64 build for the current
        # ubuntu-latest (26.04) -- manifests publish 22.04/24.04 only -- so
        # the 3.9 leg carries its own runs-on and the suite job reads it
        # from the matrix. The floor itself must not move to 3.10.
        self.assertIn('python-version: "3.9"', text)
        self.assertIn("runs-on: ubuntu-24.04", text)
        self.assertIn("matrix.runs-on", text)
        self.assertNotIn('"3.10"', text)
        # #157: full history in the builds checkout (emit.py needs it for
        # bridges.json) and a presence-safe geometry step -- absent in
        # both is a noted pass, absent in one is a named failure, never a
        # bare cmp crash on a missing path.
        self.assertIn("fetch-depth: 0", text)
        self.assertIn("compare_file", text)
        self.assertIn("absent in both", text)
        self.assertIn("absent in exactly one", text) or self.assertIn(
            "present in exactly one", text
        )
        self.assertNotIn('cmp "$RUNNER_TEMP/city-plain/bridges.json"', text)

    def test_the_gate_steps_are_present(self):
        text = _read(TEST_WORKFLOW)
        for step in (
            "python3 zion.py selftest --check",
            "python3 zion.py build .",
            "--encrypt",
            "tools/verify_city.mjs",
            "selftest=1",
        ):
            with self.subTest(step=step):
                self.assertIn(step, text)

    def test_the_headless_expected_total_is_derived_not_hardcoded(self):
        text = _read(TEST_WORKFLOW)
        self.assertIn("zion.py selftest", text)
        self.assertNotIn("== 153", text)
        self.assertNotIn("expected.*153", text.lower())

    def test_playwright_browsers_are_cached_on_the_pinned_version(self):
        text = _read(TEST_WORKFLOW)
        self.assertIn("actions/cache@", text)
        self.assertIn('"1.65.2"', text)
        self.assertIn("playwright@${PLAYWRIGHT_VERSION}", text)
        self.assertIn("ms-playwright", text)
        self.assertIn("PLAYWRIGHT_VERSION", text)

    def test_permissions_and_concurrency_are_the_safe_shape(self):
        text = _read(TEST_WORKFLOW)
        self.assertRegex(text, r"permissions:\s*\n\s+contents:\s*read")
        self.assertIn("cancel-in-progress: true", text)
        self.assertIn("github.workflow", text)
        self.assertIn("github.ref", text)

    def test_no_runtime_dependency_is_installed(self):
        text = _read(TEST_WORKFLOW)
        self.assertNotIn("pip install", text)
        self.assertNotIn("pip3 install", text)

    def test_the_test_job_never_checks_out_or_builds_vllm(self):
        text = _read(TEST_WORKFLOW)
        self.assertNotIn("vllm-project", text)
        self.assertNotIn("build vllm", text)

    def test_no_machine_specific_path_is_hardcoded_in_tools(self):
        """#105: ``tools/verify_city.mjs`` resolves Playwright from
        ``$ZION_PLAYWRIGHT`` or a bare ``playwright`` specifier only -- no
        machine-specific home path (the old ``/Users/pvrun/...`` fallback)."""
        tools_dir = os.path.join(ROOT, "tools")
        for name in sorted(os.listdir(tools_dir)):
            path = os.path.join(tools_dir, name)
            if not os.path.isfile(path) or name == "__pycache__":
                continue
            with self.subTest(tool=name):
                text = _read(path)
                self.assertNotIn("/Users/", text)
                self.assertNotRegex(text, r"['\"]/home/[^/'\"]+/")

    def test_verify_city_resolves_playwright_env_first_then_bare(self):
        """#105: resolution order is ``$ZION_PLAYWRIGHT``, then bare
        ``playwright`` -- exactly what ``tools/check.py`` probes."""
        text = _read(os.path.join(ROOT, "tools", "verify_city.mjs"))
        self.assertIn("ZION_PLAYWRIGHT", text)
        self.assertLess(
            text.index("ZION_PLAYWRIGHT"),
            text.index("'playwright'"),
            "ZION_PLAYWRIGHT must be tried before the bare specifier",
        )


if __name__ == "__main__":
    unittest.main()
