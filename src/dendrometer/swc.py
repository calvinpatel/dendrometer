"""Parse and validate SWC files. Pure: reads, never writes."""

from pathlib import Path

import numpy as np

from dendrometer.schema import Issue, LoadResult, Morphology


def load_swc(path: Path) -> LoadResult:
    """Read one SWC file. Problems come back as issues, not exceptions."""
    neuron_id = path.name.removesuffix(".swc").removesuffix(".CNG")
    morphology, issues = parse_swc(path.read_text(), neuron_id)
    return LoadResult(path=path, morphology=morphology, issues=issues)


def parse_swc(text: str, neuron_id: str) -> tuple[Morphology | None, list[Issue]]:
    """Turn SWC text into a Morphology."""
    issues: list[Issue] = []

    # 1. Rows: skip blank lines and comments, split the rest on whitespace.
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rows.append(line.split())

    # 2. Columns: each SWC row is  id type x y z radius parent
    ids = [int(r[0]) for r in rows]
    types = [int(r[1]) for r in rows]
    xyz = [[float(r[2]), float(r[3]), float(r[4])] for r in rows]
    radius = [float(r[5]) for r in rows]
    parents = [int(r[6]) for r in rows]

    # 3. Lookup: which row does each SWC id live on?
    row_of = {swc_id: row for row, swc_id in enumerate(ids)}

    # 4. parent_index: swap each parent id for that parent's row.
    parent_index = [-1 if p == -1 else row_of[p] for p in parents]

    # 5. Build the Morphology.
    morphology = Morphology(
        neuron_id=neuron_id,
        xyz=np.array(xyz, dtype=float),
        radius=np.array(radius, dtype=float),
        types=np.array(types, dtype=int),
        parent_index=np.array(parent_index, dtype=int),
    )
    return morphology, issues