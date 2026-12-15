"""The per-cell MICrONS run (SPEC_V2 §8): one result per cell, three statuses, safe writes.
Tier 7: the comparison each result holds (SPEC_V2 §6, §7).

Hand-built cells with a fetch that reads a dictionary, then the six fixture cells
with a fetch that reads their files. The last test opens the cache, so it runs on
Cal's machine and skips elsewhere.
"""

import json
from pathlib import Path

import numpy as np
import pytest

from dendrometer import microns
from dendrometer.microns import cache_fetch, read_cohort, run_cell, write_result
from dendrometer.schema import AXON, DENDRITE, SOMA, CohortCell, IssueCode

S, A, D = SOMA, AXON, DENDRITE
REPO = Path(__file__).parent.parent
FIXTURE_SKELETONS = REPO / "data" / "fixtures" / "microns" / "skeletons"


def skeleton_of(rows: list[tuple[float, float, int, int]]) -> dict:
    """A skeleton as the cache holds it, from (x µm, y µm, code, parent row) rows with the soma in row 0.

    Written the way MICrONS serves one: nanometres, the soma moved to the last row, edges with no direction.
    """
    table = np.array(rows, dtype=float).reshape(-1, 4)
    n = len(table)
    new_row = np.append(n - 1, np.arange(n - 1))  # the soma goes last; every other row moves up one
    order = np.argsort(new_row)
    vertices = np.column_stack([table[:, 0], table[:, 1], np.zeros(n)]) * 1000
    parent = table[:, 3].astype(int)
    return {
        "vertices": vertices[order],
        "edges": np.array([(new_row[i], new_row[parent[i]]) for i in range(1, n)], dtype=int).reshape(-1, 2),
        "radius": np.full(n, 100.0),
        "compartment": table[:, 2].astype(int)[order],
        "root": np.int64(n - 1),
    }


# The same hand-built cell as tests/test_compare.py: a dendrite Y and an axon Y of 30 µm each.
WHOLE = [
    ( 0,   0, S, -1),
    (10,   0, D,  0),
    (20,   0, D,  1),
    (23,   4, D,  2),
    (23,  -4, D,  2),
    ( 0, -10, A,  0),
    ( 0, -20, A,  5),
    ( 3, -24, A,  6),
    (-3, -24, A,  6),
]  # fmt: skip

# As v117 might hold it: every point coded dendrite, and a foreign 20 µm piece on the axon,
# on a dendrite and on the soma.
MERGED = [(x, y, D if code == A else code, parent) for x, y, code, parent in WHOLE] + [
    (-10, -20, D,  6),
    (-20, -20, D,  9),
    ( 20,  10, D,  2),
    ( 20,  20, D, 11),
    (  0,  10, D,  0),
    (  0,  20, D, 13),
]  # fmt: skip

OLD_ROOT = "864691135000000117"
NEW_ROOT = "864691135000001926"
CELL = CohortCell(424242, OLD_ROOT, NEW_ROOT, "dendrite_extended", "axon_fully_extended")


def fetch_from(skeletons: dict[str, dict]):
    """A fetch that reads a dictionary of hand-built skeletons. A missing root id raises KeyError."""
    return skeletons.__getitem__


def test_an_ok_result_holds_ids_points_metrics_and_issues():
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(MERGED), NEW_ROOT: skeleton_of(WHOLE)}))
    assert list(result) == [
        "nucleus_id", "status", "root_id_v117", "root_id_v1926", "same_id",
        "strategy_dendrite", "strategy_axon", "points", "metrics",
        "differences", "added_um", "removed_um", "length_change_um", "issues",
    ]  # fmt: skip
    assert result["status"] == "ok"
    assert result["nucleus_id"] == 424242
    assert (result["root_id_v117"], result["root_id_v1926"]) == (OLD_ROOT, NEW_ROOT)
    assert result["same_id"] is False
    assert (result["strategy_dendrite"], result["strategy_axon"]) == ("dendrite_extended", "axon_fully_extended")
    assert result["points"] == {"v117": 15, "v1926": 9}
    assert result["metrics"]["v1926"]["dendrite"] == pytest.approx({
        "total_length": 30, "n_stems": 1, "n_bifurcations": 1, "n_tips": 2, "n_branches": 3,
        "max_branch_order": 1, "max_path_distance": 25, "max_euclidean_distance": 545**0.5,
    })  # fmt: skip
    assert result["metrics"]["v1926"]["axon"]["total_length"] == pytest.approx(30)
    # Two of the foreign pieces join at a point that already had two children.
    assert result["issues"] == {
        "v117": [{"code": IssueCode.MULTIFURCATION, "detail": "2 points with 3 or more children of their own compartment"}],
        "v1926": [],
    }


