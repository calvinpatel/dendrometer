from dataclasses import asdict
from pathlib import Path

import pytest

from dendrometer.metrics import branch_orders, compute_metrics, compute_all
from dendrometer.schema import Metrics
from dendrometer.swc import parse_swc, load_swc

def metrics_of(text: str) -> Metrics:
    morphology, _ = parse_swc(text, "synthetic")
    return compute_metrics(morphology)


def assert_metrics(got: Metrics, expected: Metrics) -> None:
    assert asdict(got) == pytest.approx(asdict(expected))


SINGLE_STEM = """\
1 1  0 0 0 5 -1
2 3 10 0 0 1  1
3 3 20 0 0 1  2
"""

# Three-point soma, one stem, one bifurcation. The two tip segments are 3-4-5 triangles.
Y_TREE = """\
1 1  0  0 0 5 -1
2 1  0  5 0 5  1
3 1  0 -5 0 5  1
4 3 10  0 0 1  1
5 3 20  0 0 1  4
6 3 23  4 0 1  5
7 3 23 -4 0 1  5
"""

# Two stems. One bifurcates twice, the other is a single segment.
ASYMMETRIC = """\
1 1  0   0 0 5 -1
2 3 10   0 0 1  1
3 3 20   0 0 1  2
4 3 20  10 0 1  3
5 3 30   0 0 1  3
6 3 30  10 0 1  5
7 3 40   0 0 1  5
8 3  0 -10 0 1  1
"""

# One unbranched stem that doubles back, so the farthest point is not the tip.
BENT_CHAIN = """\
1 1  0  0 0 5 -1
2 3 10  0 0 1  1
3 3 10 10 0 1  2
4 3  0 10 0 1  3
"""

TRIFURCATION = """\
1 1  0   0 0 5 -1
2 3 10   0 0 1  1
3 3 20  10 0 1  2
4 3 20   0 0 1  2
5 3 20 -10 0 1  2
"""

# One stem on the soma root and one on a side soma point (seen in 2 snapshot files).
SIDE_SOMA_STEM = """\
1 1  0  0 0 5 -1
2 1  0  5 0 5  1
3 1  0 -5 0 5  1
4 3 10  0 0 1  1
5 3  0 15 0 1  2
"""

# The Y tree with its rows shuffled and its ids renumbered.
Y_TREE_SCRAMBLED = """\
70 3 23 -4 0 1 50
50 3 20  0 0 1 40
10 1  0  0 0 5 -1
60 3 23  4 0 1 50
30 1  0 -5 0 5 10
40 3 10  0 0 1 10
20 1  0  5 0 5 10
"""


def test_single_stem():
    assert_metrics(metrics_of(SINGLE_STEM), Metrics(
        total_length=20, n_stems=1, n_bifurcations=0, n_tips=1, n_branches=1,
        max_branch_order=0, max_path_distance=20, max_euclidean_distance=20,
    ))


def test_y_tree_ignores_the_two_extra_soma_points():
    assert_metrics(metrics_of(Y_TREE), Metrics(
        total_length=30, n_stems=1, n_bifurcations=1, n_tips=2, n_branches=3,
        max_branch_order=1, max_path_distance=25, max_euclidean_distance=545**0.5,
    ))


def test_asymmetric_tree():
    assert_metrics(metrics_of(ASYMMETRIC), Metrics(
        total_length=70, n_stems=2, n_bifurcations=2, n_tips=4, n_branches=6,
        max_branch_order=2, max_path_distance=40, max_euclidean_distance=40,
    ))


def test_bent_chain():
    assert_metrics(metrics_of(BENT_CHAIN), Metrics(
        total_length=30, n_stems=1, n_bifurcations=0, n_tips=1, n_branches=1,
        max_branch_order=0, max_path_distance=30, max_euclidean_distance=200**0.5,
    ))


