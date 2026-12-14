"""Build the committed MICrONS fixture set from the cache (SPEC_V2 §3.5, §7).

Copies both skeletons of the six cells in SPEC_V2 §7's reference table out of
data/microns/skeletons/, unmodified, into data/fixtures/microns/skeletons/.
Run it after scripts/fetch_microns.py:

    uv run python scripts/make_microns_fixtures.py
"""

import csv
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
MICRONS_DIR = ROOT / "data" / "microns"
FIXTURES_DIR = ROOT / "data" / "fixtures" / "microns"

# The six cells of the reference table in SPEC_V2 §7, by nucleus id.
FIXTURE_NUCLEI = [269247, 269485, 324332, 517898, 588839, 588983]


def fixture_roots(cohort_path: Path) -> list[str]:
    """Both root ids of each fixture cell, as cohort.csv has them. They stay strings."""
    with cohort_path.open(newline="") as f:
        cells = {int(row["nucleus_id"]): row for row in csv.DictReader(f)}
    roots = []
    for nucleus_id in FIXTURE_NUCLEI:
        roots += [cells[nucleus_id]["root_id_v117"], cells[nucleus_id]["root_id_v1926"]]
    return roots


def main() -> int:
    roots = fixture_roots(MICRONS_DIR / "cohort.csv")
    missing = [root_id for root_id in roots if not (MICRONS_DIR / "skeletons" / f"{root_id}.npz").exists()]
    if missing:
        print(f"{len(missing)} skeletons are not in the cache; run scripts/fetch_microns.py first: {missing}")
        return 1

    out = FIXTURES_DIR / "skeletons"
    out.mkdir(parents=True, exist_ok=True)
    for root_id in roots:
        shutil.copyfile(MICRONS_DIR / "skeletons" / f"{root_id}.npz", out / f"{root_id}.npz")
    print(f"copied {len(roots)} skeletons to {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
