"""Build the committed fixture set from the snapshot (SPEC §3.2).

Copies about 20 standardized SWC files and their NeuroMorpho measurements out
of the snapshot, unmodified, and writes the lab's eight values for the neurons
that also have an original file. The original files themselves are downloaded
by hand and placed in data/fixtures/original/ before this runs.
"""

import shutil
import sys
from pathlib import Path

import pandas as pd

from dendrometer.reference import (
    SNAPSHOT_EXCLUDED,
    cohort,
    load_lab_table,
    neuromorpho_name,
)

ROOT = Path(__file__).parent.parent
REFERENCE_DIR = ROOT / "data" / "reference"
SNAPSHOT_DIR = ROOT / "data" / "snapshot"
FIXTURES_DIR = ROOT / "data" / "fixtures"

# Neurons whose original files were downloaded by hand from NeuroMorpho.Org.
WITH_ORIGINALS = [
    "154_TME07-1_30x_Str_01B_xyz-3898-10758-110",
    "318_TME07-1_30x_Str_02B_xyz-6466-12196-12",
]

# The lab's columns for the eight metrics Dendrometer computes (SPEC §4).
LAB_COLUMNS = [
    "Length",
    "N_stems",
    "N_bifs",
    "N_tips",
    "N_branch",
    "Branch_Order",
    "Max_PathDistance",
    "Max_EucDistance",
]


def choose(lab: pd.DataFrame) -> list[str]:
    """18 cohort neurons by rule, plus the neurons that have original files.

    The rule: for each type in each subregion, the neurons with the smallest,
    median, and largest total length.
    """
    candidates = cohort(lab)
    candidates = candidates[~candidates["file_path"].isin(SNAPSHOT_EXCLUDED)]

    chosen = set(WITH_ORIGINALS)
    for _, group in candidates.groupby(["Type", "Striatal.Subregion"]):
        by_length = group.sort_values(["Length", "file_path"])
        for position in (0, len(by_length) // 2, len(by_length) - 1):
            chosen.add(by_length["file_path"].iloc[position])
    return sorted(chosen)


def main() -> int:
    lab = load_lab_table(REFERENCE_DIR)
    chosen = choose(lab)

    for folder in ("standardized", "measurements", "original"):
        (FIXTURES_DIR / folder).mkdir(parents=True, exist_ok=True)

    for lab_id in chosen:
        name = neuromorpho_name(lab_id)
        shutil.copyfile(
            SNAPSHOT_DIR / "swc" / f"{name}.CNG.swc",
            FIXTURES_DIR / "standardized" / f"{name}.CNG.swc",
        )
        shutil.copyfile(
            SNAPSHOT_DIR / "measurements" / f"{name}.json",
            FIXTURES_DIR / "measurements" / f"{name}.json",
        )

    lab_values = lab[lab["file_path"].isin(WITH_ORIGINALS)][["file_path", *LAB_COLUMNS]]
    lab_values.to_csv(FIXTURES_DIR / "lab_values.csv", index=False, lineterminator="\n")

    print(f"{len(chosen)} neurons copied into {FIXTURES_DIR.relative_to(ROOT)}:")
    for lab_id in chosen:
        print("  ", lab_id)

    missing = [
        neuromorpho_name(lab_id)
        for lab_id in WITH_ORIGINALS
        if not (FIXTURES_DIR / "original" / f"{neuromorpho_name(lab_id)}.swc").exists()
    ]
    for name in missing:
        print(f"original file not found: data/fixtures/original/{name}.swc")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
