"""The lab's reference tables and the analysis cohort (SPEC §3.4)."""

from pathlib import Path

import pandas as pd

LAB_TABLE = "morpho_2466CPneurons_with_community.csv"
DEPTH_TABLE = "2466CPneurons_with_standardized_z.csv"
CP_SUBREGIONS = ("CPr", "CPi", "CPc")
MIN_STANDARDIZED_Z = 0.3


def load_lab_table(reference_dir: Path) -> pd.DataFrame:
    """The lab's table with standardized_z joined on: one row per neuron."""
    lab = pd.read_csv(reference_dir / LAB_TABLE, encoding="utf-8-sig")
    depth = pd.read_csv(reference_dir / DEPTH_TABLE, encoding="utf-8-sig")
    return pd.merge(lab, depth, on="file_path", validate="one_to_one")

def cohort(lab: pd.DataFrame) -> pd.DataFrame:
    """CP neurons with surface neurons removed."""
    in_cp = lab["Striatal.Subregion"].isin(CP_SUBREGIONS)
    not_surface = lab["standardized_z"] >= MIN_STANDARDIZED_Z
    return lab[in_cp & not_surface]