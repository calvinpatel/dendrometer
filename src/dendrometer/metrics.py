"""Core morphology metrics (SPEC §4). Pure: no reads, no writes."""

import numpy as np

from pathlib import Path

from dendrometer.schema import DENDRITE, SOMA, Metrics, Morphology, Issue
from dendrometer.swc import load_swc, neuron_id_of

def compute_metrics(m: Morphology) -> Metrics:
    """Measure one neuron. Expects a loader-built Morphology: root at row 0, parents before children."""
    parent = m.parent_index
    n = len(parent)
    has_parent = parent >= 0
    is_dendrite = m.types == DENDRITE

    # 1. Segment length: distance from each point to its parent (0 for the root).
    segment = np.zeros(n)
    segment[has_parent] = np.linalg.norm(m.xyz[has_parent] - m.xyz[parent[has_parent]], axis=1)

    # 2. Dendrite children of each point.
    n_children = np.bincount(parent[has_parent & is_dendrite], minlength=n)

    # 3. Point kinds. Every metric counts dendrite points only.
    parent_is_soma = np.zeros(n, dtype=bool)
    parent_is_soma[has_parent] = m.types[parent[has_parent]] == SOMA
    is_stem = is_dendrite & parent_is_soma
    is_bifurcation = is_dendrite & (n_children >= 2)
    is_tip = is_dendrite & (n_children == 0)

    # 4. Path distance and branch order: one forward pass, because parents come first.
    path = np.zeros(n)
    order = np.zeros(n, dtype=int)
    for i in range(1, n):
        p = parent[i]
        path[i] = path[p] + segment[i]
        if is_dendrite[i] & is_dendrite[p]:
            order[i] = order[p] + (1 if is_bifurcation[p] else 0)

    # 5. Straight-line distance from the soma root.
    euclidean = np.linalg.norm(m.xyz - m.xyz[0], axis=1)

    return Metrics(
        total_length=float(segment[is_dendrite].sum()),
        n_stems=int(is_stem.sum()),
        n_bifurcations=int(is_bifurcation.sum()),
        n_tips=int(is_tip.sum()),
        n_branches=int(is_bifurcation.sum() + is_tip.sum()),
        max_branch_order=int(order[is_dendrite].max()),
        max_path_distance=float(path[is_dendrite].max()),
        max_euclidean_distance=float(euclidean[is_dendrite].max()),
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