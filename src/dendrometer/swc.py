"""Parse and validate SWC files. Pure: reads, never writes."""

import math
from pathlib import Path

import numpy as np

from dendrometer.schema import DENDRITE, FATAL_CODES, Issue, IssueCode, LoadResult, Morphology, SOMA


def load_swc(path: Path) -> LoadResult:
    """Read one SWC file. Problems come back as issues, not exceptions."""
    text = path.read_text(encoding="utf-8", errors="replace")
    morphology, issues = parse_swc(text, neuron_id_of(path))
    return LoadResult(path=path, morphology=morphology, issues=issues)


def parse_swc(text: str, neuron_id: str) -> tuple[Morphology | None, list[Issue]]:
    """Turn SWC text into a Morphology."""
    issues: list[Issue] = []

    # 1. Rows: skip blank lines and comments; a row that won't parse is an issue.
    rows = []
    bad_lines = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        row = _parse_row(line)
        if row is None:
            bad_lines.append(line_number)
        else:
            rows.append(row)
    if bad_lines:
        issues.append(Issue(
            IssueCode.UNPARSEABLE_ROW,
            f"{len(bad_lines)} rows; first at line {bad_lines[0]}",
        ))

    ids = [r[0] for r in rows]
    parents = [r[6] for r in rows]

    # 2. Ids, roots and parents.
    row_of: dict[int, int] = {}
    repeated = []
    for row, swc_id in enumerate(ids):
        if swc_id in row_of:
            repeated.append(swc_id)
        else:
            row_of[swc_id] = row
    if repeated:
        issues.append(Issue(
            IssueCode.DUPLICATE_ID,
            f"{len(repeated)} repeated ids; first is {repeated[0]}",
        ))

    n_roots = parents.count(-1)
    if n_roots == 0:
        issues.append(Issue(IssueCode.NO_ROOT,
                            "no root has parent -1",
        ))
    elif n_roots > 1:
        issues.append(Issue(IssueCode.MULTIPLE_ROOTS,
                            f"{n_roots} rows have parent -1",
        ))

    missing = [p for p in parents if p != -1 and p not in row_of]
    if missing:
        issues.append(Issue(
            IssueCode.MISSING_PARENT,
            f"{len(missing)} rows; first missing parent id is {missing[0]}",
        ))

    if _has_fatal(issues):
        return None, issues

    # 3. Arrays.
    xyz = np.array([[r[2], r[3], r[4]] for r in rows], dtype=float)
    radius = np.array([r[5] for r in rows], dtype=float)
    types = np.array([r[1] for r in rows], dtype=int)
    parent_index = np.array([-1 if p == -1 else row_of[p] for p in parents], dtype=int)

    # 4. Connectivity and content.
    order = _rows_from_root(parent_index)
    if len(order) != len(rows):
        issues.append(Issue(
            IssueCode.DISCONNECTED,
            f"{len(rows) - len(order)} points not connected to the root",
        ))
    if not (types == DENDRITE).any():
        issues.append(Issue(
            IssueCode.NO_DENDRITE,
            "no type-3 points",
        ))

    if _has_fatal(issues):
        return None, issues

    # 5. Order: row 0 is the root and every parent comes before its children.
    n = len(rows)
    ids_in_step = all(b == a + 1 for a, b in zip(ids, ids[1:]))
    parents_first = bool((parent_index < np.arange(n)).all())
    if not parents_first:
        issues.append(Issue(
            IssueCode.UNSORTED_IDS,
            "a point is listed before its parent; rows re-ordered",
        ))
        xyz, radius, types, parent_index = _reorder(order, xyz, radius, types, parent_index)
    elif not ids_in_step:
        issues.append(Issue(
            IssueCode.UNSORTED_IDS,
            "ids are not consecutive and increasing",
        ))

    # 6. Warnings: reported, and the file is still measured.
    n_bad_radius = int((radius <= 0).sum())
    if n_bad_radius:
        issues.append(Issue(
            IssueCode.NONPOSITIVE_RADIUS,
            f"{n_bad_radius} points",
        ))

    other_types = sorted(set(types.tolist()) - {SOMA, DENDRITE})
    if other_types:
        issues.append(Issue(
            IssueCode.UNKNOWN_TYPE,
            f"type codes {other_types}",
        ))

    n_children = np.bincount(parent_index[parent_index > 0], minlength=n)
    n_multi = int(((types == DENDRITE) & (n_children >= 3)).sum())
    if n_multi:
        issues.append(Issue(
            IssueCode.MULTIFURCATION,
            f"{n_multi} dendrite points with 3 or more children",
        ))

    n_repeats = n - len(np.unique(xyz, axis=0))
    if n_repeats:
        issues.append(Issue(
            IssueCode.DUPLICATE_POINT,
            f"{n_repeats} points repeat another point's coordinates",
        ))

    morphology = Morphology(
        neuron_id=neuron_id,
        xyz=xyz,
        radius=radius,
        types=types,
        parent_index=parent_index,
    )
    return morphology, issues


def _parse_row(line: str) -> tuple[int, int, float, float, float, float, int] | None:
    """One SWC row as (id, type, x, y, z, radius, parent), or None if it can't be read."""
    fields = line.split()
    if len(fields) != 7:
        return None
    try:
        swc_id, swc_type, parent = int(fields[0]), int(fields[1]), int(fields[6])
        x, y, z, radius = (float(f) for f in fields[2:6])
    except ValueError:
        return None
    if not all(math.isfinite(v) for v in (x, y, z, radius)):
        return None
    return swc_id, swc_type, x, y, z, radius, parent


def _has_fatal(issues: list[Issue]) -> bool:
    return any(issue.code in FATAL_CODES for issue in issues)


def _rows_from_root(parent_index: np.ndarray) -> list[int]:
    """Rows reachable from the root, root first, every parent before its children."""
    children: list[list[int]] = [[] for _ in parent_index]
    root = -1
    for row, parent in enumerate(parent_index.tolist()):
        if parent == -1:
            root = row
        else:
            children[parent].append(row)

    order = [root]
    i = 0
    while i < len(order):
        order.extend(children[order[i]])
        i += 1
    return order


def _reorder(
    order: list[int], xyz: np.ndarray, radius: np.ndarray, types: np.ndarray, parent_index: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Put rows in walk order, so the root is row 0 and parents come before children."""
    old_rows = np.array(order)
    new_row = np.empty(len(old_rows), dtype=int)
    new_row[old_rows] = np.arange(len(old_rows)) # new_row[old position] = new position

    old_parent = parent_index[old_rows]
    new_parent = np.where(old_parent == -1, -1, new_row[old_parent])
    return xyz[old_rows], radius[old_rows], types[old_rows], new_parent


def neuron_id_of(path: Path) -> str:
    """The neuron's name: the filename without .swc or .CNG.swc."""
    return path.name.removesuffix(".swc").removesuffix(".CNG")