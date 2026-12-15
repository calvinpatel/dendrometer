"""Tier 6: compartment labels carried from v1926 to v117 (SPEC_V2 §5, §7).
Tier 7: differences, and added and removed length (SPEC_V2 §6, §7).

Hand-built whole, merged and cut versions of one cell, property tests, and the six
fixture cells. One Tier 6 test opens the cache, so it runs on Cal's machine and skips elsewhere.
"""

import csv

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from dataclasses import fields

from dendrometer.compare import (
    added_length,
    carry_labels,
    difference,
    matched_points,
    metric_differences,
    nearest,
    removed_length,
)
from dendrometer.metrics import compute_metrics
from dendrometer.schema import AXON, DENDRITE, SOMA, Metrics, Morphology
from dendrometer.skeleton import skeleton_to_morphology

S, A, D = SOMA, AXON, DENDRITE


def cell(rows: list[tuple[float, float, int, int]], name: str = "cell") -> Morphology:
    """A flat Morphology from (x, y, code, parent row) rows, in µm. Row 0 is the soma."""
    table = np.array(rows, dtype=float).reshape(-1, 4)
    xyz = np.column_stack([table[:, 0], table[:, 1], np.zeros(len(table))])
    return Morphology(name, xyz, np.ones(len(table)), table[:, 2].astype(int), table[:, 3].astype(int))


def codes(m: Morphology) -> dict[tuple[float, float], int]:
    """Each point's code, with the point named by its (x, y), so two row orders can be compared."""
    return {(x, y): int(code) for (x, y, _), code in zip(m.xyz.tolist(), m.types.tolist())}


def lengths(m: Morphology) -> tuple[float, float]:
    return compute_metrics(m, DENDRITE).total_length, compute_metrics(m, AXON).total_length


#   The cell as it stands at v1926: a dendrite Y and an axon Y, both on the soma.
#
#        (23, 4)
#   soma ── (10,0) ── (20,0) ─┤                 dendrite: 30 µm
#    │                        (23,-4)
#    (0,-10) ── (0,-20) ─┬─ (3,-24)             axon: 30 µm
#                        └─ (-3,-24)
WHOLE = cell([
    ( 0,   0, S, -1),
    (10,   0, D,  0),
    (20,   0, D,  1),
    (23,   4, D,  2),
    (23,  -4, D,  2),
    ( 0, -10, A,  0),
    ( 0, -20, A,  5),
    ( 3, -24, A,  6),
    (-3, -24, A,  6),
])  # fmt: skip
WHOLE_CODES = codes(WHOLE)

# The same cell as v117 serves it: rows in another order, and every point coded dendrite.
SAME_UNLABELLED = cell([
    ( 0,   0, S, -1),
    ( 0, -10, D,  0),
    (10,   0, D,  0),
    ( 0, -20, D,  1),
    (20,   0, D,  2),
    (-3, -24, D,  3),
    ( 3, -24, D,  3),
    (23,  -4, D,  4),
    (23,   4, D,  4),
])  # fmt: skip

# Merged: the whole cell with three foreign pieces of 20 µm each attached, all coded dendrite.
MERGED = cell([
    (  0,   0, S, -1),
    ( 10,   0, D,  0),
    ( 20,   0, D,  1),
    ( 23,   4, D,  2),
    ( 23,  -4, D,  2),
    (  0, -10, D,  0),
    (  0, -20, D,  5),
    (  3, -24, D,  6),
    ( -3, -24, D,  6),
    (-10, -20, D,  6),   # on axon point (0, -20)
    (-20, -20, D,  9),
    ( 20,  10, D,  2),   # on dendrite point (20, 0)
    ( 20,  20, D, 11),
    (  0,  10, D,  0),   # on the soma
    (  0,  20, D, 13),
])  # fmt: skip

# Cut: the whole cell missing one dendrite tip and one axon tip, all coded dendrite.
CUT = cell([
    ( 0,   0, S, -1),
    (10,   0, D,  0),
    (20,   0, D,  1),
    (23,   4, D,  2),
    ( 0, -10, D,  0),
    ( 0, -20, D,  4),
    ( 3, -24, D,  5),
])  # fmt: skip


