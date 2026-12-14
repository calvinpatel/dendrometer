"""Tier 5: MICrONS skeleton → Morphology (SPEC_V2 §4, §7).

The hand-built skeletons and the reference cell, which is a committed fixture, run
everywhere. The last test opens the cache, so it runs on Cal's machine and skips elsewhere.
"""

import csv
from collections import Counter
from dataclasses import asdict

import numpy as np
import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from dendrometer.metrics import compute_metrics
from dendrometer.schema import AXON, DENDRITE, SOMA, IssueCode, Metrics, Morphology
from dendrometer.skeleton import compartment_issues, skeleton_to_morphology, write_swc
from dendrometer.swc import load_swc

S, A, D = SOMA, AXON, DENDRITE


def skeleton(points: list[tuple[float, float, float, int]], edges: list[tuple[int, int]], root: int) -> dict:
    """A skeleton as the cache holds it. Each point is (x, y, z, compartment), in nanometres."""
    rows = np.array(points, dtype=float).reshape(-1, 4)
    return {
        "vertices": rows[:, :3],
        "edges": np.array(edges, dtype=int).reshape(-1, 2),
        "radius": np.full(len(rows), 100.0),
        "compartment": rows[:, 3].astype(int),
        "root": np.int64(root),
    }


def links(m: Morphology) -> set[tuple[tuple, tuple]]:
    """Every (child, parent) pair of a Morphology, each point named by its coordinates in µm."""
    return {
        (tuple(m.xyz[row].tolist()), tuple(m.xyz[parent].tolist()))
        for row, parent in enumerate(m.parent_index.tolist())
        if parent >= 0
    }


def total_length(m: Morphology) -> float:
    """Sum of the distances from each point to its parent, in µm."""
    child = np.flatnonzero(m.parent_index >= 0)
    return float(np.linalg.norm(m.xyz[child] - m.xyz[m.parent_index[child]], axis=1).sum())


