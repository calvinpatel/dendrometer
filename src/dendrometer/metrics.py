"""Core morphology metrics (SPEC §4), one compartment at a time (SPEC_V2 §5). Pure: no reads, no writes."""

import numpy as np

from pathlib import Path

from dendrometer.schema import DENDRITE, Metrics, Morphology, Issue
from dendrometer.swc import load_swc, neuron_id_of


def compartment_children(m: Morphology, compartment: int = DENDRITE) -> np.ndarray:
    """How many children of one compartment each point has. Children of any other compartment don't count."""
    is_child = (m.parent_index >= 0) & (m.types == compartment)
    return np.bincount(m.parent_index[is_child], minlength=len(m.parent_index))


def branch_orders(m: Morphology, compartment: int = DENDRITE) -> np.ndarray:
    """Branch order of every point of one compartment (SPEC §2): 0 on a stem, one more past each bifurcation.

    Points of any other compartment get 0. Expects the root at row 0 and parents before children.
    """
    parent = m.parent_index
    in_compartment = m.types == compartment
    is_bifurcation = in_compartment & (compartment_children(m, compartment) >= 2)

    # One forward pass, because parents come first: a point's parent already has its order.
    # A stem's parent is outside the compartment, so the stem keeps order 0.
    order = np.zeros(len(parent), dtype=int)
    for i in range(1, len(parent)):
        p = parent[i]
        if in_compartment[i] and in_compartment[p]:
            order[i] = order[p] + is_bifurcation[p]
    return order


def compute_metrics(m: Morphology, compartment: int = DENDRITE) -> Metrics:
    """Measure one compartment of one neuron (SPEC_V2 §5). The default, dendrite, is v1's behaviour.

    Expects the root at row 0 and parents before children, as the loader and the skeleton converter give.
    """
    parent = m.parent_index
    n = len(parent)
    has_parent = parent >= 0
    in_compartment = m.types == compartment
    if not in_compartment.any():
        return Metrics(
            total_length=0.0, n_stems=0, n_bifurcations=0, n_tips=0, n_branches=0,
            max_branch_order=0, max_path_distance=0.0, max_euclidean_distance=0.0,
        )  # fmt: skip

    # 1. Segment length: distance from each point to its parent (0 for the root).
    #    A segment belongs to the compartment of its child point.
    segment = np.zeros(n)
    segment[has_parent] = np.linalg.norm(m.xyz[has_parent] - m.xyz[parent[has_parent]], axis=1)

    # 2. Children of this compartment that each point has.
    n_children = compartment_children(m, compartment)

    # 3. Point kinds. Every metric counts points of this compartment only.
    #    A stem is a point whose parent is outside the compartment: the soma, or another compartment.
    parent_in_compartment = np.zeros(n, dtype=bool)
    parent_in_compartment[has_parent] = in_compartment[parent[has_parent]]
    is_stem = in_compartment & has_parent & ~parent_in_compartment
    is_bifurcation = in_compartment & (n_children >= 2)
    is_tip = in_compartment & (n_children == 0)

    # 4. Path distance from the soma root: one forward pass, because parents come first.
    #    It runs along the tree, through other compartments where the tree does.
    path = np.zeros(n)
    for i in range(1, n):
        path[i] = path[parent[i]] + segment[i]
    order = branch_orders(m, compartment)

    # 5. Straight-line distance from the soma root.
    euclidean = np.linalg.norm(m.xyz - m.xyz[0], axis=1)

    return Metrics(
        total_length=float(segment[in_compartment].sum()),
        n_stems=int(is_stem.sum()),
        n_bifurcations=int(is_bifurcation.sum()),
        n_tips=int(is_tip.sum()),
        n_branches=int(is_bifurcation.sum() + is_tip.sum()),
        max_branch_order=int(order[in_compartment].max()),
        max_path_distance=float(path[in_compartment].max()),
        max_euclidean_distance=float(euclidean[in_compartment].max()),
    )


def compute_all(swc_dir: Path) -> tuple[dict[str, Metrics], dict[str, list[Issue]]]:
    """Measure every SWC file in a folder.

    Returns metrics by neuron id, and issues by neuron id for the files that had any.
    A file with a fatal issue gets issues but no metrics, and never stops the run.
    """
    metrics: dict[str, Metrics] = {}
    issues: dict[str, list[Issue]] = {}
    for path in sorted(swc_dir.glob("*.swc")):
        result = load_swc(path)
        neuron_id = neuron_id_of(path)
        if result.issues:
            issues[neuron_id] = result.issues
        if result.morphology is not None:
            metrics[neuron_id] = compute_metrics(result.morphology)
    return metrics, issues