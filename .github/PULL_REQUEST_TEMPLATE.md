Refs #

## What and why

<!-- One issue per commit. Say what changed and why, in 1-2 sentences. -->

## Evidence (required)

Paste the commands you ran, each with its exit code. A green claim without
the command and exit code is not evidence.

- [ ] Full suite: `python3 tools/run_tests.py -j 8` (or
      `python3 -m unittest discover -s tests -p 'test_*.py'`) — exit code:
- [ ] `python3 zion.py selftest --check` — exit code:
- [ ] If the change adds/removes tests or moves a figure:
      `python3 tools/sync_doc_numbers.py` run and the figures updated in the
      same commit (README.md / CLAUDE.md, and docs/* where they quote the
      suite size) — exit code:
- [ ] If emit/crypto/output changed: plain and `--encrypt` builds of this
      repo done, geometry identical, leak probe clean — exit codes:
- [ ] If the viewer changed: `tools/verify_city.mjs` run (0 red states),
      headless self-test `total` equals the derived total from
      `python3 zion.py selftest`, and screenshots at 1280px and 390px
      looked at and attached — exit codes:

## Hygiene

- [ ] No `vendor/`, `.improve/`, or generated output (built cities) staged.
- [ ] No check weakened; any figure the change moved is updated above.
