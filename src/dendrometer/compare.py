"""Two versions of one cell (SPEC_V2 §5, §6). Pure: no reads, no writes."""

import numpy as np
from scipy.spatial import cKDTree

from dendrometer.schema import DENDRITE, SOMA, Morphology

MATCHING_DISTANCE_UM = 0.5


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