# v1's Y tree in nanometres, with a one-point soma in the last row, as MICrONS serves it.
#
#   row 4 soma ── row 1 ── row 3 ─┬─ row 0
#   (0,0)        (10,0)   (20,0)  └─ row 2        (µm; the two tips are at (23, ±4))
Y_POINTS = [
    (23_000,  4_000, 0, D),
    (10_000,      0, 0, D),
    (23_000, -4_000, 0, D),
    (20_000,      0, 0, D),
    (     0,      0, 0, S),
]  # fmt: skip
Y_EDGES = [(4, 1), (1, 3), (3, 0), (3, 2)]  # written parent-first
Y_ROOT = 4
Y_METRICS = Metrics(
    total_length=30, n_stems=1, n_bifurcations=1, n_tips=2, n_branches=3,
    max_branch_order=1, max_path_distance=25, max_euclidean_distance=545**0.5,
)  # fmt: skip
Y_LINKS = {
    ((10.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    ((20.0, 0.0, 0.0), (10.0, 0.0, 0.0)),
    ((23.0, 4.0, 0.0), (20.0, 0.0, 0.0)),
    ((23.0, -4.0, 0.0), (20.0, 0.0, 0.0)),
}


def y_tree(edges: list[tuple[int, int]] = Y_EDGES) -> dict:
    return skeleton(Y_POINTS, edges, Y_ROOT)


def moved(sk: dict, new_row: list[int]) -> dict:
    """The same skeleton with its rows moved: old row i becomes row new_row[i]."""
    new_row = np.array(new_row)
    old_row = np.argsort(new_row)  # old_row[new position] = old position
    return {
        "vertices": sk["vertices"][old_row],
        "edges": new_row[sk["edges"]],
        "radius": sk["radius"][old_row],
        "compartment": sk["compartment"][old_row],
        "root": np.int64(new_row[int(sk["root"])]),
    }


def test_y_tree_gives_v1s_answers():
    m, issues = skeleton_to_morphology(y_tree(), "y")
    assert asdict(compute_metrics(m)) == pytest.approx(asdict(Y_METRICS))
    assert links(m) == Y_LINKS
    assert issues == []
    assert m.neuron_id == "y"


@pytest.mark.parametrize("edges", [
    [(4, 1), (1, 3), (3, 0), (3, 2)],
    [(1, 4), (3, 1), (0, 3), (2, 3)],
    [(1, 4), (1, 3), (0, 3), (3, 2)],
    [(3, 2), (0, 3), (1, 4), (3, 1)],
], ids=["parent first", "child first", "mixed", "mixed, edges in another order"])  # fmt: skip
def test_the_direction_and_order_of_edges_do_not_matter(edges):
    m, _ = skeleton_to_morphology(y_tree(edges), "y")
    assert asdict(compute_metrics(m)) == pytest.approx(asdict(Y_METRICS))
    assert links(m) == Y_LINKS


@pytest.mark.parametrize("new_row", [
    [1, 2, 3, 4, 0],
    [4, 0, 3, 1, 2],
    [0, 4, 1, 3, 2],
], ids=["soma first", "soma in the middle", "soma last, others shuffled"])  # fmt: skip
def test_the_order_of_rows_does_not_matter(new_row):
    m, _ = skeleton_to_morphology(moved(y_tree(), new_row), "y")
    assert asdict(compute_metrics(m)) == pytest.approx(asdict(Y_METRICS))
    assert links(m) == Y_LINKS


def test_soma_comes_first_and_parents_come_before_children():
    m, _ = skeleton_to_morphology(y_tree(), "y")
    assert m.types[0] == SOMA
    assert m.parent_index[0] == -1
    assert (m.parent_index[1:] < np.arange(1, len(m.parent_index))).all()
    assert (m.parent_index[1:] >= 0).all()


def test_nanometres_in_micrometres_out_and_nothing_is_recentred():
    sk = y_tree()
    sk["vertices"] = sk["vertices"] + [500_000, 300_000, 900_000]
    sk["radius"] = np.array([150.0, 250.0, 150.0, 200.0, 5_000.0])
    m, _ = skeleton_to_morphology(sk, "y")
    assert m.xyz[0].tolist() == [500.0, 300.0, 900.0]  # the soma keeps its place in the dataset
    assert sorted(m.xyz[:, 0].tolist()) == [500.0, 510.0, 520.0, 523.0, 523.0]
    assert m.radius[0] == 5.0  # radius follows its point
    assert sorted(m.radius.tolist()) == [0.15, 0.15, 0.2, 0.25, 5.0]
    assert total_length(m) == pytest.approx(30)


def test_a_missing_radius_stays_missing():
    sk = y_tree()
    sk["radius"] = np.full(5, np.nan)  # one v117 skeleton was served without a radius
    m, _ = skeleton_to_morphology(sk, "y")
    assert np.isnan(m.radius).all()
    assert asdict(compute_metrics(m)) == pytest.approx(asdict(Y_METRICS))


def test_the_skeleton_passed_in_is_not_changed():
    sk = y_tree()
    before = {name: np.array(value, copy=True) for name, value in sk.items()}
    skeleton_to_morphology(sk, "y")
    for name, value in before.items():
        assert np.array_equal(sk[name], value), name


# The Y tree with an axon leaving the dendrite at its fork (row 3), and the axon forking once.
#
#   soma ── 1 ── 3 ─┬─ 0
#                │  └─ 2
#                5 ── 6 ─┬─ 7       rows 5 to 8 are axon
#                        └─ 8
AXON_POINTS = Y_POINTS + [
    (20_000, -10_000, 0, A),
    (20_000, -20_000, 0, A),
    (25_000, -25_000, 0, A),
    (15_000, -25_000, 0, A),
]  # fmt: skip
AXON_EDGES = Y_EDGES + [(5, 3), (6, 5), (6, 7), (8, 6)]


def test_compartment_codes_follow_their_points():
    m, issues = skeleton_to_morphology(skeleton(AXON_POINTS, AXON_EDGES, Y_ROOT), "cell")
    code_at = {tuple(xyz): int(code) for xyz, code in zip(m.xyz.tolist(), m.types.tolist())}
    assert code_at == {
        (0.0, 0.0, 0.0): S,
        (10.0, 0.0, 0.0): D, (20.0, 0.0, 0.0): D, (23.0, 4.0, 0.0): D, (23.0, -4.0, 0.0): D,
        (20.0, -10.0, 0.0): A, (20.0, -20.0, 0.0): A, (25.0, -25.0, 0.0): A, (15.0, -25.0, 0.0): A,
    }  # fmt: skip
    assert ((20.0, -10.0, 0.0), (20.0, 0.0, 0.0)) in links(m)  # the axon hangs from the dendrite's fork
    assert issues == []  # the fork has two dendrite children and one axon child: not a multifurcation
    assert asdict(compute_metrics(m)) == pytest.approx(asdict(Y_METRICS))  # dendrite metrics ignore the axon


def test_a_skeleton_in_two_pieces_is_refused():
    points = Y_POINTS + [(50_000, 0, 0, D), (60_000, 0, 0, D)]
    edges = Y_EDGES + [(5, 6)]  # rows 5 and 6 join each other and nothing else
    with pytest.raises(ValueError, match="reached 5 of 7 points"):
        skeleton_to_morphology(skeleton(points, edges, Y_ROOT), "broken")


def test_a_root_that_is_not_a_soma_point_is_refused():
    with pytest.raises(ValueError, match="not soma"):
        skeleton_to_morphology(skeleton(Y_POINTS, Y_EDGES, root=1), "wrong-root")


def test_a_single_dendrite_point_is_refused():
    # Nine v117 skeletons are this: one dendrite-coded point, no soma, no edges (SPEC_V2 §3.4).
    with pytest.raises(ValueError, match="not soma"):
        skeleton_to_morphology(skeleton([(1_000, 2_000, 3_000, D)], [], root=0), "fragment")


def test_a_lone_soma_point_converts():
    m, issues = skeleton_to_morphology(skeleton([(1_000, 2_000, 3_000, S)], [], root=0), "soma-only")
    assert m.xyz.tolist() == [[1.0, 2.0, 3.0]]
    assert m.parent_index.tolist() == [-1]
    assert issues == []


def issue_details(sk: dict) -> dict[str, str]:
    _, issues = skeleton_to_morphology(sk, "cell")
    assert len(issues) == len({issue.code for issue in issues})  # each code at most once
    return {issue.code: issue.detail for issue in issues}


def test_a_soma_with_many_stems_is_not_a_multifurcation():
    points = [(0, 0, 0, S), (10_000, 0, 0, D), (0, 10_000, 0, D), (0, 0, 10_000, D), (-10_000, 0, 0, A)]
    assert issue_details(skeleton(points, [(0, 1), (0, 2), (0, 3), (0, 4)], root=0)) == {}


def test_multifurcations_are_reported_once_with_a_count():
    # Two dendrite points with three dendrite children each.
    points = [(0, 0, 0, S), (10_000, 0, 0, D)] + [(20_000, y, 0, D) for y in (-5_000, 0, 5_000)]
    points += [(30_000, y, 0, D) for y in (-5_000, 0, 5_000)]
    edges = [(0, 1), (1, 2), (1, 3), (1, 4), (3, 5), (3, 6), (3, 7)]
    assert issue_details(skeleton(points, edges, root=0)) == {
        IssueCode.MULTIFURCATION: "2 points with 3 or more children of their own compartment",
    }


def test_a_dendrite_under_an_axon_is_reported_once_with_a_count():
    # soma ── axon ── axon ─┬─ dendrite ── dendrite
    #                       └─ dendrite
    points = [(0, 0, 0, S), (10_000, 0, 0, A), (20_000, 0, 0, A)]
    points += [(30_000, 5_000, 0, D), (40_000, 5_000, 0, D), (30_000, -5_000, 0, D)]
    edges = [(0, 1), (1, 2), (2, 3), (3, 4), (2, 5)]
    assert issue_details(skeleton(points, edges, root=0)) == {
        IssueCode.DENDRITE_UNDER_AXON: "2 dendrite points whose parent is an axon point",
    }


def test_compartment_issues_reads_the_labels_it_is_given():
    # Relabel the axon as dendrite and the fork has three dendrite children. Carried labels
    # (SPEC_V2 §5) change a cell's labels after conversion, so the check has to run on any Morphology.
    m, issues = skeleton_to_morphology(skeleton(AXON_POINTS, AXON_EDGES, Y_ROOT), "cell")
    assert issues == []
    relabelled = Morphology(m.neuron_id, m.xyz, m.radius, np.where(m.types == AXON, DENDRITE, m.types), m.parent_index)
    assert [issue.code for issue in compartment_issues(relabelled)] == [IssueCode.MULTIFURCATION]


@st.composite
def scrambled_trees(draw) -> tuple[dict, list[int]]:
    """A random tree written the way the service might: rows moved, edges flipped and reordered.

    Returns the skeleton and each point's parent, both by the point's name. A point's name
    is its x coordinate in µm, which survives any reordering.
    """
    n = draw(st.integers(1, 40))
    parent = [-1] + [draw(st.integers(0, i - 1)) for i in range(1, n)]  # names; parents come first here
    new_row = draw(st.permutations(range(n)))  # new_row[name] = the row the point is stored in
    edges = [(new_row[i], new_row[parent[i]]) for i in range(1, n)]
    edges = [edge[::-1] if draw(st.booleans()) else edge for edge in draw(st.permutations(edges))]

    old_row = np.argsort(new_row)  # old_row[row] = the name stored there
    vertices = np.zeros((n, 3))
    vertices[:, 0] = old_row * 1000.0
    compartment = np.where(old_row == 0, SOMA, DENDRITE)
    sk = {"vertices": vertices, "edges": np.array(edges, dtype=int).reshape(-1, 2),
          "radius": np.ones(n), "compartment": compartment, "root": new_row[0]}  # fmt: skip
    return sk, parent


@given(scrambled_trees())
def test_any_scrambling_gives_back_the_same_tree(tree):
    sk, parent = tree
    m, _ = skeleton_to_morphology(sk, "random")
    name = m.xyz[:, 0].astype(int).tolist()  # name[row] after conversion
    assert name[0] == 0
    assert sorted(name) == list(range(len(parent)))
    for row in range(1, len(name)):
        assert m.parent_index[row] < row
        assert name[m.parent_index[row]] == parent[name[row]]


# --- write_swc ---


def read_back(m: Morphology, folder) -> Morphology:
    """Write a Morphology as SWC and load it with v1's loader."""
    path = folder / f"{m.neuron_id}.swc"
    write_swc(m, path)
    result = load_swc(path)
    assert result.morphology is not None, result.issues
    return result.morphology


def assert_same_morphology(got: Morphology, expected: Morphology) -> None:
    assert np.array_equal(got.xyz, expected.xyz)  # exactly equal, not approximately
    assert np.array_equal(got.radius, expected.radius)
    assert np.array_equal(got.types, expected.types)
    assert np.array_equal(got.parent_index, expected.parent_index)


def test_write_swc_writes_one_row_per_point_with_ids_from_1(tmp_path):
    m, _ = skeleton_to_morphology(y_tree(), "y")
    write_swc(m, tmp_path / "y.swc")
    assert (tmp_path / "y.swc").read_text() == """\
# y
# id type x y z radius parent
1 1 0.0 0.0 0.0 0.1 -1
2 3 10.0 0.0 0.0 0.1 1
3 3 20.0 0.0 0.0 0.1 2
4 3 23.0 4.0 0.0 0.1 3
5 3 23.0 -4.0 0.0 0.1 3
"""


def test_a_written_file_reads_back_as_the_same_morphology(tmp_path):
    sk = skeleton(AXON_POINTS, AXON_EDGES, Y_ROOT)
    sk["vertices"] = sk["vertices"] + [723_456.789, 1_234_567.891, 912_345.678]  # awkward decimals
    sk["radius"] = np.linspace(123.456, 4_567.891, 9)
    m, _ = skeleton_to_morphology(sk, "cell")
    back = read_back(m, tmp_path)
    assert_same_morphology(back, m)
    assert back.neuron_id == "cell"
    assert compute_metrics(back) == compute_metrics(m)


def test_a_missing_radius_is_written_as_zero(tmp_path):
    sk = y_tree()
    sk["radius"] = np.array([np.nan, 100.0, np.nan, 100.0, 100.0])
    m, _ = skeleton_to_morphology(sk, "y")
    back = read_back(m, tmp_path)  # v1's loader refuses a row holding NaN, so this also shows none was written
    assert sorted(back.radius.tolist()) == [0.0, 0.0, 0.1, 0.1, 0.1]
    assert np.array_equal(back.xyz, m.xyz)


@given(
    tree=scrambled_trees(),
    offset=arrays(float, 3, elements=st.floats(-2e6, 2e6)),
    jitter=st.floats(0, 1),
)
def test_any_tree_reads_back_exactly(tmp_path_factory, tree, offset, jitter):
    sk, parent = tree
    assume(len(parent) >= 2)  # v1's loader refuses a file with no dendrite points
    sk["vertices"] = sk["vertices"] * (1 + jitter) + offset  # coordinates with many decimals
    m, _ = skeleton_to_morphology(sk, "random")
    assert_same_morphology(read_back(m, tmp_path_factory.mktemp("swc")), m)


# --- A real cell: the committed fixtures ---

REFERENCE_ROOT = "864691135572530981"  # nucleus 588983 at v1926 (SPEC_V2 §7, Tier 5)


def test_reference_cell_converts_to_what_the_spec_says(fixture_skeleton):
    sk = fixture_skeleton(REFERENCE_ROOT)
    assert int(sk["root"]) == 7444  # the soma is the last row in the cache
    m, issues = skeleton_to_morphology(sk, REFERENCE_ROOT)
    assert len(m.parent_index) == 7445
    assert m.types[0] == SOMA
    assert m.xyz[0].tolist() == (sk["vertices"][7444] / 1000).tolist()
    assert Counter(m.types.tolist()) == {SOMA: 1, AXON: 3962, DENDRITE: 3482}
    assert total_length(m) == pytest.approx(14846.251, abs=0.001)
    assert IssueCode.DENDRITE_UNDER_AXON not in {issue.code for issue in issues}


def test_reference_cell_survives_a_trip_through_an_swc_file(fixture_skeleton, tmp_path):
    m, _ = skeleton_to_morphology(fixture_skeleton(REFERENCE_ROOT), REFERENCE_ROOT)
    back = read_back(m, tmp_path)
    assert_same_morphology(back, m)
    assert total_length(back) == total_length(m)


# --- On Cal's machine: the cache ---


def cached_skeleton(microns_cache, root_id: str) -> dict:
    with np.load(microns_cache / "skeletons" / f"{root_id}.npz") as saved:
        return {name: saved[name] for name in saved.files}


def read_rows(path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def test_converter_matches_the_services_own_swc_on_twenty_cells(microns_cache):
    # The 20 cells are evenly spaced through the cohort sorted by nucleus id (SPEC_V2 §7).
    cohort = sorted(read_rows(microns_cache / "cohort.csv"), key=lambda cell: int(cell["nucleus_id"]))
    cells = [cohort[i * (len(cohort) - 1) // 19] for i in range(20)]
    for cell in cells:
        root_id = cell["root_id_v1926"]
        swc = read_rows(microns_cache / "service_swc" / f"{root_id}.csv")
        row_of = {row["id"]: i for i, row in enumerate(swc)}
        xyz = np.array([[float(row[axis]) for axis in "xyz"] for row in swc])
        child = [i for i, row in enumerate(swc) if row["parent"] != "-1"]
        parent = [row_of[swc[i]["parent"]] for i in child]
        swc_um = float(np.linalg.norm(xyz[child] - xyz[parent], axis=1).sum())

        m, _ = skeleton_to_morphology(cached_skeleton(microns_cache, root_id), root_id)
        assert len(m.parent_index) == len(swc), root_id
        assert Counter(m.types.tolist()) == Counter(int(row["type"]) for row in swc), root_id
        assert total_length(m) == pytest.approx(swc_um, rel=1e-9), root_id