def test_an_unlabelled_copy_gets_the_whole_cells_codes():
    carried = carry_labels(SAME_UNLABELLED, WHOLE)
    assert codes(carried) == WHOLE_CODES
    assert lengths(SAME_UNLABELLED) == pytest.approx((60, 0))  # as v117 codes it: all dendrite
    assert lengths(carried) == pytest.approx((30, 30))


def test_a_wrongly_attached_piece_takes_the_code_of_what_it_hangs_from():
    carried = carry_labels(MERGED, WHOLE)
    assert codes(carried) == WHOLE_CODES | {
        (-10, -20): A, (-20, -20): A,  # hung from the axon
        (20, 10): D, (20, 20): D,      # hung from the dendrite
        (0, 10): D, (0, 20): D,        # hung from the soma: coded dendrite, never soma
    }  # fmt: skip
    assert lengths(carried) == pytest.approx((30 + 20 + 20, 30 + 20))


def test_a_cut_cell_keeps_the_codes_of_the_points_it_still_has():
    carried = carry_labels(CUT, WHOLE)
    assert codes(carried) == {point: code for point, code in WHOLE_CODES.items() if point in codes(CUT)}
    assert lengths(carried) == pytest.approx((25, 25))


def test_only_the_code_changes_and_the_inputs_are_left_alone():
    old_types, new_types = MERGED.types.copy(), WHOLE.types.copy()
    carried = carry_labels(MERGED, WHOLE)
    assert carried.neuron_id == MERGED.neuron_id
    assert np.array_equal(carried.xyz, MERGED.xyz)
    assert np.array_equal(carried.radius, MERGED.radius)
    assert np.array_equal(carried.parent_index, MERGED.parent_index)
    assert np.array_equal(MERGED.types, old_types)
    assert np.array_equal(WHOLE.types, new_types)


def test_a_cell_carried_onto_itself_is_unchanged():
    assert np.array_equal(carry_labels(WHOLE, WHOLE).types, WHOLE.types)


# The whole cell with axon point (0, -20) moved sideways. Its two children stay where they were.
def shifted(by_um: float) -> Morphology:
    return cell([
        (    0,   0, S, -1),
        (   10,   0, D,  0),
        (   20,   0, D,  1),
        (   23,   4, D,  2),
        (   23,  -4, D,  2),
        (    0, -10, D,  0),
        (by_um, -20, D,  5),
        (    3, -24, D,  6),
        (   -3, -24, D,  6),
    ])  # fmt: skip


def test_a_point_within_the_matching_distance_is_kept():
    distance, row = nearest(shifted(0.3).xyz, WHOLE.xyz)
    assert distance[6] == pytest.approx(0.3)
    assert row[6] == 6
    assert codes(carry_labels(shifted(0.3), WHOLE))[(0.3, -20)] == A


def test_a_point_beyond_the_matching_distance_takes_its_parents_code():
    # 0.7 µm from every v1926 point, so it is not kept. Its parent (0, -10) is a kept axon point.
    carried = carry_labels(shifted(0.7), WHOLE)
    assert codes(carried)[(0.7, -20)] == A
    # Beside a dendrite the same point would be dendrite: the code comes from the parent, not from nearby.
    beside_dendrite = cell([(0, 0, S, -1), (10, 0, D, 0), (10.7, 0, D, 1)])
    assert codes(carry_labels(beside_dendrite, WHOLE))[(10.7, 0)] == D


def test_the_matching_distance_can_be_changed():
    off_axon = cell([(0, 0, S, -1), (10, 0, D, 0), (0.7, -10, D, 1)])  # hangs from a dendrite, 0.7 µm from the axon
    assert codes(carry_labels(off_axon, WHOLE))[(0.7, -10)] == D                    # not kept: its parent's code
    assert codes(carry_labels(off_axon, WHOLE, distance_um=1.0))[(0.7, -10)] == A   # kept: the axon point's code


