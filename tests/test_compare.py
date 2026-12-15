"""Tier 6: compartment labels carried from v1926 to v117 (SPEC_V2 §5, §7).

Hand-built whole, merged and cut versions of one cell, property tests, and the six
fixture cells. The last test opens the cache, so it runs on Cal's machine and skips elsewhere.
"""

import csv

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from dendrometer.compare import carry_labels, nearest
from dendrometer.metrics import compute_metrics
from dendrometer.schema import AXON, DENDRITE, SOMA, Morphology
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
