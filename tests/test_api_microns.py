"""The MICrONS endpoints (SPEC_V2 §8): /microns/cells, /microns/cells/{nucleus_id} and its /morphology,
/microns/summary, and Tiers 5 to 7 in /validation.

The results are the ones `dendrometer microns` writes for a small cache: the six fixture cells,
plus three hand-built cells that end up not measured, failed, and measured with an undefined difference.
"""

import csv
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.main import NO_MICRONS, create_app
from dendrometer import cli
from dendrometer.schema import DENDRITE, SOMA

S, D = SOMA, DENDRITE
REPO = Path(__file__).parent.parent
FIXTURE_NUCLEI = {269247, 269485, 324332, 517898, 588839, 588983}
COHORT_COLUMNS = ["nucleus_id", "root_id_v117", "root_id_v1926", "strategy_dendrite", "strategy_axon"]

# The four files `dendrometer run` writes, as small as the app accepts: the v1 endpoints are not under test here.
V1_RESULTS = {
    "neurons.json": [], "issues.json": {}, "tier2.json": {"passed": True},
    "tier4.json": {"tier4a": {"passed": True}, "tier4b": {"passed": True}},
}  # fmt: skip


def skeleton_of(rows: list[tuple[float, float, int, int]]) -> dict:
    """A skeleton as the cache holds it, from (x µm, y µm, code, parent row) rows with the soma in row 0."""
    table = np.array(rows, dtype=float).reshape(-1, 4)
    n = len(table)
    parent = table[:, 3].astype(int)
    return {
        "vertices": np.column_stack([table[:, 0], table[:, 1], np.zeros(n)]) * 1000,
        "edges": np.array([(i, parent[i]) for i in range(1, n)], dtype=int).reshape(-1, 2),
        "radius": np.full(n, 100.0),
        "compartment": table[:, 2].astype(int),
        "root": np.int64(0),
    }


# Three hand-built cells, each with an 18-digit root id like the real ones.
EXTRA_CELLS = [
    # A one-point v117 skeleton with no soma: not measured.
    {"nucleus_id": 900001, "root_id_v117": "864691130000000001", "root_id_v1926": "864691130000000002",
     "strategy_dendrite": "dendrite_clean", "strategy_axon": "none"},
    # No skeleton file for its v117 root: failed.
    {"nucleus_id": 900002, "root_id_v117": "864691130000000003", "root_id_v1926": "864691130000000002",
     "strategy_dendrite": "dendrite_clean", "strategy_axon": "axon_partially_extended"},
    # An unbranched dendrite at v1926 that had a piece glued on at v117: its bifurcation difference is undefined.
    {"nucleus_id": 900003, "root_id_v117": "864691130000000004", "root_id_v1926": "864691130000000002",
     "strategy_dendrite": "dendrite_clean", "strategy_axon": "none"},
]  # fmt: skip
EXTRA_SKELETONS = {
    "864691130000000001": {
        "vertices": np.array([[1000.0, 2000.0, 3000.0]]), "edges": np.zeros((0, 2), dtype=int),
        "radius": np.array([np.nan]), "compartment": np.array([D]), "root": np.int64(0),
    },
    "864691130000000002": skeleton_of([(0, 0, S, -1), (10, 0, D, 0), (20, 0, D, 1)]),
    "864691130000000004": skeleton_of([(0, 0, S, -1), (10, 0, D, 0), (20, 0, D, 1), (10, 10, D, 1)]),
}  # fmt: skip


