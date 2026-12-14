"""Tier 6: the eight metrics, one compartment at a time (SPEC_V2 §5, §7).

Hand-built trees with answers worked out by hand, property tests on random
trees with random labels, and the reference table of SPEC_V2 §7 on the
committed fixture skeletons. All of it runs everywhere.
"""

from dataclasses import asdict

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from dendrometer.metrics import branch_orders, compartment_children, compute_metrics
from dendrometer.schema import AXON, DENDRITE, SOMA, Metrics, Morphology
from dendrometer.skeleton import skeleton_to_morphology
from dendrometer.swc import parse_swc

ZERO = Metrics(
    total_length=0, n_stems=0, n_bifurcations=0, n_tips=0, n_branches=0,
    max_branch_order=0, max_path_distance=0, max_euclidean_distance=0,
)  # fmt: skip

# The dendrite in the first three trees and the last: v1's Y tree, with a one-point soma.
Y_DENDRITE = Metrics(
    total_length=30, n_stems=1, n_bifurcations=1, n_tips=2, n_branches=3,
    max_branch_order=1, max_path_distance=25, max_euclidean_distance=545**0.5,
)  # fmt: skip


def morphology_of(text: str) -> Morphology:
    morphology, _ = parse_swc(text, "synthetic")
    return morphology


def assert_metrics(got: Metrics, expected: Metrics) -> None:
    assert asdict(got) == pytest.approx(asdict(expected))


#   soma ── 2 ── 3 ─┬─ 4          dendrite: rows 2 to 5
#    │              └─ 5
#    6 ── 7 ─┬─ 8                 axon: rows 6 to 9, leaving the soma
#            └─ 9
AXON_FROM_SOMA = """\
1 1  0   0 0 5 -1
2 3 10   0 0 1  1
3 3 20   0 0 1  2
4 3 23   4 0 1  3
5 3 23  -4 0 1  3
6 2  0 -10 0 1  1
7 2  0 -20 0 1  6
8 2  3 -24 0 1  7
9 2 -3 -24 0 1  7
"""

#   soma ── 2 ── 3 ─┬─ 4
#           │       └─ 5
#           6 ── 7 ─┬─ 8          the axon leaves dendrite point 2, which keeps its one dendrite child
#                   └─ 9
AXON_FROM_MID_DENDRITE = """\
1 1  0   0 0 5 -1
2 3 10   0 0 1  1
3 3 20   0 0 1  2
4 3 23   4 0 1  3
5 3 23  -4 0 1  3
6 2 10 -10 0 1  2
7 2 10 -20 0 1  6
8 2 13 -24 0 1  7
9 2  7 -24 0 1  7
"""

#   soma ── 2 ── 3 ─┬─ 4 ── 6 ── 7      the axon carries on from dendrite tip 4
#                   └─ 5
AXON_FROM_DENDRITE_TIP = """\
1 1  0  0 0 5 -1
2 3 10  0 0 1  1
3 3 20  0 0 1  2
4 3 23  4 0 1  3
5 3 23 -4 0 1  3
6 2 33  4 0 1  4
7 2 43  4 0 1  6
"""

#   soma ── 2                            one dendrite on the soma
#    │
#    3 ── 4 ── 5 ── 6                    axon rows 3 and 4, then dendrite rows 5 and 6 under the axon
DENDRITE_UNDER_AXON = """\
1 1  0   0 0 5 -1
2 3 10   0 0 1  1
3 2  0 -10 0 1  1
4 2  0 -20 0 1  3
5 3 10 -20 0 1  4
6 3 20 -20 0 1  5
"""

NO_AXON = """\
1 1  0  0 0 5 -1
2 3 10  0 0 1  1
3 3 20  0 0 1  2
4 3 23  4 0 1  3
5 3 23 -4 0 1  3
"""


