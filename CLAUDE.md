# Dendrometer

`docs/SPEC.md` (v1) and `docs/SPEC_V2.md` (v2, MICrONS) say what to build. This file says how to work here.

## Commands

- `uv sync` installs everything.
- `uv run pytest` runs the tests.
- `uv run python scripts/fetch_snapshot.py` downloads the snapshot and reference tables. It is slow; run it once.
- `uv run dendrometer run` rebuilds the results from the snapshot.
- `uv run scripts/fetch_microns.py` builds the MICrONS cohort table and skeleton cache. It needs a MICrONS token and is slow; run it once. There is no `python` in that command (see below).
- `uv run dendrometer microns` rebuilds `results/microns/` from the MICrONS cache: one result file per cell, the cohort table, the group summaries, the Tier 5 to 7 report, and the skeletons of the cells the viewer can draw.

## Working with Cal

- Cal primarily writes the code. Help when asked, at the size asked: a plan, a scaffold, or the full code.
- Done means the tests for that change pass.
- Group related changes into one commit, with a conventional commit message.
- Noticed something outside the task? Add one line to `LATER.md` and keep going. Stop only if it would make a result wrong or block the task.
- Don't open issues or create tracking files.
- Change the spec only when the build proves it wrong. Edit it in place and add one line to that spec's changelog (`docs/SPEC_CHANGELOG.md` or `docs/SPEC_V2_CHANGELOG.md`).
- These are defaults. If one is in the way, say so in a line and do the sensible thing.

## Easy to get wrong

- The soma is three points. Count dendrite points only, or stems and tips each come out two too high.
- Total length and path distance include each stem's first segment, from the soma root.
- Every distance is measured from the soma root.
- Branch order starts at 0 for stems.
- The snapshot holds NeuroMorpho's standardized files. They match NeuroMorpho's measurements but not always the lab's table: about 4% of neurons differ in a count, and a few differ a lot in length. That gap is in the files and is expected; don't tune the metrics to close it.
- Tests never touch the network. Tests that need the full data skip when it's absent, as it is in CI.
- Never commit anything from `data/reference/`. The lab's tables and the paper's workbooks have no license that allows it.
- The fetch script uses NeuroMorpho's API and direct file URLs only, sends a named User-Agent, and waits between requests. It never requests a `.jsp` page, which gets the client blocked.

## Easy to get wrong in v2 (MICrONS)

- The soma is one point, not three, and it is the last row of a cached skeleton. Rows come in no order, and the metrics expect the root first with parents before children. Convert a skeleton (SPEC_V2 §4) before measuring it.
- Cached skeletons are in nanometres. A `Morphology` is in micrometres.
- Root ids are 18 digits, and a float or a JavaScript number rounds them. Keep them as strings: when reading `cohort.csv`, in result files and in the API. Nucleus ids are integers, and they are what follows a cell across releases.
- Always name the release (117 or 1926) and skeleton version 4. A client without a release silently uses the newest.
- For the comparison, v117 is measured with v1926's compartment labels carried over, not with its own. The reference table in SPEC_V2 §7 is the one place that uses v117's own.
- Nine cohort cells have a one-point v117 skeleton. They are counted, not measured: 2,167 cells in the cohort, 2,158 measured.
- `scripts/fetch_microns.py` is the only file that imports caveclient, and it imports nothing from `dendrometer`. `uv run scripts/fetch_microns.py` runs it in its own environment. `uv run python scripts/fetch_microns.py` uses the project's, which has no caveclient. Its dependencies stay out of `pyproject.toml`.
- Never commit the cache: `skeletons/`, `tables/` and `service_swc/` under `data/microns/`. Only `cohort.csv`, `manifest.csv` and `failures.csv` are committed there. The token never goes in the repo, CI or the image.
- v1's tests must keep passing without being edited.
- Write "the first public release" for v117, not "uncorrected", and "the reference" for v1926, not "the truth".