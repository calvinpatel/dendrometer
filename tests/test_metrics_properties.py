import numpy as np
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from dendrometer.metrics import branch_orders, compute_metrics
from dendrometer.schema import DENDRITE, SOMA, Morphology


@st.composite
def binary_trees(draw) -> Morphology:
    """A random neuron with no multifurcations: grow it by extending or splitting tips."""
    # Soma: the root alone, or the root plus two side soma points.
    parent = [-1, 0, 0] if draw(st.booleans()) else [-1]
    types = [SOMA] * len(parent)

    # Stems: each starts as a single point attached to the root.
    tips = []
    for _ in range(draw(st.integers(1, 6))):
        parent.append(0)
        tips.append(len(parent) - 1)

    # Growth: pick a tip, then give it one child (extend) or two (split).
    for _ in range(draw(st.integers(0, 40))):
        tip = tips.pop(draw(st.integers(0, len(tips) - 1)))
        for _ in range(draw(st.sampled_from([1, 2]))):
            parent.append(tip)
            tips.append(len(parent) - 1)

    n = len(parent)
    types += [DENDRITE] * (n - len(types))
    xyz = draw(arrays(float, (n, 3), elements=st.floats(-100, 100)))
    return Morphology(
        neuron_id="random",
        xyz=xyz,
        radius=np.ones(n),
        types=np.array(types),
        parent_index=np.array(parent),
    )


@given(binary_trees())
def test_count_identities(m: Morphology):
    result = compute_metrics(m)
    assert result.n_tips == result.n_bifurcations + result.n_stems
    assert result.n_branches == 2 * result.n_bifurcations + result.n_stems


@given(binary_trees())
def test_path_is_never_shorter_than_straight_line(m: Morphology):
    result = compute_metrics(m)
    assert result.max_path_distance >= result.max_euclidean_distance - 1e-9


def bifurcations_above(m: Morphology, i: int) -> int:
    """The slow, obvious branch order: walk from point i up to the root, counting the bifurcations passed."""
    children = np.bincount(m.parent_index[1:], minlength=len(m.parent_index))  # every non-root point is a child
    count = 0
    p = m.parent_index[i]
    while p > 0 and m.types[p] == DENDRITE:
        count += int(children[p] >= 2)
        p = m.parent_index[p]
    return count


@given(binary_trees())
def test_branch_order_counts_the_bifurcations_back_to_the_soma(m: Morphology):
    order = branch_orders(m)
    assert order.tolist() == [
        bifurcations_above(m, i) if m.types[i] == DENDRITE else 0 for i in range(len(order))
    ]


@given(binary_trees())
def test_largest_branch_order_is_the_metric(m: Morphology):
    assert branch_orders(m).max() == compute_metrics(m).max_branch_order