def test_axon_leaving_the_soma():
    m = morphology_of(AXON_FROM_SOMA)
    assert_metrics(compute_metrics(m, DENDRITE), Y_DENDRITE)
    assert_metrics(compute_metrics(m, AXON), Metrics(
        total_length=30, n_stems=1, n_bifurcations=1, n_tips=2, n_branches=3,
        max_branch_order=1, max_path_distance=25, max_euclidean_distance=585**0.5,
    ))  # fmt: skip


def test_axon_leaving_the_middle_of_a_dendrite():
    m = morphology_of(AXON_FROM_MID_DENDRITE)
    # Point 2 has one dendrite child and one axon child, so it is not a dendrite branch point.
    assert_metrics(compute_metrics(m, DENDRITE), Y_DENDRITE)
    # The axon's length includes the segment joining its stem to the dendrite, and its
    # path distance runs from the soma through dendrite point 2: 10 + 10 + 10 + 5.
    assert_metrics(compute_metrics(m, AXON), Metrics(
        total_length=30, n_stems=1, n_bifurcations=1, n_tips=2, n_branches=3,
        max_branch_order=1, max_path_distance=35, max_euclidean_distance=745**0.5,
    ))  # fmt: skip


def test_axon_leaving_the_last_point_of_a_dendrite():
    m = morphology_of(AXON_FROM_DENDRITE_TIP)
    # Point 4 is still a dendrite tip: it has no dendrite children.
    assert_metrics(compute_metrics(m, DENDRITE), Y_DENDRITE)
    assert_metrics(compute_metrics(m, AXON), Metrics(
        total_length=20, n_stems=1, n_bifurcations=0, n_tips=1, n_branches=1,
        max_branch_order=0, max_path_distance=45, max_euclidean_distance=1865**0.5,
    ))  # fmt: skip


def test_dendrite_under_an_axon_is_measured_as_a_dendrite_stem():
    m = morphology_of(DENDRITE_UNDER_AXON)
    # Two dendrite stems: point 2 on the soma and point 5 on the axon. Point 5's path is 10 + 10 + 10.
    assert_metrics(compute_metrics(m, DENDRITE), Metrics(
        total_length=30, n_stems=2, n_bifurcations=0, n_tips=2, n_branches=2,
        max_branch_order=0, max_path_distance=40, max_euclidean_distance=800**0.5,
    ))  # fmt: skip
    # Point 4 is an axon tip, though a dendrite continues from it.
    assert_metrics(compute_metrics(m, AXON), Metrics(
        total_length=20, n_stems=1, n_bifurcations=0, n_tips=1, n_branches=1,
        max_branch_order=0, max_path_distance=20, max_euclidean_distance=20,
    ))  # fmt: skip


def test_a_cell_with_no_axon_points_has_zero_axon_metrics():
    m = morphology_of(NO_AXON)
    assert_metrics(compute_metrics(m, DENDRITE), Y_DENDRITE)
    assert compute_metrics(m, AXON) == ZERO


def test_a_lone_soma_has_zero_metrics_in_both_compartments():
    m = Morphology("soma-only", np.zeros((1, 3)), np.ones(1), np.array([SOMA]), np.array([-1]))
    assert compute_metrics(m, DENDRITE) == ZERO
    assert compute_metrics(m, AXON) == ZERO


@pytest.mark.parametrize("text", [
    AXON_FROM_SOMA, AXON_FROM_MID_DENDRITE, AXON_FROM_DENDRITE_TIP, DENDRITE_UNDER_AXON, NO_AXON,
], ids=["from soma", "from mid dendrite", "from dendrite tip", "dendrite under axon", "no axon"])  # fmt: skip
def test_the_default_compartment_is_dendrite(text):
    m = morphology_of(text)
    assert compute_metrics(m) == compute_metrics(m, DENDRITE)
    assert branch_orders(m).tolist() == branch_orders(m, DENDRITE).tolist()