def test_a_point_beside_the_soma_is_dendrite_not_soma():
    # (0.3, 0) is within the matching distance of the v1926 soma point, and (0.3, 5) hangs from it.
    old = cell([(0, 0, S, -1), (0.3, 0, D, 0), (0.3, 5, D, 1), (10, 0, D, 0)])
    carried = carry_labels(old, WHOLE)
    assert carried.types.tolist() == [S, D, D, D]


def test_a_chain_of_removed_points_all_take_the_first_kept_code_above_them():
    # Five foreign points in a row, hanging from axon point (3, -24).
    rows = [(0, 0, S, -1), (0, -10, D, 0), (0, -20, D, 1), (3, -24, D, 2)]
    rows += [(3 + 10 * k, -24, D, 2 + k) for k in range(1, 6)]
    carried = carry_labels(cell(rows), WHOLE)
    assert carried.types.tolist() == [S, A, A, A, A, A, A, A, A]


# --- Property tests ---


@st.composite
def labelled_cells(draw) -> Morphology:
    """A random tree with a one-point soma, random axon and dendrite labels, and no two points in one place."""
    n = draw(st.integers(1, 30))
    parent = [-1] + [draw(st.integers(0, i - 1)) for i in range(1, n)]
    types = [SOMA] + [draw(st.sampled_from([AXON, DENDRITE])) for _ in range(n - 1)]
    y = [draw(st.floats(-50, 50)) for _ in range(n)]
    xyz = np.column_stack([np.arange(n) * 2.0, y, np.zeros(n)])  # 2 µm apart in x, so no two points match
    return Morphology("random", xyz, np.ones(n), np.array(types), np.array(parent))


def unlabelled(m: Morphology) -> Morphology:
    return Morphology(m.neuron_id, m.xyz, m.radius, np.where(m.types == SOMA, SOMA, DENDRITE), m.parent_index)


@given(labelled_cells())
def test_any_cell_gets_its_labels_back_from_itself(m: Morphology):
    assert np.array_equal(carry_labels(unlabelled(m), m).types, m.types)


@given(labelled_cells(), labelled_cells())
def test_every_point_ends_up_in_one_compartment(old: Morphology, new: Morphology):
    # Even for two unrelated trees: one soma point, everything else axon or dendrite, no length left out.
    carried = carry_labels(old, new)
    assert carried.types[0] == SOMA
    assert set(carried.types[1:].tolist()) <= {AXON, DENDRITE}
    child = np.arange(1, len(old.parent_index))
    every_segment = np.linalg.norm(old.xyz[child] - old.xyz[old.parent_index[child]], axis=1).sum()
    assert sum(lengths(carried)) == pytest.approx(every_segment)


# --- The six fixture cells (SPEC_V2 §7) ---

# nucleus id, root at v117, root at v1926, then v117's dendrite and axon µm with carried labels.
# The lengths come from the Phase 0 survey, whose script used none of Dendrometer's code.
FIXTURE_CELLS = [
    (588983, "864691135337845734", "864691135572530981", 7126.163,  7603.005),
    (517898, "864691135341159877", "864691135686494647", 3226.026,    43.168),
    (324332, "864691135431750898", "864691135939998724", 2735.639, 14975.803),
    (269485, "864691135730415801", "864691136195284556", 2912.845, 20045.698),
    (269247, "864691135584074360", "864691135479404742", 2858.097,  6824.175),
    (588839, "864691135358985048", "864691136210344892", 5588.845, 12154.260),
]  # fmt: skip
FIXTURE_IDS = [str(nucleus_id) for nucleus_id, *_ in FIXTURE_CELLS]


@pytest.fixture(scope="module")
def fixture_pairs(fixture_skeleton) -> dict[int, tuple[Morphology, Morphology]]:
    """Both versions of each fixture cell, converted once for the whole file."""
    return {
        nucleus_id: (
            skeleton_to_morphology(fixture_skeleton(old_root), old_root)[0],
            skeleton_to_morphology(fixture_skeleton(new_root), new_root)[0],
        )
        for nucleus_id, old_root, new_root, *_ in FIXTURE_CELLS
    }


