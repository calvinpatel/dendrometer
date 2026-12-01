"""Sholl profile (SPEC §4). Pure: no reads, no writes."""

import numpy as np

from dendrometer.schema import DENDRITE, Morphology, ShollProfile


def sholl_profile(m: Morphology, step_um: float = 10.0) -> ShollProfile:
    """Count how many dendrite segments cross each sphere centred on the soma root.

    The spheres have radii step, 2·step, … out to the farthest dendrite point.
    """
    if step_um <=0:
        raise ValueError(f"step_um must be positive, got {step_um}")

    # 1. Each point's straight-line distance from the soma root.
    distance = np.linalg.norm(m.xyz - m.xyz[0], axis=1)

    # 2. One segment per dendrite point, from the point to its parent.
    #    `near` and `far` are the distances of its two ends, smaller first.
    child = np.flatnonzero((m.types == DENDRITE) & (m.parent_index >= 0))
    parent = m.parent_index[child]
    near = np.minimum(distance[child], distance[parent])
    far = np.maximum(distance[child], distance[parent])

    # 3. Radii: every multiple of the step that some dendrite point reaches.
    n_radii = int(far.max() // step_um) if len(far) else 0
    radii = step_um * np.arange(1, n_radii + 1)

    # 4. A segment crosses radius r when one end is inside (< r) and the other is on or outside (>= r).
    crosses = (near[:, None] < radii) & (radii <= far[:, None])
    return ShollProfile(
        step_um=step_um,
        radii=radii,
        crossings=crosses.sum(axis=0),
    )