def test_v117_is_measured_with_carried_labels():
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(MERGED), NEW_ROOT: skeleton_of(WHOLE)}))
    v117 = result["metrics"]["v117"]
    # With its own codes the v117 cell would be 120 µm of dendrite and no axon.
    assert v117["dendrite"]["total_length"] == pytest.approx(30 + 20 + 20)
    assert v117["axon"]["total_length"] == pytest.approx(30 + 20)
    assert v117["dendrite"]["n_stems"] == 2  # the cell's own stem, and the piece on the soma
    assert v117["axon"]["n_tips"] == 3


def test_v117_issues_come_from_the_carried_labels():
    # A fork with two dendrite children and an axon child. Coded all dendrite, as v117 is here,
    # the fork has three dendrite children. With v1926's codes carried over it has two.
    fork = [(0, 0, S, -1), (10, 0, D, 0), (20, 5, D, 1), (20, -5, D, 1), (10, -10, A, 1)]
    unlabelled = [(x, y, D if code == A else code, parent) for x, y, code, parent in fork]
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(unlabelled), NEW_ROOT: skeleton_of(fork)}))
    assert result["issues"] == {"v117": [], "v1926": []}

    # And a warning the carried labels do raise is reported, with its count.
    trifork = [(0, 0, S, -1), (10, 0, D, 0), (20, 5, D, 1), (20, -5, D, 1), (20, 0, D, 1)]
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(trifork), NEW_ROOT: skeleton_of(trifork)}))
    expected = [{"code": IssueCode.MULTIFURCATION, "detail": "1 points with 3 or more children of their own compartment"}]
    assert result["issues"] == {"v117": expected, "v1926": expected}


def test_a_cell_with_the_same_root_id_at_both_releases():
    cell = CohortCell(7, NEW_ROOT, NEW_ROOT, "dendrite_clean", "none")
    result = run_cell(cell, fetch_from({NEW_ROOT: skeleton_of(WHOLE)}))
    assert result["status"] == "ok"
    assert result["same_id"] is True
    assert result["metrics"]["v117"] == result["metrics"]["v1926"]
    assert result["points"] == {"v117": 9, "v1926": 9}


def test_a_v117_fragment_is_not_measured():
    # Nine cohort cells have a v117 skeleton that is one dendrite-coded point (SPEC_V2 §3.2).
    fragment = {
        "vertices": np.array([[1000.0, 2000.0, 3000.0]]), "edges": np.zeros((0, 2), dtype=int),
        "radius": np.array([np.nan]), "compartment": np.array([D]), "root": np.int64(0),
    }  # fmt: skip
    result = run_cell(CELL, fetch_from({OLD_ROOT: fragment, NEW_ROOT: skeleton_of(WHOLE)}))
    assert list(result) == [
        "nucleus_id", "status", "root_id_v117", "root_id_v1926", "same_id",
        "strategy_dendrite", "strategy_axon", "reason",
    ]  # fmt: skip
    assert result["status"] == "not_measured"
    assert result["reason"] == "the v117 skeleton has no soma point"


def test_a_missing_skeleton_fails_the_cell_without_raising():
    result = run_cell(CELL, fetch_from({NEW_ROOT: skeleton_of(WHOLE)}))  # no v117 skeleton
    assert list(result) == [
        "nucleus_id", "status", "root_id_v117", "root_id_v1926", "same_id",
        "strategy_dendrite", "strategy_axon", "error",
    ]  # fmt: skip
    assert result["status"] == "failed"
    assert result["error"] == f"KeyError: '{OLD_ROOT}'"