@pytest.mark.parametrize("text, compartment, expected", [
    (AXON_FROM_SOMA,         DENDRITE, [0, 0, 0, 1, 1, 0, 0, 0, 0]),
    (AXON_FROM_SOMA,         AXON,     [0, 0, 0, 0, 0, 0, 0, 1, 1]),
    (AXON_FROM_MID_DENDRITE, DENDRITE, [0, 0, 0, 1, 1, 0, 0, 0, 0]),  # the axon leaving point 2 adds no order
    (AXON_FROM_MID_DENDRITE, AXON,     [0, 0, 0, 0, 0, 0, 0, 1, 1]),  # an axon stem starts at 0 wherever it leaves
    (DENDRITE_UNDER_AXON,    DENDRITE, [0, 0, 0, 0, 0, 0]),
], ids=["from soma, dendrite", "from soma, axon", "from mid dendrite, dendrite", "from mid dendrite, axon", "dendrite under axon"])  # fmt: skip
def test_branch_order_of_every_point(text, compartment, expected):
    assert branch_orders(morphology_of(text), compartment).tolist() == expected


# --- Property tests: random trees with random labels ---


@st.composite
def labelled_trees(draw) -> Morphology:
    """A random neuron with a one-point soma and no point with more than two children.

    Grown like v1's binary trees, then every point but the soma is labelled axon or
    dendrite at random, so an axon can sit under a dendrite and a dendrite under an axon.
    """
    parent = [-1]
    tips = []
    for _ in range(draw(st.integers(1, 6))):  # stems on the soma
        parent.append(0)
        tips.append(len(parent) - 1)
    for _ in range(draw(st.integers(0, 40))):  # pick a tip, then extend it or split it
        tip = tips.pop(draw(st.integers(0, len(tips) - 1)))
        for _ in range(draw(st.sampled_from([1, 2]))):
            parent.append(tip)
            tips.append(len(parent) - 1)

    n = len(parent)
    types = [SOMA] + [draw(st.sampled_from([AXON, DENDRITE])) for _ in range(n - 1)]
    xyz = draw(arrays(float, (n, 3), elements=st.floats(-100, 100)))
    return Morphology("random", xyz, np.ones(n), np.array(types), np.array(parent))


def relabelled(m: Morphology, types: np.ndarray) -> Morphology:
    return Morphology(m.neuron_id, m.xyz, m.radius, types, m.parent_index)


@given(labelled_trees(), st.sampled_from([AXON, DENDRITE]))
def test_count_identities_hold_within_each_compartment(m: Morphology, compartment: int):
    result = compute_metrics(m, compartment)
    assert result.n_tips == result.n_bifurcations + result.n_stems
    assert result.n_branches == 2 * result.n_bifurcations + result.n_stems
    assert result.max_path_distance >= result.max_euclidean_distance - 1e-9


@given(labelled_trees())
def test_dendrite_and_axon_length_add_up_to_the_whole_tree(m: Morphology):
    child = np.arange(1, len(m.parent_index))
    every_segment = np.linalg.norm(m.xyz[child] - m.xyz[m.parent_index[child]], axis=1).sum()
    both = compute_metrics(m, DENDRITE).total_length + compute_metrics(m, AXON).total_length
    assert both == pytest.approx(every_segment)


@given(labelled_trees())
def test_measuring_the_axon_is_measuring_a_dendrite_with_the_labels_swapped(m: Morphology):
    # Nothing in the metrics knows which code is which: swap the two codes and the two answers swap.
    swapped = relabelled(m, np.where(m.types == AXON, DENDRITE, np.where(m.types == DENDRITE, AXON, m.types)))
    assert compute_metrics(m, AXON) == compute_metrics(swapped, DENDRITE)
    assert compute_metrics(m, DENDRITE) == compute_metrics(swapped, AXON)


@given(labelled_trees())
def test_everything_outside_the_compartment_acts_like_soma(m: Morphology):
    # v1 measured dendrites on a tree of soma and dendrite points. Recode the axon as dendrite and
    # everything else as soma, and v1's dendrite measurement gives the axon's metrics.
    as_v1_sees_it = relabelled(m, np.where(m.types == AXON, DENDRITE, SOMA))
    assert compute_metrics(m, AXON) == compute_metrics(as_v1_sees_it)