@pytest.mark.parametrize("nucleus_id, dendrite_um, axon_um", [(c[0], c[3], c[4]) for c in FIXTURE_CELLS], ids=FIXTURE_IDS)
def test_fixture_cells_carry_to_the_surveys_lengths(fixture_pairs, nucleus_id, dendrite_um, axon_um):
    old, new = fixture_pairs[nucleus_id]
    carried = carry_labels(old, new)
    assert lengths(carried) == pytest.approx((dendrite_um, axon_um), abs=0.01)
    assert sum(lengths(carried)) == pytest.approx(sum(lengths(old)), rel=1e-12)  # nothing left out
    assert (carried.types == SOMA).sum() == 1


def test_a_cell_with_no_axon_codes_at_v117_gets_an_axon(fixture_pairs):
    old, new = fixture_pairs[517898]
    assert lengths(old)[1] == 0  # the service coded none of this v117 skeleton as axon
    assert lengths(carry_labels(old, new))[1] > 40


def test_a_cell_with_the_same_points_at_both_versions_keeps_its_codes(fixture_pairs):
    # Nucleus 269247 has two root ids and the same points, edges and codes at both.
    old, new = fixture_pairs[269247]
    assert np.array_equal(carry_labels(old, new).types, old.types)
    assert np.array_equal(old.types, new.types)


# --- On Cal's machine: the cache ---


def cached_skeleton(microns_cache, root_id: str) -> dict:
    with np.load(microns_cache / "skeletons" / f"{root_id}.npz") as saved:
        return {name: saved[name] for name in saved.files}


def test_carried_codes_agree_with_the_services_own_where_it_codes_both_versions(microns_cache):
    # SPEC_V2 §5: 1,146 cells have axon codes at both versions. Over their kept points,
    # the service's v117 code and the carried code agree at 99.5%, give or take 0.1.
    with (microns_cache / "cohort.csv").open(newline="") as f:
        cohort = list(csv.DictReader(f))
    cells = kept_points = same_code = 0
    for row in cohort:
        old_sk = cached_skeleton(microns_cache, row["root_id_v117"])
        new_sk = cached_skeleton(microns_cache, row["root_id_v1926"])
        if not (old_sk["compartment"] == AXON).any() or not (new_sk["compartment"] == AXON).any():
            continue  # checked before converting, which is the slow part
        old, _ = skeleton_to_morphology(old_sk, row["root_id_v117"])
        new, _ = skeleton_to_morphology(new_sk, row["root_id_v1926"])
        distance, _ = nearest(old.xyz, new.xyz)
        kept = distance <= 0.5
        cells += 1
        kept_points += int(kept.sum())
        same_code += int((carry_labels(old, new).types[kept] == old.types[kept]).sum())
    assert cells == 1146
    assert 100 * same_code / kept_points == pytest.approx(99.5, abs=0.1)


# ===================== Tier 7: differences, added and removed length (SPEC_V2 §6) =====================

NOTHING = {"total": 0.0, "dendrite": 0.0, "axon": 0.0}
METRIC_NAMES = [field.name for field in fields(Metrics)]


def differences(old: Morphology, new: Morphology, compartment: int) -> dict[str, float | None]:
    """The differences as the comparison takes them: `old` is measured with carried labels."""
    return metric_differences(compute_metrics(carry_labels(old, new), compartment), compute_metrics(new, compartment))


# --- Differences ---


def test_difference_is_a_percentage_of_the_new_value():
    assert difference(75, 100) == pytest.approx(-25)  # the old cell had less
    assert difference(150, 100) == pytest.approx(50)
    assert difference(7, 7) == 0


def test_difference_when_the_new_value_is_zero():
    assert difference(0, 0) == 0     # nothing at either version: no difference
    assert difference(3, 0) is None  # undefined: there is nothing to take a percentage of