def test_a_skeleton_in_two_pieces_fails_the_cell_with_the_converters_message():
    broken = skeleton_of(WHOLE)
    broken["edges"] = broken["edges"][:-1]  # drop one edge: its point is cut off
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(WHOLE), NEW_ROOT: broken}))
    assert result["status"] == "failed"
    assert result["error"] == f"ValueError: {NEW_ROOT}: more than one piece; the walk from the soma reached 8 of 9 points"


def test_any_error_at_all_becomes_a_failed_result():
    def fetch(root_id: str):
        raise RuntimeError("disk on fire")

    result = run_cell(CELL, fetch)
    assert (result["status"], result["error"]) == ("failed", "RuntimeError: disk on fire")


@pytest.mark.parametrize("skeletons", [
    {OLD_ROOT: skeleton_of(MERGED), NEW_ROOT: skeleton_of(WHOLE)},
    {NEW_ROOT: skeleton_of(WHOLE)},
], ids=["ok", "failed"])  # fmt: skip
def test_a_result_survives_json_with_its_ids_intact(skeletons):
    result = run_cell(CELL, fetch_from(skeletons))
    back = json.loads(json.dumps(result, allow_nan=False))
    assert back == json.loads(json.dumps(result))
    assert back["root_id_v117"] == OLD_ROOT  # a string, so all 18 digits survive
    assert isinstance(back["nucleus_id"], int)


# --- The comparison (Tier 7) ---

# The whole cell missing one dendrite tip and one axon tip of 5 µm each, every point coded dendrite.
CUT = [
    ( 0,   0, S, -1),
    (10,   0, D,  0),
    (20,   0, D,  1),
    (23,   4, D,  2),
    ( 0, -10, D,  0),
    ( 0, -20, D,  4),
    ( 3, -24, D,  5),
]  # fmt: skip

NOTHING = {"total": 0.0, "dendrite": 0.0, "axon": 0.0}
METRIC_NAMES = [
    "total_length", "n_stems", "n_bifurcations", "n_tips", "n_branches",
    "max_branch_order", "max_path_distance", "max_euclidean_distance",
]  # fmt: skip
NO_DIFFERENCE = {"dendrite": dict.fromkeys(METRIC_NAMES, 0.0), "axon": dict.fromkeys(METRIC_NAMES, 0.0)}


def test_a_merged_cell_had_more_and_what_was_glued_on_is_removed():
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(MERGED), NEW_ROOT: skeleton_of(WHOLE)}))
    differences = result["differences"]
    assert list(differences) == ["dendrite", "axon"]
    assert list(differences["dendrite"]) == METRIC_NAMES
    assert differences["dendrite"]["total_length"] == pytest.approx((70 - 30) / 30 * 100)
    assert differences["dendrite"]["n_stems"] == pytest.approx(100)  # the piece on the soma is a second stem
    assert differences["axon"]["total_length"] == pytest.approx((50 - 30) / 30 * 100)
    assert differences["axon"]["n_tips"] == pytest.approx(50)
    assert result["added_um"] == NOTHING
    assert result["removed_um"] == pytest.approx({"total": 60, "dendrite": 40, "axon": 20})
    # v1926 minus v117: the cell lost 60 µm, and that is exactly what was removed.
    assert result["length_change_um"] == pytest.approx({"net": -60, "added_minus_removed": -60, "gap": 0})


def test_a_cut_cell_had_less_and_what_was_missing_is_added():
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(CUT), NEW_ROOT: skeleton_of(WHOLE)}))
    assert result["differences"]["dendrite"]["total_length"] == pytest.approx((25 - 30) / 30 * 100)
    assert result["differences"]["dendrite"]["n_tips"] == pytest.approx(-50)
    assert result["differences"]["axon"]["total_length"] == pytest.approx((25 - 30) / 30 * 100)
    assert result["added_um"] == pytest.approx({"total": 10, "dendrite": 5, "axon": 5})
    assert result["removed_um"] == NOTHING
    assert result["length_change_um"] == pytest.approx({"net": 10, "added_minus_removed": 10, "gap": 0})


