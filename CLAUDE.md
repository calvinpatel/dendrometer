# Dendrometer

`docs/SPEC.md` says what to build. This file says how to work here.

## Commands

- `uv sync` installs everything.
- `uv run pytest` runs the tests.
- `uv run python scripts/fetch_snapshot.py` downloads the snapshot and reference tables. It is slow; run it once.
- `uv run dendrometer run` rebuilds the results from the snapshot.

## Working with Cal

- Cal primarily writes the code. Help when asked, at the size asked: a plan, a scaffold, or the full code.
- Done means the tests for that change pass.
- Group related changes into one commit, with a conventional commit message.
- Noticed something outside the task? Add one line to `LATER.md` and keep going. Stop only if it would make a result wrong or block the task.
- Don't open issues or create tracking files.
- Change the spec only when the build proves it wrong. Edit it in place and add one line to `docs/SPEC_CHANGELOG.md`.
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
