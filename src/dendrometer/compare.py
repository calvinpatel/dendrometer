"""Two versions of one cell, and the cohort summarized by group (SPEC_V2 §5, §6). Pure: no reads, no writes."""

import numpy as np
from scipy.spatial import cKDTree

from collections.abc import Iterable, Mapping
from dataclasses import asdict, fields
from typing import Any

from dendrometer.schema import AXON, DENDRITE, SOMA, GroupSummary, Metrics, Morphology

MATCHING_DISTANCE_UM = 0.5
ZERO_UNDER_PERCENT = 1e-6  # a difference smaller than this counts as zero
FAR_OVER_PERCENT = 5.0     # a difference larger than this, either way, counts as far from zero


def nearest(from_xyz: np.ndarray, to_xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each point of `from_xyz`: the distance to its nearest point of `to_xyz`, and that point's row."""
    distance, row = cKDTree(to_xyz).query(from_xyz)
    return distance, row


def carry_labels(old: Morphology, new: Morphology, distance_um: float = MATCHING_DISTANCE_UM) -> Morphology:
    """`old` with compartment codes carried over from `new`, a later version of the same cell.

    Both must have the soma at row 0 and parents before children, in the same coordinate frame.
    """
    # 1. A kept point is an old point with a new point within the matching distance.
    #    It takes that point's code.
    distance, row = nearest(old.xyz, new.xyz)
    kept = distance <= distance_um
    types = np.zeros(len(old.types), dtype=int)
    types[kept] = new.types[row[kept]]

    # 2. Any other point takes the code of the nearest kept point on its way to the soma.
    #    Parents come first, so by the time a point is reached its parent's code is settled.
    types[0] = SOMA
    for i in np.flatnonzero(~kept).tolist():
        if i > 0:
            types[i] = types[old.parent_index[i]]

    # 3. The soma code is never carried: only the old soma point keeps it.
    types[types == SOMA] = DENDRITE
    types[0] = SOMA

    return Morphology(old.neuron_id, old.xyz, old.radius, types, old.parent_index)


def matched_points(m: Morphology, other: Morphology, distance_um: float = MATCHING_DISTANCE_UM) -> np.ndarray:
    """True for each point of `m` that has a point of `other` within the matching distance (SPEC_V2 §6).

    The rest are the points added_length and removed_length count: at v1926 they are added, at v117 removed.
    """
    distance, _ = nearest(m.xyz, other.xyz)
    return distance <= distance_um


def difference(old: float, new: float) -> float | None:
    """How far the old value was from the new one, in percent of the new one (SPEC_V2 §6).

    Negative means the old cell had less. Zero when both are zero. None when only the new
    value is zero: there is nothing to take a percentage of.
    """
    if new == 0:
        return 0.0 if old == 0 else None
    return (old - new) / new * 100


def metric_differences(old: Metrics, new: Metrics) -> dict[str, float | None]:
    """The difference on each of the eight metrics, keyed by the metric's name."""
    new_values = asdict(new)
    return {name: difference(value, new_values[name]) for name, value in asdict(old).items()}


def added_length(old: Morphology, new: Morphology, distance_um: float = MATCHING_DISTANCE_UM) -> dict[str, float]:
    """Length in `new` that `old` did not have, in µm: {"total", "dendrite", "axon"}.

    A new point is added when no old point lies within the matching distance. Its segment
    counts toward the compartment of the point's own code in `new`.
    """
    distance, _ = nearest(new.xyz, old.xyz)
    return _length_by_compartment(new, distance > distance_um)


def removed_length(old: Morphology, new: Morphology, distance_um: float = MATCHING_DISTANCE_UM) -> dict[str, float]:
    """Length in `old` that `new` no longer has, in µm: {"total", "dendrite", "axon"}.

    An old point is removed when no new point lies within the matching distance. Its segment
    counts toward the compartment of its carried code, so the codes `old` came with are not used.
    """
    distance, _ = nearest(old.xyz, new.xyz)
    return _length_by_compartment(carry_labels(old, new, distance_um), distance > distance_um)


def _length_by_compartment(m: Morphology, chosen: np.ndarray) -> dict[str, float]:
    """The summed length of the segments whose child point is chosen: in total, and by the child's code."""
    has_parent = m.parent_index >= 0
    segment = np.zeros(len(m.parent_index))
    segment[has_parent] = np.linalg.norm(m.xyz[has_parent] - m.xyz[m.parent_index[has_parent]], axis=1)
    return {
        "total": float(segment[chosen].sum()),
        "dendrite": float(segment[chosen & (m.types == DENDRITE)].sum()),
        "axon": float(segment[chosen & (m.types == AXON)].sum()),
    }


def summarize(compartment: str, strategy: str, metric: str, differences: Iterable[float | None]) -> GroupSummary:
    """One group's differences on one metric, summarized. Undefined differences are left out and counted."""
    found = list(differences)
    values = np.array([d for d in found if d is not None], dtype=float)
    n_undefined = len(found) - len(values)
    if len(values) == 0:
        return GroupSummary(compartment, strategy, metric, 0, n_undefined, None, None, None, None, None)

    q1, median, q3 = np.percentile(values, [25, 50, 75])
    size = np.abs(values)
    return GroupSummary(
        compartment, strategy, metric,
        n_cells=len(values),
        n_undefined=n_undefined,
        median=float(median),
        q1=float(q1),
        q3=float(q3),
        share_zero=float((size < ZERO_UNDER_PERCENT).mean()),
        share_beyond_5=float((size > FAR_OVER_PERCENT).mean()),
    )  # fmt: skip


def summary_cells(results: Iterable[Mapping[str, Any]], compartment: str) -> list[Mapping[str, Any]]:
    """The measured cells that one compartment's summaries cover (SPEC_V2 §6).

    Dendrite: every measured cell. Axon: leaves out cells with axon strategy `none`, and cells
    with no axon at v1926, which would show as a difference of zero.
    """
    measured = [r for r in results if r["status"] == "ok"]
    if compartment != "axon":
        return measured
    # A compartment with any points has at least one tip, so no tips means no axon points.
    return [r for r in measured if r["strategy_axon"] != "none" and r["metrics"]["v1926"]["axon"]["n_tips"] > 0]


def group_summaries(results: Iterable[Mapping[str, Any]]) -> list[GroupSummary]:
    """Every metric summarized by group, from the per-cell results (SPEC_V2 §6).

    Dendrite metrics are grouped by dendrite strategy, and axon metrics by axon strategy.
    One row per compartment, strategy and metric, with strategies in alphabetical order.
    """
    results = list(results)
    metric_names = [field.name for field in fields(Metrics)]
    summaries = []
    for compartment in ("dendrite", "axon"):
        cells = summary_cells(results, compartment)
        key = f"strategy_{compartment}"
        for strategy in sorted({r[key] for r in cells}):
            group = [r for r in cells if r[key] == strategy]
            for metric in metric_names:
                differences = [r["differences"][compartment][metric] for r in group]
                summaries.append(summarize(compartment, strategy, metric, differences))
    return summaries