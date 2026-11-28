"""The lab's reference tables and the analysis cohort (SPEC §3.4)."""

from pathlib import Path

import pandas as pd
import re
from typing import NamedTuple

LAB_TABLE = "morpho_2466CPneurons_with_community.csv"
DEPTH_TABLE = "2466CPneurons_with_standardized_z.csv"
CP_SUBREGIONS = ("CPr", "CPi", "CPc")
MIN_STANDARDIZED_Z = 0.3

WORKBOOK = "41593_2025_2085_MOESM13_ESM.xlsx"
LINKS_SHEET = "reconstruction_repository_links"

# Lab neurons the snapshot leaves out, with the reason (SPEC §3.2).
SNAPSHOT_EXCLUDED = {
    "1192_TME07-1_30x_Str_06B_xyz-5091-4511-103":
        "NeuroMorpho holds it as two reconstructions (_a and _b); neither matches the lab's row",
}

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


class NeuronKey(NamedTuple):
    index: int
    brain: str
    section: str
    x: int
    y: int
    z: int


_NEURON_ID = re.compile(
    r"(\d+)_"                # index
    r"(?:TME)?(\d+-\d+)_"    # brain, with or without the TME prefix
    r"\d+x_"                 # magnification (30x), not kept
    r"(?:Str_)?"             # Str_, if present
    r"([^_]+)_"              # section
    r"(?:xyz-(\d+)-(\d+)-(\d+)|x(\d+)_y(\d+)_z(\d+))"  # coordinates, either form
)

def parse_neuron_id(text: str) -> NeuronKey:
    """Read a neuron ID in the lab, NeuroMorpho or BIL form. Raises ValueError if it is none of them."""
    name = text.rsplit("/", 1)[-1].removesuffix(".swc").removesuffix(".CNG")
    match = _NEURON_ID.fullmatch(name)
    if match is None:
        raise ValueError(f"not a neuron ID: {text!r}")
    index, brain, section, *coords = match.groups()
    x, y, z = (int(c) for c in coords if c is not None)
    return NeuronKey(int(index), "TME" + brain, section, x, y, z)


def load_reconstruction_links(reference_dir: Path) -> pd.DataFrame:
    """The paper's list of P56 reconstructions and where each one is deposited."""
    links = pd.read_excel(reference_dir / WORKBOOK, sheet_name=LINKS_SHEET)
    return links[links["Age"] == "P56"]


def neuromorpho_name(lab_id: str) -> str:
    """The lab's ID as NeuroMorpho.Org writes it: TME and _Str removed."""
    return lab_id.replace("_TME", "_", 1).replace("_Str_", "_", 1)