def test_trifurcation_is_one_branch_point():
    assert_metrics(metrics_of(TRIFURCATION), Metrics(
        total_length=20 + 2 * 200**0.5, n_stems=1, n_bifurcations=1, n_tips=3, n_branches=4,
        max_branch_order=1, max_path_distance=10 + 200**0.5, max_euclidean_distance=500**0.5,
    ))


def test_stem_on_a_side_soma_point():
    # Path distance runs along the tree from the root, so it includes the 5 µm
    # hop to the side soma point. Tier 2 checks this convention against NeuroMorpho.
    assert_metrics(metrics_of(SIDE_SOMA_STEM), Metrics(
        total_length=20, n_stems=2, n_bifurcations=0, n_tips=2, n_branches=2,
        max_branch_order=0, max_path_distance=15, max_euclidean_distance=15,
    ))


def test_row_order_and_ids_do_not_change_the_answer():
    assert_metrics(metrics_of(Y_TREE_SCRAMBLED), metrics_of(Y_TREE))


# A type-2 (axon) point hanging off a dendrite. It is kept but not measured, so point 2 is not a bifurcation.
OTHER_TYPE_CHILD = """\
1 1  0  0 0 5 -1
2 3 10  0 0 1  1
3 3 20  0 0 1  2
4 2 10 10 0 1  2
"""


def orders_of(text: str) -> list[int]:
    morphology, _ = parse_swc(text, "synthetic")
    return branch_orders(morphology).tolist()


@pytest.mark.parametrize("text, expected", [
    (SINGLE_STEM,    [0, 0, 0]),
    (Y_TREE,         [0, 0, 0, 0, 0, 1, 1]),         # three soma points, the stem, then the two daughters
    (ASYMMETRIC,     [0, 0, 0, 1, 1, 2, 2, 0]),      # the last point is the second stem
    (BENT_CHAIN,     [0, 0, 0, 0]),
    (TRIFURCATION,   [0, 0, 1, 1, 1]),               # one branch point, however many children
    (SIDE_SOMA_STEM, [0, 0, 0, 0, 0]),               # a dendrite on a side soma point is still a stem
    (OTHER_TYPE_CHILD, [0, 0, 0, 0]),                # only dendrite children make a bifurcation
], ids=["single stem", "Y", "asymmetric", "bent chain", "trifurcation", "side soma stem", "other-type child"])
def test_branch_order_of_every_point(text, expected):
    assert orders_of(text) == expected


def test_branch_orders_follow_the_points_when_rows_are_shuffled():
    # The loader puts parents first, so the orders come back in its row order, not the file's.
    assert sorted(orders_of(Y_TREE_SCRAMBLED)) == sorted(orders_of(Y_TREE))
    assert max(orders_of(Y_TREE_SCRAMBLED)) == 1


FIXTURES = sorted((Path(__file__).parents[1] / "data" / "fixtures").rglob("*.swc"))


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_fixture_identities(path):
    result = compute_metrics(load_swc(path).morphology)
    assert result.n_tips == result.n_bifurcations + result.n_stems
    assert result.n_branches == 2 * result.n_bifurcations + result.n_stems
    assert result.max_path_distance >= result.max_euclidean_distance


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_fixture_branch_orders_agree_with_the_metric(path):
    morphology = load_swc(path).morphology
    order = branch_orders(morphology)
    assert len(order) == len(morphology.parent_index)
    assert order.max() == compute_metrics(morphology).max_branch_order
    assert set(order.tolist()) == set(range(order.max() + 1))  # no order is skipped on the way up


def test_compute_all_keeps_going_past_a_bad_file(tmp_path):
    (tmp_path / "good.swc").write_text("1 1 0 0 0 5 -1\n2 3 10 0 0 1 1\n")
    (tmp_path / "bad.CNG.swc").write_text("not an swc file\n")
    metrics, issues = compute_all(tmp_path)
    assert list(metrics) == ["good"]
    assert list(issues) == ["bad"]