def test_a_cut_cell_was_short_on_every_metric_the_cut_touched():
    # CUT lost one of the dendrite's two tips, and with it the dendrite's only bifurcation.
    assert differences(CUT, WHOLE, D) == pytest.approx({
        "total_length": (25 - 30) / 30 * 100,
        "n_stems": 0,
        "n_bifurcations": -100,
        "n_tips": -50,
        "n_branches": (1 - 3) / 3 * 100,
        "max_branch_order": -100,
        "max_path_distance": 0,
        "max_euclidean_distance": 0,
    })


def test_a_merged_cell_had_more():
    assert differences(MERGED, WHOLE, D)["total_length"] == pytest.approx((70 - 30) / 30 * 100)
    assert differences(MERGED, WHOLE, A)["total_length"] == pytest.approx((50 - 30) / 30 * 100)
    assert differences(MERGED, WHOLE, D)["n_stems"] == pytest.approx(100)  # the piece on the soma is a second stem


def test_a_metric_that_is_zero_only_at_the_new_version_has_no_difference():
    # At v1926 the dendrite is one unbranched line. At v117 a foreign piece hung from its middle.
    new = cell([(0, 0, S, -1), (10, 0, D, 0), (20, 0, D, 1)])
    old = cell([(0, 0, S, -1), (10, 0, D, 0), (20, 0, D, 1), (10, 10, D, 1)])
    found = differences(old, new, D)
    assert found["n_bifurcations"] is None    # 1 against 0
    assert found["max_branch_order"] is None  # 1 against 0
    assert found["n_tips"] == pytest.approx(100)
    assert found["total_length"] == pytest.approx(50)
    assert differences(old, new, A) == dict.fromkeys(METRIC_NAMES, 0.0)  # no axon at either version


def test_differences_are_keyed_by_the_eight_metric_names():
    assert list(differences(CUT, WHOLE, D)) == METRIC_NAMES


# --- Added and removed length ---


def test_merged_against_whole_removes_the_glued_on_pieces_and_adds_nothing():
    # Three foreign pieces of 20 µm: one on the axon, one on the dendrite, one on the soma (dendrite).
    assert removed_length(MERGED, WHOLE) == pytest.approx({"total": 60, "dendrite": 40, "axon": 20})
    assert added_length(MERGED, WHOLE) == NOTHING


def test_cut_against_whole_adds_the_missing_tips_and_removes_nothing():
    # Each missing tip is 5 µm from its parent: (20, 0) to (23, -4), and (0, -20) to (-3, -24).
    assert added_length(CUT, WHOLE) == pytest.approx({"total": 10, "dendrite": 5, "axon": 5})
    assert removed_length(CUT, WHOLE) == NOTHING


def test_the_same_points_in_another_order_add_and_remove_nothing():
    assert added_length(SAME_UNLABELLED, WHOLE) == NOTHING
    assert removed_length(SAME_UNLABELLED, WHOLE) == NOTHING


def test_removed_length_goes_by_carried_codes_not_the_ones_the_old_cell_came_with():
    as_axon = Morphology("m", MERGED.xyz, MERGED.radius, np.where(MERGED.types == S, S, A), MERGED.parent_index)
    assert removed_length(as_axon, WHOLE) == removed_length(MERGED, WHOLE)


def test_a_point_that_moved_a_little_is_neither_added_nor_removed():
    assert added_length(shifted(0.3), WHOLE) == NOTHING
    assert removed_length(shifted(0.3), WHOLE) == NOTHING


def test_a_point_that_moved_too_far_is_both_removed_and_added():
    # Axon point (0, -20) sits at (0.7, -20) in the old cell. Only its own segment counts, at each
    # version's length: its two children are where they were, so they are neither added nor removed.
    old_segment = float(np.hypot(0.7, 10))
    assert removed_length(shifted(0.7), WHOLE) == pytest.approx({"total": old_segment, "dendrite": 0, "axon": old_segment})
    assert added_length(shifted(0.7), WHOLE) == pytest.approx({"total": 10, "dendrite": 0, "axon": 10})


def test_added_and_removed_take_the_matching_distance():
    assert added_length(shifted(0.7), WHOLE, distance_um=1.0) == NOTHING
    assert removed_length(shifted(0.7), WHOLE, distance_um=1.0) == NOTHING


