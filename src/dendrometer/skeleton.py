"""MICrONS skeleton → Morphology, and Morphology → SWC file (SPEC_V2 §4).

Nothing here reads a file, and `write_swc` is the only function that writes one.
"""

from collections.abc import Mapping
from typing import Any

from pathlib import Path

import numpy as np

from dendrometer.schema import AXON, DENDRITE, SOMA, Issue, IssueCode, Morphology

NM_PER_UM = 1000.0


def skeleton_to_morphology(sk: Mapping[str, Any], neuron_id: str) -> tuple[Morphology, list[Issue]]:
    """Turn one cached skeleton into a Morphology: soma in row 0, parents before children, micrometres.

    `sk` holds `vertices` (n, 3) and `radius` (n,) in nanometres, `edges` (e, 2) as row
    numbers, `compartment` (n,) as SWC type codes, and `root`, the row of the soma point.
    Raises ValueError when the root is not a soma point or the skeleton is in more than one piece.
    """
    vertices = np.asarray(sk["vertices"], dtype=float)
    edges = np.asarray(sk["edges"], dtype=int).reshape(-1, 2)
    radius = np.asarray(sk["radius"], dtype=float)
    compartment = np.asarray(sk["compartment"], dtype=int)
    root = int(sk["root"])
    n = len(vertices)

    # 1. The walk starts at the soma, so the root has to be one.
    if compartment[root] != SOMA:
        raise ValueError(
            f"{neuron_id}: the root (row {root}) has compartment {compartment[root]}, not soma; nothing to measure from"
        )

    # 2. Walk outward from the soma. Each point's parent is the point it was reached from.
    order, old_parent = _walk(root, edges, n)
    if len(order) != n:
        raise ValueError(f"{neuron_id}: more than one piece; the walk from the soma reached {len(order)} of {n} points")

    # 3. Put the rows in walk order, and point each parent link at the parent's new row.
    old_rows = np.array(order)
    new_row = np.empty(n, dtype=int)
    new_row[old_rows] = np.arange(n)  # new_row[old position] = new position
    parent_index = new_row[old_parent[old_rows]]
    parent_index[0] = -1  # the soma has no parent; the line above gave it a placeholder

    # 4. Nanometres to micrometres. Coordinates stay in the dataset's frame.
    morphology = Morphology(
        neuron_id=neuron_id,
        xyz=vertices[old_rows] / NM_PER_UM,
        radius=radius[old_rows] / NM_PER_UM,
        types=compartment[old_rows],
        parent_index=parent_index,
    )
    return morphology, compartment_issues(morphology)


def write_swc(m: Morphology, path: Path) -> None:
    """Write a Morphology as an SWC file: one row per point, ids from 1 in row order.

    Every number is written in full, so reading the file back gives the same coordinates.
    A missing radius (NaN) is written as 0, because an SWC row can't hold NaN.
    """
    radius = np.where(np.isnan(m.radius), 0.0, m.radius)
    lines = [f"# {m.neuron_id}", "# id type x y z radius parent"]
    rows = zip(m.types.tolist(), m.xyz.tolist(), radius.tolist(), m.parent_index.tolist())
    for row, (swc_type, (x, y, z), r, parent) in enumerate(rows):
        parent_id = -1 if parent < 0 else parent + 1
        lines.append(f"{row + 1} {swc_type} {x!r} {y!r} {z!r} {r!r} {parent_id}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def compartment_issues(m: Morphology) -> list[Issue]:
    """Warnings about how the compartments sit on the tree. Each is reported once, with a count."""
    parent = m.parent_index
    has_parent = parent >= 0
    parent_type = np.full(len(parent), -1)
    parent_type[has_parent] = m.types[parent[has_parent]]

    # A branch point is counted within one compartment, so only children of the point's own type count here.
    same_type = has_parent & (parent_type == m.types)
    n_children = np.bincount(parent[same_type], minlength=len(parent))
    n_multi = int(((m.types != SOMA) & (n_children >= 3)).sum())
    n_under_axon = int(((m.types == DENDRITE) & (parent_type == AXON)).sum())

    issues = []
    if n_multi:
        issues.append(Issue(
            IssueCode.MULTIFURCATION,
            f"{n_multi} points with 3 or more children of their own compartment",
        ))
    if n_under_axon:
        issues.append(Issue(
            IssueCode.DENDRITE_UNDER_AXON,
            f"{n_under_axon} dendrite points whose parent is an axon point",
        ))
    return issues


def _walk(root: int, edges: np.ndarray, n: int) -> tuple[list[int], np.ndarray]:
    """Rows reachable from `root` over the edges, root first, and each row's parent row (-1 if none).

    An edge can be written in either direction, so every edge is followed both ways.
    """
    neighbours: list[list[int]] = [[] for _ in range(n)]
    for a, b in edges.tolist():
        neighbours[a].append(b)
        neighbours[b].append(a)

    parent = np.full(n, -1)
    seen = [False] * n
    seen[root] = True
    order = [root]
    i = 0
    while i < len(order):
        here = order[i]
        for there in neighbours[here]:
            if not seen[there]:
                seen[there] = True
                parent[there] = here
                order.append(there)
        i += 1
    return order, parent