@pytest.fixture(scope="module")
def results_dir(tmp_path_factory) -> Path:
    """results/ as both commands leave it: the v1 files, and microns/ for a cache of nine cells."""
    cache = tmp_path_factory.mktemp("cache")
    shutil.copytree(REPO / "data" / "fixtures" / "microns" / "skeletons", cache / "skeletons")
    for root_id, sk in EXTRA_SKELETONS.items():
        np.savez_compressed(cache / "skeletons" / f"{root_id}.npz", **sk)
    with (REPO / "data" / "microns" / "cohort.csv").open(newline="") as f:
        rows = [row for row in csv.DictReader(f) if int(row["nucleus_id"]) in FIXTURE_NUCLEI]
    with (cache / "cohort.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COHORT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows + EXTRA_CELLS)

    results = tmp_path_factory.mktemp("results")
    cli.write_results(V1_RESULTS, results)
    assert cli.main(["microns", "--cache", str(cache), "--out", str(results / "microns")]) == 1  # one cell failed
    return results


@pytest.fixture(scope="module")
def client(results_dir) -> TestClient:
    return TestClient(create_app(results_dir, results_dir / "no-swc-files"))


@pytest.fixture(scope="module")
def written(results_dir) -> dict:
    """The three files as the command wrote them, to compare the API's answers with."""
    return {name: json.loads((results_dir / "microns" / f"{name}.json").read_text()) for name in ("cells", "summary", "tiers")}


# --- GET /microns/cells ---


def test_cells_come_back_one_page_at_a_time_in_cohort_order(client, written):
    body = client.get("/microns/cells").json()
    assert (body["total"], body["limit"], body["offset"]) == (9, 50, 0)
    assert [cell["nucleus_id"] for cell in body["cells"]] == [cell["nucleus_id"] for cell in written["cells"]]

    body = client.get("/microns/cells", params={"limit": 4, "offset": 6}).json()
    assert (body["total"], body["limit"], body["offset"]) == (9, 4, 6)
    assert [cell["nucleus_id"] for cell in body["cells"]] == [900001, 900002, 900003]
    assert client.get("/microns/cells", params={"offset": 50}).json()["cells"] == []


def test_a_listed_cell_has_both_releases_metrics_and_the_differences(client, written):
    cell = next(cell for cell in client.get("/microns/cells").json()["cells"] if cell["nucleus_id"] == 588839)
    assert list(cell) == [
        "nucleus_id", "status", "root_id_v117", "root_id_v1926", "same_id",
        "strategy_dendrite", "strategy_axon", "has_morphology", "points", "metrics", "differences",
    ]  # fmt: skip
    in_file = next(cell for cell in written["cells"] if cell["nucleus_id"] == 588839)
    assert cell == {key: in_file[key] for key in cell if key != "has_morphology"} | {"has_morphology": True}  # nothing changed on the way out
    assert cell["metrics"]["v1926"]["dendrite"]["n_tips"] == 39
    assert cell["metrics"]["v117"]["dendrite"]["total_length"] == pytest.approx(5588.845, abs=0.001)
    assert cell["differences"]["dendrite"]["total_length"] == pytest.approx(-2.908, abs=0.001)


def test_root_ids_are_strings_with_every_digit(client):
    cell = next(cell for cell in client.get("/microns/cells").json()["cells"] if cell["nucleus_id"] == 588983)
    assert (cell["root_id_v117"], cell["root_id_v1926"]) == ("864691135337845734", "864691135572530981")
    assert isinstance(cell["nucleus_id"], int)


def test_cells_that_were_not_measured_or_failed_are_listed_without_metrics(client):
    by_nucleus = {cell["nucleus_id"]: cell for cell in client.get("/microns/cells").json()["cells"]}
    assert by_nucleus[900001]["status"] == "not_measured"
    assert by_nucleus[900002]["status"] == "failed"
    for nucleus_id in (900001, 900002):
        cell = by_nucleus[nucleus_id]
        assert (cell["points"], cell["metrics"], cell["differences"]) == (None, None, None)


@pytest.mark.parametrize("params, expected", [
    ({"strategy_dendrite": "dendrite_extended"}, FIXTURE_NUCLEI),
    ({"strategy_dendrite": "dendrite_clean"}, {900001, 900002, 900003}),
    ({"strategy_axon": "axon_interareal"}, {269247, 588839, 588983}),
    ({"strategy_axon": "none"}, {900001, 900003}),
    ({"strategy_dendrite": "dendrite_clean", "strategy_axon": "axon_partially_extended"}, {900002}),
    ({"strategy_dendrite": "dendrite_extended", "strategy_axon": "none"}, set()),
], ids=["dendrite extended", "dendrite clean", "axon interareal", "axon none", "both", "both, no match"])  # fmt: skip
def test_cells_filter_by_strategy(client, params, expected):
    body = client.get("/microns/cells", params=params).json()
    assert {cell["nucleus_id"] for cell in body["cells"]} == expected
    assert body["total"] == len(expected)


@pytest.mark.parametrize("params", [
    {"strategy_dendrite": "dendrite_perfect"}, {"strategy_axon": "axon_extended"},
    {"limit": 0}, {"limit": 501}, {"offset": -1}, {"limit": "many"},
])  # fmt: skip
def test_bad_query_values_are_rejected(client, params):
    assert client.get("/microns/cells", params=params).status_code == 422


# --- GET /microns/cells/{nucleus_id} ---


def test_one_cell_has_everything_its_result_file_has(client, written):
    body = client.get("/microns/cells/324332").json()
    in_file = next(cell for cell in written["cells"] if cell["nucleus_id"] == 324332)
    assert {key: body[key] for key in in_file} == in_file
    assert body["added_um"]["axon"] == pytest.approx(24227.656, abs=0.001)
    assert body["removed_um"]["total"] == pytest.approx(8980.784, abs=0.001)
    assert body["length_change_um"]["gap"] == pytest.approx(5.436, abs=0.001)
    assert set(body["issues"]) == {"v117", "v1926"}
    assert (body["reason"], body["error"]) == (None, None)


def test_the_cell_with_the_same_points_under_two_root_ids_has_no_difference(client):
    body = client.get("/microns/cells/269247").json()
    assert body["same_id"] is False
    assert all(value == 0 for part in body["differences"].values() for value in part.values())
    assert body["added_um"] == {"total": 0, "dendrite": 0, "axon": 0}
    assert body["removed_um"] == {"total": 0, "dendrite": 0, "axon": 0}


def test_an_undefined_difference_is_null(client):
    differences = client.get("/microns/cells/900003").json()["differences"]["dendrite"]
    assert differences["n_bifurcations"] is None  # one bifurcation at v117 against none at v1926
    assert differences["max_branch_order"] is None
    assert differences["total_length"] == pytest.approx(50)
    assert "n_bifurcations" in differences  # null, not left out


def test_a_cell_that_was_not_measured_says_why(client):
    body = client.get("/microns/cells/900001").json()
    assert (body["status"], body["reason"]) == ("not_measured", "the v117 skeleton has no soma point")
    assert (body["metrics"], body["added_um"], body["issues"], body["error"]) == (None, None, None, None)


def test_a_failed_cell_has_its_error(client):
    body = client.get("/microns/cells/900002").json()
    assert body["status"] == "failed"
    assert body["error"].startswith("FileNotFoundError")
    assert body["metrics"] is None


def test_an_unknown_cell_is_404(client):
    response = client.get("/microns/cells/12345")
    assert response.status_code == 404
    assert response.json()["detail"] == "no cell with nucleus id 12345"
    assert client.get("/microns/cells/not-a-number").status_code == 422


# --- GET /microns/cells/{nucleus_id}/morphology ---


def morphology(client, nucleus_id: int, version: int) -> dict:
    response = client.get(f"/microns/cells/{nucleus_id}/morphology", params={"version": version})
    assert response.status_code == 200, response.text
    return response.json()


def unmatched_length(m: dict) -> float:
    """The summed length of the segments whose child point has no match, worked out from the answer alone."""
    xyz = np.column_stack([m["x"], m["y"], m["z"]])
    parent = np.array(m["parent"])
    lone = ~np.array(m["matched"])
    lone[0] = False  # the soma has no segment
    return float(np.linalg.norm(xyz[lone] - xyz[parent[lone]], axis=1).sum())


def test_morphology_serves_one_release_of_a_cell(client):
    m = morphology(client, 588983, 1926)
    assert list(m) == ["nucleus_id", "version", "root_id", "x", "y", "z", "type", "parent", "matched"]
    assert (m["nucleus_id"], m["version"], m["root_id"]) == (588983, 1926, "864691135572530981")
    assert {len(m[key]) for key in ("x", "y", "z", "type", "parent", "matched")} == {7445}
    assert (m["type"].count(1), m["type"].count(2), m["type"].count(3)) == (1, 3962, 3482)  # the reference cell of SPEC_V2 §7
    assert (m["type"][0], m["parent"][0]) == (1, -1)  # the soma comes first
    assert all(0 <= parent < row for row, parent in enumerate(m["parent"][1:], start=1))  # parents before children

    older = morphology(client, 588983, 117)
    assert (older["version"], older["root_id"], len(older["x"])) == (117, "864691135337845734", 7389)


def test_the_two_releases_are_in_the_same_frame(client):
    old, new = morphology(client, 588983, 117), morphology(client, 588983, 1926)
    # Both are rooted at the same nucleus, and coordinates are not re-centred, so the somas coincide.
    assert (old["x"][0], old["y"][0], old["z"][0]) == (new["x"][0], new["y"][0], new["z"][0])
    assert abs(new["x"][0]) > 100  # µm in the dataset's frame, not around zero
    sk = np.load(REPO / "data" / "fixtures" / "microns" / "skeletons" / "864691135572530981.npz")
    assert (new["x"][0], new["y"][0], new["z"][0]) == tuple((sk["vertices"][int(sk["root"])] / 1000).tolist())


def test_v117_is_served_with_carried_codes(client):
    # The service gives nucleus 517898 no axon codes at v117. Carried over from v1926, part of it is axon.
    sk = np.load(REPO / "data" / "fixtures" / "microns" / "skeletons" / "864691135341159877.npz")
    assert 2 not in sk["compartment"]
    assert morphology(client, 517898, 117)["type"].count(2) > 0


@pytest.mark.parametrize("nucleus_id", sorted(FIXTURE_NUCLEI))
def test_unmatched_points_are_the_added_and_removed_length(client, nucleus_id):
    detail = client.get(f"/microns/cells/{nucleus_id}").json()
    assert unmatched_length(morphology(client, nucleus_id, 1926)) == pytest.approx(detail["added_um"]["total"], abs=0.001)
    assert unmatched_length(morphology(client, nucleus_id, 117)) == pytest.approx(detail["removed_um"]["total"], abs=0.001)


def test_a_cell_that_did_not_change_is_matched_everywhere(client):
    for version in (117, 1926):
        assert all(morphology(client, 269247, version)["matched"])
    partly = morphology(client, 324332, 1926)["matched"]
    assert 0 < sum(partly) < len(partly)  # and one that changed is not


def test_morphology_needs_a_known_release(client):
    assert client.get("/microns/cells/588983/morphology").status_code == 422  # the release is always named
    assert client.get("/microns/cells/588983/morphology", params={"version": 943}).status_code == 422
    assert client.get("/microns/cells/588983/morphology", params={"version": "newest"}).status_code == 422


def test_morphology_is_404_for_cells_it_cannot_draw(client):
    response = client.get("/microns/cells/12345/morphology", params={"version": 117})
    assert (response.status_code, response.json()["detail"]) == (404, "no cell with nucleus id 12345")
    for nucleus_id in (900001, 900002):  # not measured, and failed: neither is in the sample
        response = client.get(f"/microns/cells/{nucleus_id}/morphology", params={"version": 117})
        assert (response.status_code, response.json()["detail"]) == (404, f"the skeletons of nucleus {nucleus_id} are not in this image")


def test_cells_say_whether_they_can_be_drawn(client):
    by_nucleus = {cell["nucleus_id"]: cell["has_morphology"] for cell in client.get("/microns/cells").json()["cells"]}
    # Every measured cell of this small cohort is in the sample. The other two have no skeletons to show.
    assert by_nucleus == dict.fromkeys(FIXTURE_NUCLEI | {900003}, True) | {900001: False, 900002: False}
    assert client.get("/microns/cells/900003").json()["has_morphology"] is True

    drawable = client.get("/microns/cells", params={"has_morphology": True}).json()
    assert (drawable["total"], {cell["nucleus_id"] for cell in drawable["cells"]}) == (7, FIXTURE_NUCLEI | {900003})
    assert client.get("/microns/cells", params={"has_morphology": False}).json()["total"] == 2
    both = client.get("/microns/cells", params={"has_morphology": True, "strategy_axon": "axon_interareal"}).json()
    assert both["total"] == 3


def test_a_cell_with_one_skeleton_missing_cannot_be_drawn(results_dir, tmp_path):
    copy = tmp_path / "results"
    shutil.copytree(results_dir, copy)
    (copy / "microns" / "skeletons" / "864691135337845734.npz").unlink()  # 588983 at v117
    client = TestClient(create_app(copy, copy / "no-swc-files"))
    assert client.get("/microns/cells/588983").json()["has_morphology"] is False
    assert client.get("/microns/cells/588983/morphology", params={"version": 1926}).status_code == 404
    assert client.get("/microns/cells", params={"has_morphology": True}).json()["total"] == 6


def test_without_a_skeletons_folder_no_cell_can_be_drawn(results_dir, tmp_path):
    copy = tmp_path / "results"
    shutil.copytree(results_dir, copy)
    shutil.rmtree(copy / "microns" / "skeletons")
    client = TestClient(create_app(copy, copy / "no-swc-files"))  # the app still starts
    assert client.get("/microns/cells", params={"has_morphology": True}).json()["total"] == 0
    assert client.get("/microns/cells/588983/morphology", params={"version": 117}).status_code == 404
    assert client.get("/microns/cells/588983").status_code == 200


# --- GET /microns/summary ---


def test_summary_is_the_file_the_command_wrote(client, written):
    body = client.get("/microns/summary").json()
    assert body == written["summary"]
    assert body["cells"] == {"cohort": 9, "measured": 7, "not_measured": 1, "failed": 1}
    assert body["axon_left_out"] == {"strategy_none": 1, "no_axon_at_v1926": 0}
    # Four groups have a measured cell: two dendrite strategies and two axon strategies. Eight metrics each.
    assert {(g["compartment"], g["strategy"]) for g in body["groups"]} == {
        ("dendrite", "dendrite_clean"), ("dendrite", "dendrite_extended"),
        ("axon", "axon_fully_extended"), ("axon", "axon_interareal"),
    }  # fmt: skip
    assert len(body["groups"]) == 4 * 8


def test_the_summary_keeps_an_undefined_count(client):
    groups = client.get("/microns/summary").json()["groups"]
    [row] = [g for g in groups if (g["strategy"], g["metric"]) == ("dendrite_clean", "n_bifurcations")]
    assert (row["n_cells"], row["n_undefined"]) == (0, 1)  # its one cell has no difference on this metric
    assert (row["median"], row["share_zero"]) == (None, None)


# --- GET /validation ---


def test_validation_gains_tiers_5_to_7(client, written):
    body = client.get("/validation").json()
    assert list(body) == ["passed", "tier2", "tier4a", "tier4b", "tier5", "tier6", "tier7"]
    assert body["passed"] is True
    for tier in ("tier5", "tier6", "tier7"):
        assert body[tier] == written["tiers"][tier]
    assert body["tier6"]["checks"][0] == {"name": "reference table", "status": "passed", "detail": "12 of 12 rows match"}


@pytest.mark.parametrize("failing", ["tier5", "tier6", "tier7"])
def test_validation_fails_overall_when_a_microns_tier_fails(results_dir, tmp_path, failing):
    copy = tmp_path / "results"
    shutil.copytree(results_dir, copy)
    tiers = json.loads((copy / "microns" / "tiers.json").read_text())
    tiers[failing]["passed"] = False
    (copy / "microns" / "tiers.json").write_text(json.dumps(tiers))
    body = TestClient(create_app(copy, copy / "no-swc-files")).get("/validation").json()
    assert body["passed"] is False
    assert [name for name in ("tier2", "tier4a", "tier4b", "tier5", "tier6", "tier7") if not body[name]["passed"]] == [failing]


# --- Without MICrONS results ---


@pytest.fixture(scope="module")
def v1_only(tmp_path_factory) -> TestClient:
    """A clone that has run `dendrometer run` and not `dendrometer microns`."""
    results = tmp_path_factory.mktemp("v1-results")
    cli.write_results(V1_RESULTS, results)
    return TestClient(create_app(results, results / "no-swc-files"))


@pytest.mark.parametrize("path", [
    "/microns/cells", "/microns/cells/588983", "/microns/cells/588983/morphology?version=117", "/microns/summary",
])  # fmt: skip
def test_microns_endpoints_are_404_without_microns_results(v1_only, path):
    response = v1_only.get(path)
    assert response.status_code == 404
    assert response.json()["detail"] == NO_MICRONS


def test_v1_is_served_as_before_without_microns_results(v1_only):
    assert v1_only.get("/health").status_code == 200
    assert list(v1_only.get("/validation").json()) == ["passed", "tier2", "tier4a", "tier4b"]


def test_the_app_names_the_microns_files_it_is_missing(results_dir, tmp_path):
    copy = tmp_path / "results"
    shutil.copytree(results_dir, copy)
    (copy / "microns" / "summary.json").unlink()
    (copy / "microns" / "tiers.json").unlink()
    with pytest.raises(RuntimeError, match="summary.json, tiers.json; run `uv run dendrometer microns` again"):
        create_app(copy, copy / "no-swc-files")