def test_a_moved_point_leaves_a_gap_between_added_minus_removed_and_net_change():
    # Axon point (0, -20) sat 0.7 µm to the side at v117: too far to match, so its segment is both
    # removed and added. Each version also measures the two segments below it at its own length.
    moved = [(0.7, y, code, parent) if (x, y) == (0, -20) else (x, y, code, parent) for x, y, code, parent in WHOLE]
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(moved), NEW_ROOT: skeleton_of(WHOLE)}))
    old_segment = float(np.hypot(0.7, 10))
    old_tips = float(np.hypot(2.3, 4) + np.hypot(3.7, 4))  # (0.7, -20) to (3, -24) and to (-3, -24)
    change = result["length_change_um"]
    assert change["added_minus_removed"] == pytest.approx(10 - old_segment)
    assert change["net"] == pytest.approx((10 + 5 + 5) - (old_segment + old_tips))
    assert change["gap"] == pytest.approx(change["added_minus_removed"] - change["net"])
    assert abs(change["gap"]) > 0.01


def test_an_undefined_difference_is_none_and_is_null_in_json():
    # At v1926 the dendrite is one unbranched line. At v117 a foreign piece hung from its middle.
    new = [(0, 0, S, -1), (10, 0, D, 0), (20, 0, D, 1)]
    old = new + [(10, 10, D, 1)]
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(old), NEW_ROOT: skeleton_of(new)}))
    assert result["differences"]["dendrite"]["n_bifurcations"] is None  # 1 against 0
    assert result["differences"]["dendrite"]["max_branch_order"] is None
    assert result["differences"]["dendrite"]["total_length"] == pytest.approx(50)
    assert result["differences"]["axon"] == dict.fromkeys(METRIC_NAMES, 0.0)  # no axon at either version
    text = json.dumps(result, allow_nan=False)
    assert '"n_bifurcations": null' in text
    assert json.loads(text)["differences"]["dendrite"]["n_bifurcations"] is None


def test_a_cell_with_the_same_root_id_has_no_difference_and_no_change():
    cell = CohortCell(7, NEW_ROOT, NEW_ROOT, "dendrite_clean", "none")
    result = run_cell(cell, fetch_from({NEW_ROOT: skeleton_of(WHOLE)}))
    assert result["differences"] == NO_DIFFERENCE
    assert result["added_um"] == NOTHING
    assert result["removed_um"] == NOTHING
    assert result["length_change_um"] == {"net": 0.0, "added_minus_removed": 0.0, "gap": 0.0}


# --- write_result ---


def test_write_result_writes_one_file_named_by_nucleus_id(tmp_path):
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(MERGED), NEW_ROOT: skeleton_of(WHOLE)}))
    out = tmp_path / "results" / "cells"  # not there yet
    path = write_result(result, out)
    assert path == out / "424242.json"
    assert json.loads(path.read_text()) == json.loads(json.dumps(result))
    assert path.read_text().endswith("}\n")
    assert [p.name for p in out.iterdir()] == ["424242.json"]  # the temporary file is gone


def test_write_result_replaces_an_earlier_result(tmp_path):
    write_result({"nucleus_id": 5, "status": "failed", "error": "first run"}, tmp_path)
    write_result({"nucleus_id": 5, "status": "ok"}, tmp_path)
    assert json.loads((tmp_path / "5.json").read_text()) == {"nucleus_id": 5, "status": "ok"}


