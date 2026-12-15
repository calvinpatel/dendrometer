"""Data types shared by every module. Imports nothing else from the project."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import numpy as np

SOMA = 1
AXON = 2
DENDRITE = 3


class IssueCode(StrEnum):
    # Fatal: the file can't be measured
    NO_ROOT = "NO_ROOT"
    MULTIPLE_ROOTS = "MULTIPLE_ROOTS"
    UNPARSEABLE_ROW = "UNPARSEABLE_ROW"
    DUPLICATE_ID = "DUPLICATE_ID"
    MISSING_PARENT = "MISSING_PARENT"
    DISCONNECTED = "DISCONNECTED"
    NO_DENDRITE = "NO_DENDRITE"
    # Warning: reported, and the file is still measured
    UNSORTED_IDS = "UNSORTED_IDS"
    NONPOSITIVE_RADIUS = "NONPOSITIVE_RADIUS"
    UNKNOWN_TYPE = "UNKNOWN_TYPE"
    MULTIFURCATION = "MULTIFURCATION"
    DUPLICATE_POINT = "DUPLICATE_POINT"
    DENDRITE_UNDER_AXON = "DENDRITE_UNDER_AXON"


FATAL_CODES = frozenset({
    IssueCode.NO_ROOT,
    IssueCode.MULTIPLE_ROOTS,
    IssueCode.UNPARSEABLE_ROW,
    IssueCode.DUPLICATE_ID,
    IssueCode.MISSING_PARENT,
    IssueCode.DISCONNECTED,
    IssueCode.NO_DENDRITE,
})


@dataclass(frozen=True, eq=False)
class Morphology:
    neuron_id: str
    xyz: np.ndarray             # (n, 3) float, µm
    radius: np.ndarray          # (n,)  float, µm
    types: np.ndarray           # (n,)  int, SWC type codes
    parent_index: np.ndarray    # (n,)  int, row index of parent; -1 for root


@dataclass(frozen=True)
class Issue:
    code: str                   # an IssueCode value, e.g. "MULTIPLE_ROOTS"
    detail: str


@dataclass(frozen=True)
class LoadResult:
    path: Path
    morphology: Morphology | None   # None when the file is unusable
    issues: list[Issue]


@dataclass(frozen=True)
class Metrics:
    total_length: float             # µm
    n_stems: int
    n_bifurcations: int
    n_tips: int
    n_branches: int
    max_branch_order: int
    max_path_distance: float        # µm
    max_euclidean_distance: float   # µm


@dataclass(frozen=True)
class CohortCell:
    """One row of data/microns/cohort.csv: a cell and its root id at each release (SPEC_V2 §3.3)."""
    nucleus_id: int
    root_id_v117: str       # root ids have 18 digits and stay strings
    root_id_v1926: str
    strategy_dendrite: str
    strategy_axon: str


@dataclass(frozen=True, eq=False)
class ShollProfile:
    step_um: float
    radii: np.ndarray       # (k,) float, µm: step, 2·step, …
    crossings: np.ndarray   # (k,) int


@dataclass(frozen=True)
class Comparison:
    """One feature compared between D1 and D2 neurons (SPEC §5, Tier 4)."""
    feature: str
    n_d1: int
    n_d2: int
    percent_change: float   # (mean D2 − mean D1) / mean D1 × 100
    f_statistic: float
    p_value: float
    p_adjusted: float       # Bonferroni: p × number of features tested, capped at 1
    significant: bool            # p_adjusted < 0.05


@dataclass(frozen=True)
class GroupSummary:
    """The differences on one metric across one group of cells (SPEC_V2 §6). Differences are in percent."""
    compartment: str                     # "dendrite" or "axon"
    strategy: str                        # how that compartment was corrected, e.g. "dendrite_extended"
    metric: str
    n_cells: int                         # cells with a difference
    n_undefined: int                     # cells left out because their difference is undefined
    median: float | None            # None when no cell has a difference
    q1: float | None                # the quartiles: a quarter of the cells are below q1, a quarter above q3
    q3: float | None
    share_zero: float | None        # share of cells, 0 to 1, with a difference under 1e-6 % in size
    share_beyond_5: float | None    # share of cells, 0 to 1, more than 5 % away from zero