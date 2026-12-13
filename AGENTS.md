# AGENTS.md

This file is a pointer, not a copy. **[`CLAUDE.md`](CLAUDE.md) is authoritative
and must be read first** before changing anything in this repository; when the
two disagree, `CLAUDE.md` wins. It holds the architecture, the commands, and
the invariants below in full — do not duplicate its figures here, because
copied counts are exactly what rots (the suite size, the self-test totals and
the legend/column counts all live only where the gates derive them).

## Key invariants not to re-litigate

Short forms only; the reasoning and the measurements are in the
`## Key invariants to preserve` section of [`CLAUDE.md`](CLAUDE.md).

- Building height is **logical lines / rows, never bytes on disk**
  (`CLAUDE.md`: "Building height is always logical source lines").
- Level of detail is a camera function with **three tiers** (`near`/`mid`/`far`),
  budgeted per district (`CLAUDE.md`: "three LOD tiers, not two").
- `INDEX_COLUMNS` and the flag bits are **append-only**; the frozen column
  prefix and the sign-extending bit are never renumbered or reused
  (`CLAUDE.md`: "`INDEX_COLUMNS` and `FLAG_*` are append-only").
- The viewer **never re-derives** `manifest.harbour` or `manifest.streetNames`;
  the analyzer owns that geometry (`CLAUDE.md`: "the analyzer owns their geometry").
- **Standard library only, Python 3.9 floor** (`CLAUDE.md`: "Pure Python
  standard library"); no third-party runtime dependency.
- **No npm, bundler, or CDN** — vanilla JS plus the vendored `three.js`, no
  build step (`CLAUDE.md`: "no build step, no `npm`/`node_modules`").
- **Never weaken a check to make it pass**; a figure that moves the docs is
  re-derived from the tree, not re-typed (`CLAUDE.md`: "Those numbers are
  derived, not asserted").
- Geometry is byte-identical between plain and encrypted builds; only labels
  and text change under `--encrypt` (`CLAUDE.md`: "Geometry must stay
  byte-identical between plain and encrypted builds").

If a change seems to require breaking one of these, read the full bullet in
[`CLAUDE.md`](CLAUDE.md) first — most of them exist because the obvious fix
already shipped once and was wrong.