def test_a_crash_while_writing_leaves_the_earlier_file_whole(tmp_path, monkeypatch):
    write_result({"nucleus_id": 5, "status": "ok", "note": "from an earlier run"}, tmp_path)

    def half_written(self, text, **kwargs):
        with self.open("w") as f:
            f.write(text[: len(text) // 2])
        raise OSError("the power went out")

    monkeypatch.setattr(Path, "write_text", half_written)
    with pytest.raises(OSError, match="the power went out"):
        write_result({"nucleus_id": 5, "status": "ok", "note": "from this run"}, tmp_path)
    monkeypatch.undo()

    assert json.loads((tmp_path / "5.json").read_text())["note"] == "from an earlier run"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["5.json", "5.json.part"]  # the half file has another name


def test_write_result_refuses_a_value_json_cannot_hold(tmp_path):
    with pytest.raises(ValueError):
        write_result({"nucleus_id": 5, "value": float("nan")}, tmp_path)
    assert not (tmp_path / "5.json").exists()


# --- read_cohort and cache_fetch ---


def test_read_cohort_keeps_root_ids_as_text(tmp_path):
    path = tmp_path / "cohort.csv"
    path.write_text(
        "nucleus_id,root_id_v117,root_id_v1926,strategy_dendrite,strategy_axon\n"
        "588983,864691135337845734,864691135572530981,dendrite_extended,axon_fully_extended\n"
    )
    assert read_cohort(path) == [
        CohortCell(588983, "864691135337845734", "864691135572530981", "dendrite_extended", "axon_fully_extended")
    ]


def test_read_cohort_on_the_committed_table():
    cells = read_cohort(REPO / "data" / "microns" / "cohort.csv")
    assert len(cells) == 2167
    assert len({cell.nucleus_id for cell in cells}) == 2167
    assert all(isinstance(cell.nucleus_id, int) for cell in cells)
    assert all(len(root_id) == 18 and root_id.isdigit() for cell in cells for root_id in (cell.root_id_v117, cell.root_id_v1926))
    assert sum(cell.root_id_v117 == cell.root_id_v1926 for cell in cells) == 68


def test_cache_fetch_reads_a_skeleton_file_by_root_id(tmp_path):
    np.savez_compressed(tmp_path / f"{NEW_ROOT}.npz", **skeleton_of(WHOLE))
    fetch = cache_fetch(tmp_path)
    sk = fetch(NEW_ROOT)
    assert sorted(sk) == ["compartment", "edges", "radius", "root", "vertices"]
    assert np.array_equal(sk["vertices"], skeleton_of(WHOLE)["vertices"])
    with pytest.raises(FileNotFoundError):
        fetch(OLD_ROOT)


def test_a_file_missing_from_the_cache_fails_only_its_cell(tmp_path):
    np.savez_compressed(tmp_path / f"{NEW_ROOT}.npz", **skeleton_of(WHOLE))
    result = run_cell(CELL, cache_fetch(tmp_path))
    assert result["status"] == "failed"
    assert result["error"].startswith("FileNotFoundError")
    assert OLD_ROOT in result["error"]


# --- The six fixture cells (SPEC_V2 §7) ---

# nucleus id, then dendrite µm, dendrite tips, axon µm and axon tips at v1926 (the §7 table),
# then dendrite µm and axon µm at v117 with carried labels (the Phase 0 survey).
FIXTURE_CELLS = [
    (588983, 7243.2, 65,  7603.0,  33, 7126.163,  7603.005),
    (517898, 4350.4, 55,  6360.1,  46, 3226.026,    43.168),
    (324332, 3667.9, 35, 30283.7, 210, 2735.639, 14975.803),
    (269485, 3075.1, 31, 20342.7, 197, 2912.845, 20045.698),
    (269247, 2858.1, 16,  6824.2,  53, 2858.097,  6824.175),
    (588839, 5756.2, 39, 12154.3,  43, 5588.845, 12154.260),
]  # fmt: skip


@pytest.fixture(scope="module")
def fixture_results() -> dict[int, dict]:
    """run_cell on each fixture cell, with the cell read from the committed cohort table."""
    cohort = {cell.nucleus_id: cell for cell in read_cohort(REPO / "data" / "microns" / "cohort.csv")}
    fetch = cache_fetch(FIXTURE_SKELETONS)
    return {nucleus_id: run_cell(cohort[nucleus_id], fetch) for nucleus_id, *_ in FIXTURE_CELLS}


@pytest.mark.parametrize("nucleus_id, dendrite_um, dendrite_tips, axon_um, axon_tips, old_dendrite_um, old_axon_um",
                         FIXTURE_CELLS, ids=[str(row[0]) for row in FIXTURE_CELLS])  # fmt: skip
def test_fixture_cells_run_end_to_end(
    fixture_results, nucleus_id, dendrite_um, dendrite_tips, axon_um, axon_tips, old_dendrite_um, old_axon_um
):
    result = fixture_results[nucleus_id]
    assert result["status"] == "ok", result.get("error")
    new, old = result["metrics"]["v1926"], result["metrics"]["v117"]
    assert new["dendrite"]["total_length"] == pytest.approx(dendrite_um, abs=0.1)
    assert new["dendrite"]["n_tips"] == dendrite_tips
    assert new["axon"]["total_length"] == pytest.approx(axon_um, abs=0.1)
    assert new["axon"]["n_tips"] == axon_tips
    assert old["dendrite"]["total_length"] == pytest.approx(old_dendrite_um, abs=0.01)
    assert old["axon"]["total_length"] == pytest.approx(old_axon_um, abs=0.01)
    json.dumps(result, allow_nan=False)


def test_a_cell_with_the_same_points_under_two_root_ids_measures_the_same_twice(fixture_results):
    result = fixture_results[269247]
    assert result["same_id"] is False
    assert result["metrics"]["v117"] == result["metrics"]["v1926"]


def test_run_cell_reads_nothing_itself(monkeypatch):
    # The only way in is the fetch it is given, which is what lets these tests use a dictionary.
    def no_reading(*args, **kwargs):
        raise AssertionError("run_cell opened a file")

    monkeypatch.setattr(microns.np, "load", no_reading)
    result = run_cell(CELL, fetch_from({OLD_ROOT: skeleton_of(MERGED), NEW_ROOT: skeleton_of(WHOLE)}))
    assert result["status"] == "ok"


# --- The comparison on the fixture cells (Tier 7) ---

# nucleus id, then added and removed length in µm (as tests/test_compare.py has them), and the gap
# between added minus removed and the net change in total length.
FIXTURE_CHANGES = [
    (588983,   118.643,    4.548, -2.988),
    (517898,  7560.440,  124.081, -4.978),
    (324332, 25226.305, 8980.784,  5.436),
    (269485,  1208.739,  750.006, -0.603),
    (269247,     0.000,    0.000,  0.000),
    (588839,   186.165,   16.893,  1.877),
]  # fmt: skip


def both_compartments(metrics: dict) -> float:
    return metrics["dendrite"]["total_length"] + metrics["axon"]["total_length"]


@pytest.mark.parametrize("nucleus_id, added_um, removed_um, gap_um", FIXTURE_CHANGES,
                         ids=[str(row[0]) for row in FIXTURE_CHANGES])  # fmt: skip
def test_fixture_cells_hold_the_comparison(fixture_results, nucleus_id, added_um, removed_um, gap_um):
    result = fixture_results[nucleus_id]
    old, new, change = result["metrics"]["v117"], result["metrics"]["v1926"], result["length_change_um"]
    assert result["added_um"]["total"] == pytest.approx(added_um, abs=0.01)
    assert result["removed_um"]["total"] == pytest.approx(removed_um, abs=0.01)
    assert change["net"] == pytest.approx(both_compartments(new) - both_compartments(old))
    assert change["gap"] == pytest.approx(gap_um, abs=0.01)  # close to zero, not zero (SPEC_V2 §6)
    for name in ("dendrite", "axon"):
        expected = (old[name]["total_length"] - new[name]["total_length"]) / new[name]["total_length"] * 100
        assert result["differences"][name]["total_length"] == pytest.approx(expected)


def test_a_cell_with_the_same_points_under_two_root_ids_has_no_difference(fixture_results):
    # Tier 7: nucleus 269247. Two root ids, the same points, edges and codes.
    result = fixture_results[269247]
    assert result["differences"] == NO_DIFFERENCE
    assert result["added_um"] == NOTHING
    assert result["removed_um"] == NOTHING


# --- On Cal's machine: the cache ---


def test_every_same_id_cell_has_a_difference_of_exactly_zero(microns_cache):
    # Tier 7. 68 cohort cells have the same root id at both releases (SPEC_V2 §3.2).
    same_id = [cell for cell in read_cohort(microns_cache / "cohort.csv") if cell.root_id_v117 == cell.root_id_v1926]
    assert len(same_id) == 68
    fetch = cache_fetch(microns_cache / "skeletons")
    for cell in same_id:
        result = run_cell(cell, fetch)
        assert result["status"] == "ok", (cell.nucleus_id, result.get("error"))
        assert result["differences"] == NO_DIFFERENCE, cell.nucleus_id
        assert result["added_um"] == NOTHING, cell.nucleus_id
        assert result["removed_um"] == NOTHING, cell.nucleus_id