def test_matched_points_are_the_ones_the_other_version_also_has():
    # WHOLE against CUT: every point but the two tips CUT is missing.
    missing = [(23.0, -4.0), (-3.0, -24.0)]
    assert [tuple(xy) for xy in WHOLE.xyz[~matched_points(WHOLE, CUT), :2].tolist()] == missing
    assert matched_points(CUT, WHOLE).all()
    assert matched_points(WHOLE, shifted(0.3)).all()
    assert (~matched_points(WHOLE, shifted(0.7))).sum() == 1
    assert matched_points(WHOLE, shifted(0.7), distance_um=1.0).all()


@given(labelled_cells(), labelled_cells())
def test_unmatched_points_are_what_added_and_removed_length_count(a: Morphology, b: Morphology):
    lone = ~matched_points(b, a)
    lone[0] = False  # the soma has no segment
    length = float(np.linalg.norm(b.xyz[lone] - b.xyz[b.parent_index[lone]], axis=1).sum())
    assert added_length(a, b)["total"] == pytest.approx(length)
    assert removed_length(b, a)["total"] == pytest.approx(length)


# --- Property tests ---


@given(labelled_cells())
def test_any_cell_against_itself_has_no_difference_and_no_change(m: Morphology):
    assert added_length(m, m) == NOTHING
    assert removed_length(m, m) == NOTHING
    for compartment in (D, A):
        assert differences(m, m, compartment) == dict.fromkeys(METRIC_NAMES, 0.0)


@given(labelled_cells(), labelled_cells())
def test_added_one_way_is_removed_the_other_way(a: Morphology, b: Morphology):
    # Even for two unrelated trees. Totals ignore the codes, so they must agree exactly.
    added, removed = added_length(a, b), removed_length(b, a)
    assert added["total"] == removed["total"]
    # With a one-point soma, every segment is dendrite or axon.
    assert added["dendrite"] + added["axon"] == pytest.approx(added["total"])
    assert removed["dendrite"] + removed["axon"] == pytest.approx(removed["total"])
    assert 0 <= added["total"] <= sum(lengths(b)) + 1e-9


# --- The six fixture cells ---

# nucleus id, then added and removed length in µm, each as (total, dendrite, axon).
# From this code's own run, which the survey confirms: over the whole cache, a throwaway
# matched added_length and removed_length to gap_cells.csv for every measured cell.
FIXTURE_CHANGES = [
    (588983, (  118.643,  118.643,     0.000), (   4.548,   4.548,    0.000)),
    (517898, ( 7560.440, 1233.986,  6326.455), ( 124.081, 122.783,    1.298)),
    (324332, (25226.305,  998.649, 24227.656), (8980.784,  51.092, 8929.692)),
    (269485, ( 1208.739,  164.139,  1044.601), ( 750.006,   1.841,  748.165)),
    (269247, (    0.000,    0.000,     0.000), (   0.000,   0.000,    0.000)),
    (588839, (  186.165,  186.165,     0.000), (  16.893,  16.893,    0.000)),
]  # fmt: skip


@pytest.mark.parametrize("nucleus_id, added, removed", FIXTURE_CHANGES, ids=FIXTURE_IDS)
def test_fixture_cells_added_and_removed_length(fixture_pairs, nucleus_id, added, removed):
    old, new = fixture_pairs[nucleus_id]
    assert tuple(added_length(old, new).values()) == pytest.approx(added, abs=0.01)
    assert tuple(removed_length(old, new).values()) == pytest.approx(removed, abs=0.01)


def test_a_cell_with_the_same_points_under_two_root_ids_has_no_difference_and_no_change(fixture_pairs):
    # Tier 7: nucleus 269247. Only the radius differs between its two skeletons.
    old, new = fixture_pairs[269247]
    assert added_length(old, new) == NOTHING
    assert removed_length(old, new) == NOTHING
    for compartment in (D, A):
        assert differences(old, new, compartment) == dict.fromkeys(METRIC_NAMES, 0.0)