@given(labelled_trees(), st.sampled_from([AXON, DENDRITE]))
def test_stems_tips_and_orders_agree_with_a_walk_up_the_tree(m: Morphology, compartment: int):
    """The slow, obvious way: look at each point of the compartment and walk up to its stem."""
    children = compartment_children(m, compartment)
    orders = branch_orders(m, compartment)
    stems = tips = 0
    for i in np.flatnonzero(m.types == compartment).tolist():
        tips += children[i] == 0
        bifurcations_above = 0
        p = m.parent_index[i]
        while m.types[p] == compartment:  # the soma is never of the compartment, so this stops
            bifurcations_above += children[p] >= 2
            p = m.parent_index[p]
        stems += m.parent_index[i] == p  # the walk went nowhere: this point's own parent is outside
        assert orders[i] == bifurcations_above
    result = compute_metrics(m, compartment)
    assert (result.n_stems, result.n_tips) == (stems, tips)


# --- The reference table of SPEC_V2 §7, on the committed fixtures ---

# nucleus id, release, root id, points, dendrite µm, dendrite tips, axon µm, axon tips.
# Checked by hand on 2026-12-11 with a script that used none of Dendrometer's code.
# Both releases are measured with the service's own codes here.
REFERENCE_TABLE = [
    (588983,  117, "864691135337845734",  7389, 7126.2, 64,  7603.0,  33),
    (588983, 1926, "864691135572530981",  7445, 7243.2, 65,  7603.0,  33),
    (517898,  117, "864691135341159877",  1534, 3269.2, 53,     0.0,   0),
    (517898, 1926, "864691135686494647",  5044, 4350.4, 55,  6360.1,  46),
    (324332,  117, "864691135431750898",  9138, 2735.6, 33, 14975.8, 245),
    (324332, 1926, "864691135939998724", 17080, 3667.9, 35, 30283.7, 210),
    (269485,  117, "864691135730415801", 11458, 2912.8, 30, 20045.7, 195),
    (269485, 1926, "864691136195284556", 11653, 3075.1, 31, 20342.7, 197),
    (269247,  117, "864691135584074360",  4738, 2858.1, 16,  6824.2,  53),
    (269247, 1926, "864691135479404742",  4738, 2858.1, 16,  6824.2,  53),
    (588839,  117, "864691135358985048",  8737, 5588.8, 39, 12154.3,  43),
    (588839, 1926, "864691136210344892",  8805, 5756.2, 39, 12154.3,  43),
]  # fmt: skip


@pytest.mark.parametrize(
    "root_id, points, dendrite_um, dendrite_tips, axon_um, axon_tips",
    [row[2:] for row in REFERENCE_TABLE],
    ids=[f"{nucleus} at v{release}" for nucleus, release, *_ in REFERENCE_TABLE],
)
def test_reference_table(fixture_skeleton, root_id, points, dendrite_um, dendrite_tips, axon_um, axon_tips):
    m, _ = skeleton_to_morphology(fixture_skeleton(root_id), root_id)
    dendrite, axon = compute_metrics(m, DENDRITE), compute_metrics(m, AXON)
    assert len(m.parent_index) == points
    assert dendrite.total_length == pytest.approx(dendrite_um, abs=0.1)
    assert dendrite.n_tips == dendrite_tips  # counts must match exactly
    assert axon.total_length == pytest.approx(axon_um, abs=0.1)
    assert axon.n_tips == axon_tips


@pytest.mark.parametrize("root_id", [row[2] for row in REFERENCE_TABLE])
def test_fixture_dendrite_and_axon_length_add_up_to_the_whole_cell(fixture_skeleton, root_id):
    sk = fixture_skeleton(root_id)
    m, _ = skeleton_to_morphology(sk, root_id)
    edges = sk["edges"]
    every_edge = np.linalg.norm(sk["vertices"][edges[:, 0]] - sk["vertices"][edges[:, 1]], axis=1).sum() / 1000
    both = compute_metrics(m, DENDRITE).total_length + compute_metrics(m, AXON).total_length
    assert both == pytest.approx(every_edge, rel=1e-9)
