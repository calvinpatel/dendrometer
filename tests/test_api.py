from dataclasses import asdict
from pathlib import Path

import pandas as pd

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from fastapi.testclient import TestClient

from api.main import MAX_UPLOAD_BYTES, create_app
from dendrometer.cli import write_results
from dendrometer.metrics import compute_all
from dendrometer.sholl import sholl_profile
from dendrometer.swc import load_swc
from dendrometer.reference import load_measurements, tier2_report

FIXTURES = Path(__file__).parents[1] / "data" / "fixtures"
SUBREGIONS = ("CPr", "CPi", "CPc")


@pytest.fixture(scope="module")
def records() -> list[dict]:
    """The 20 fixture neurons, measured for real and given made-up labels: types alternate, subregions cycle."""
    metrics, _ = compute_all(FIXTURES / "standardized")
    return [
        {
            "neuron_id": neuron_id, "type": ("D1", "D2")[i % 2], "subregion": SUBREGIONS[i % 3],
            "community": None, "in_cohort": i < 18,
        } | asdict(ours)
        for i, (neuron_id, ours) in enumerate(sorted(metrics.items()))
    ]


TIER4 = {
    "tier4a": {"values": 1395, "passed": True, "mismatches": []},
    "tier4b": {
        "neurons": 1870,
        "not_joined": ["1192_TME07-1_30x_Str_06B_xyz-5091-4511-103"],
        "passed": True,
        "overall": [{
            "metric": "n_stems",
            "lab": {"percent_change": -5.1, "p_adjusted": 0.0042, "significant": True},
            "ours": {"percent_change": -4.9, "p_adjusted": 0.0081, "significant": True},
            "same_direction": True,
            "same_significance": True,
        }],
        "significance_differs": {"CPr": []},
    },
    "comparisons": {"overall": []},
}


@pytest.fixture(scope="module")
def tier2() -> dict:
    """A real Tier 2 report, on the fixture files and their NeuroMorpho measurements."""
    metrics, _ = compute_all(FIXTURES / "standardized")
    return tier2_report(metrics, load_measurements(FIXTURES / "measurements"), pd.read_csv(FIXTURES / "lab_values.csv"))


def results(records, tier2, issues=None, tier4=TIER4) -> dict:
    """The four files `dendrometer run` writes."""
    return {"neurons.json": records, "issues.json": issues or {}, "tier2.json": tier2, "tier4.json": tier4}


@pytest.fixture(scope="module")
def client(records, tier2, tmp_path_factory) -> TestClient:
    results_dir = tmp_path_factory.mktemp("results")
    flagged = {records[0]["neuron_id"]: [{"code": "DUPLICATE_POINT", "detail": "points 4 and 5 share coordinates"}]}
    write_results(results(records, tier2, issues=flagged), results_dir)
    return TestClient(create_app(results_dir, FIXTURES / "standardized"))


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "neurons": 20}


def test_neurons_come_back_one_page_at_a_time(client, records):
    body = client.get("/neurons").json()
    assert (body["total"], body["limit"], body["offset"]) == (20, 50, 0)
    assert body["neurons"] == records

    page = client.get("/neurons", params={"limit": 5, "offset": 5}).json()
    assert (page["total"], page["limit"], page["offset"]) == (20, 5, 5)
    assert page["neurons"] == records[5:10]


def test_a_page_past_the_end_is_empty(client):
    body = client.get("/neurons", params={"offset": 100}).json()
    assert body["total"] == 20
    assert body["neurons"] == []


def test_neurons_filter_by_type(client, records):
    body = client.get("/neurons", params={"type": "D2"}).json()
    assert body["total"] == 10
    assert body["neurons"] == [record for record in records if record["type"] == "D2"]


def test_neurons_filter_by_type_and_subregion(client, records):
    body = client.get("/neurons", params={"type": "D1", "subregion": "CPr"}).json()
    expected = [record for record in records if record["type"] == "D1" and record["subregion"] == "CPr"]
    assert 0 < body["total"] == len(expected) < 20
    assert body["neurons"] == expected


def test_an_unknown_subregion_matches_nothing(client):
    assert client.get("/neurons", params={"subregion": "nowhere"}).json()["total"] == 0


@pytest.mark.parametrize("params", [{"type": "D3"}, {"limit": 0}, {"limit": 501}, {"offset": -1}, {"limit": "many"}])
def test_bad_query_values_are_rejected(client, params):
    assert client.get("/neurons", params=params).status_code == 422


def test_one_neuron_has_its_metrics_and_issues(client, records):
    clean = client.get(f"/neurons/{records[1]['neuron_id']}")
    assert clean.status_code == 200
    assert clean.json() == records[1] | {"issues": []}

    flagged = client.get(f"/neurons/{records[0]['neuron_id']}").json()
    assert flagged["issues"] == [{"code": "DUPLICATE_POINT", "detail": "points 4 and 5 share coordinates"}]


def test_an_unknown_neuron_is_404(client):
    response = client.get("/neurons/not-a-neuron")
    assert response.status_code == 404
    assert "not-a-neuron" in response.json()["detail"]


def test_the_app_will_not_start_without_results(tmp_path):
    with pytest.raises(RuntimeError, match="dendrometer run"):
        create_app(tmp_path, FIXTURES / "standardized")


def swc_path(neuron_id: str) -> Path:
    return FIXTURES / "standardized" / f"{neuron_id}.CNG.swc"


def test_morphology_is_the_swc_file_as_columns(client, records):
    neuron_id = records[1]["neuron_id"]
    response = client.get(f"/neurons/{neuron_id}/morphology")
    assert response.status_code == 200
    body = response.json()

    expected = load_swc(swc_path(neuron_id)).morphology
    assert body["neuron_id"] == neuron_id
    assert body["x"] == expected.xyz[:, 0].tolist()
    assert body["y"] == expected.xyz[:, 1].tolist()
    assert body["z"] == expected.xyz[:, 2].tolist()
    assert body["radius"] == expected.radius.tolist()
    assert body["type"] == expected.types.tolist()
    assert body["parent"] == expected.parent_index.tolist()


def test_morphology_is_enough_to_recount_the_stems(client, records):
    # The viewer gets no metrics from this endpoint, so the points alone must describe the tree.
    for record in records[:5]:
        body = client.get(f"/neurons/{record['neuron_id']}/morphology").json()
        kinds, parents = body["type"], body["parent"]
        assert parents[0] == -1 and kinds[0] == 1
        assert all(0 <= parent < i for i, parent in enumerate(parents) if i > 0)  # parents come first
        stems = sum(1 for kind, parent in zip(kinds, parents) if kind == 3 and kinds[parent] == 1)
        assert stems == record["n_stems"]


def test_morphology_has_a_branch_order_for_every_point(client, records):
    # The viewer colors by this. Its largest value must be the metric the same neuron reports.
    for record in records:
        body = client.get(f"/neurons/{record['neuron_id']}/morphology").json()
        orders = body["branch_order"]
        assert len(orders) == len(body["x"])
        assert max(orders) == record["max_branch_order"]
        assert all(order == 0 for order, kind in zip(orders, body["type"]) if kind == 1)  # soma points
        # Walking from parent to child, the order stays the same or goes up by one.
        assert all(orders[i] - orders[parent] in (0, 1) for i, parent in enumerate(body["parent"]) if parent >= 0)


def test_sholl_profile_uses_a_10_micrometer_step_by_default(client, records):
    neuron_id = records[1]["neuron_id"]
    body = client.get(f"/neurons/{neuron_id}/sholl").json()

    expected = sholl_profile(load_swc(swc_path(neuron_id)).morphology)
    assert body["neuron_id"] == neuron_id
    assert body["step_um"] == 10.0
    assert body["radii"] == expected.radii.tolist()
    assert body["crossings"] == expected.crossings.tolist()
    assert body["radii"][:3] == [10.0, 20.0, 30.0]
    # The last sphere is the largest one the dendrites reach.
    assert body["radii"][-1] <= records[1]["max_euclidean_distance"] < body["radii"][-1] + 10


def test_sholl_profile_takes_a_step(client, records):
    body = client.get(f"/neurons/{records[1]['neuron_id']}/sholl", params={"step": 25}).json()
    assert body["step_um"] == 25.0
    assert body["radii"][:2] == [25.0, 50.0]
    assert len(body["radii"]) == len(body["crossings"])


@pytest.mark.parametrize("step", [0, -5, 0.5, 5000, "wide"])
def test_sholl_steps_outside_1_to_1000_are_rejected(client, records, step):
    response = client.get(f"/neurons/{records[1]['neuron_id']}/sholl", params={"step": step})
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["morphology", "sholl"])
def test_an_unknown_neuron_has_no_morphology_or_sholl(client, path):
    assert client.get(f"/neurons/not-a-neuron/{path}").status_code == 404


def test_a_neuron_without_its_file_still_has_metrics(records, tier2, tmp_path):
    write_results(results(records, tier2), tmp_path / "results")
    (tmp_path / "swc").mkdir()
    client = TestClient(create_app(tmp_path / "results", tmp_path / "swc"))
    neuron_id = records[0]["neuron_id"]
    assert client.get(f"/neurons/{neuron_id}").status_code == 200
    response = client.get(f"/neurons/{neuron_id}/morphology")
    assert response.status_code == 404
    assert "no SWC file" in response.json()["detail"]


def test_validation_serves_the_three_reports(client, tier2):
    response = client.get("/validation")
    assert response.status_code == 200
    body = response.json()
    assert body["passed"] is True
    assert body["tier2"] == tier2
    assert body["tier2"]["neurons"] == 20 and body["tier2"]["neuromorpho"]["mismatches"] == []
    assert body["tier4a"] == TIER4["tier4a"]
    assert body["tier4b"] == TIER4["tier4b"]
    assert set(body) == {"passed", "tier2", "tier4a", "tier4b"}  # the per-group comparisons stay out of the summary


@pytest.mark.parametrize("failing", ["tier2", "tier4a", "tier4b"])
def test_validation_fails_overall_when_any_tier_fails(records, tier2, tmp_path, failing):
    tier4 = {name: dict(report) for name, report in TIER4.items()}
    if failing == "tier2":
        tier2 = tier2 | {"passed": False}
    else:
        tier4[failing]["passed"] = False
    write_results(results(records, tier2, tier4=tier4), tmp_path)
    body = TestClient(create_app(tmp_path, FIXTURES / "standardized")).get("/validation").json()
    assert body["passed"] is False
    assert [name for name in ("tier2", "tier4a", "tier4b") if not body[name]["passed"]] == [failing]


def test_the_app_names_the_results_files_it_is_missing(records, tmp_path):
    write_results({"neurons.json": records, "issues.json": {}}, tmp_path)
    with pytest.raises(RuntimeError, match="tier2.json, tier4.json"):
        create_app(tmp_path, FIXTURES / "standardized")


def upload(client, content: bytes | str, name: str = "mine.swc"):
    return client.post("/analyze", files={"file": (name, content)})


def test_an_uploaded_file_is_measured_like_a_snapshot_file(client, records):
    record = records[1]
    response = upload(client, swc_path(record["neuron_id"]).read_bytes(), name=f"{record['neuron_id']}.CNG.swc")
    assert response.status_code == 200
    # The same metrics the snapshot run gave this file, without the lab's labels.
    assert response.json() == record | {"type": None, "subregion": None, "in_cohort": False, "issues": []}


def test_an_upload_is_named_after_its_file(client):
    y_shaped = "1 1 0 0 0 1 -1\n2 3 10 0 0 1 1\n3 3 20 5 0 1 2\n4 3 20 -5 0 1 2\n"
    body = upload(client, y_shaped, name="my neuron.swc").json()
    assert body["neuron_id"] == "my neuron"
    assert (body["n_stems"], body["n_bifurcations"], body["n_tips"], body["n_branches"]) == (1, 1, 2, 3)
    assert body["total_length"] == pytest.approx(10 + 2 * 125 ** 0.5)


def test_warnings_come_back_with_the_metrics(client):
    zero_radius = "1 1 0 0 0 1 -1\n2 3 10 0 0 0 1\n"
    response = upload(client, zero_radius)
    assert response.status_code == 200
    assert [issue["code"] for issue in response.json()["issues"]] == ["NONPOSITIVE_RADIUS"]


@pytest.mark.parametrize("content, code", [
    ("", "NO_ROOT"),
    ("this is not an SWC file", "UNPARSEABLE_ROW"),
    ("1 1 0 0 0 1 -1\n", "NO_DENDRITE"),
    ("1 1 0 0 0 1 -1\n2 3 10 0 0 1 7\n", "MISSING_PARENT"),
])
def test_an_unusable_file_is_422_with_the_reasons(client, content, code):
    response = upload(client, content)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["message"] == "the file can't be measured"
    assert code in [issue["code"] for issue in detail["issues"]]


def test_a_file_that_is_not_text_is_422(client):
    response = upload(client, bytes([0xFF, 0xFE, 0x00, 0x80]))
    assert response.status_code == 422
    assert response.json()["detail"]["message"] == "the file is not text"


def test_a_file_over_the_size_limit_is_413(client):
    at_the_limit = "1 1 0 0 0 1 -1\n2 3 10 0 0 1 1\n".ljust(MAX_UPLOAD_BYTES, "\n")
    assert upload(client, at_the_limit).status_code == 200
    assert upload(client, at_the_limit + "\n").status_code == 413


def test_a_request_without_a_file_is_422(client):
    assert client.post("/analyze").status_code == 422


def test_uploads_are_not_added_to_the_neurons(client):
    upload(client, "1 1 0 0 0 1 -1\n2 3 10 0 0 1 1\n", name="extra.swc")
    assert client.get("/health").json()["neurons"] == 20
    assert client.get("/neurons/extra").status_code == 404


swc_rows = st.lists(
    st.tuples(
        st.integers(-2, 12), st.sampled_from([0, 1, 2, 3, 7]),
        st.integers(-50, 50), st.integers(-50, 50), st.integers(-50, 50),
        st.sampled_from([0, 1, 2]), st.integers(-2, 12),
    ),
    max_size=12,
)
swc_like_text = swc_rows.map(lambda rows: "\n".join(" ".join(map(str, row)) for row in rows))


@settings(deadline=None)
@given(st.one_of(st.text(max_size=200), swc_like_text))
def test_no_upload_can_crash_the_server(client, text):
    # Whatever arrives, the answer is metrics or a refusal with reasons. Never a 500.
    response = upload(client, text)
    assert response.status_code in (200, 422)
    if response.status_code == 422:
        assert response.json()["detail"]["issues"]


@pytest.fixture()
def built_viewer(tmp_path) -> Path:
    """A stand-in for viewer/dist: a page, and a script in assets/ the way Vite lays them out."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>Dendrometer</title><div id='root'></div>")
    (dist / "assets" / "index-abc123.js").write_text("console.log('viewer')")
    (tmp_path / "secret.txt").write_text("not part of the viewer")
    return dist


@pytest.fixture()
def viewer_client(records, tier2, tmp_path, built_viewer) -> TestClient:
    write_results(results(records, tier2), tmp_path / "results")
    return TestClient(create_app(tmp_path / "results", FIXTURES / "standardized", built_viewer))


def test_the_built_viewer_is_served_at_the_root(viewer_client):
    page = viewer_client.get("/")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "<title>Dendrometer</title>" in page.text

    script = viewer_client.get("/assets/index-abc123.js")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]


def test_api_routes_are_matched_before_the_viewer(viewer_client, records):
    assert viewer_client.get("/health").json() == {"status": "ok", "neurons": 20}
    assert viewer_client.get("/neurons", params={"limit": 1}).json()["neurons"] == records[:1]
    assert viewer_client.get(f"/neurons/{records[0]['neuron_id']}/morphology").status_code == 200
    assert viewer_client.get("/validation").json()["passed"] is True
    # An unknown neuron is still the API's own 404, with its message, not a missing file.
    assert "not-a-neuron" in viewer_client.get("/neurons/not-a-neuron").json()["detail"]


def test_a_file_the_viewer_does_not_have_is_404(viewer_client):
    assert viewer_client.get("/assets/missing.js").status_code == 404
    assert viewer_client.get("/no-such-page").status_code == 404


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"])
def test_files_outside_the_viewer_folder_are_not_served(viewer_client, path):
    response = viewer_client.get(path)
    assert response.status_code == 404
    assert "not part of the viewer" not in response.text


def test_without_a_viewer_the_api_runs_alone(records, tier2, tmp_path, monkeypatch):
    monkeypatch.delenv("DENDROMETER_VIEWER", raising=False)
    write_results(results(records, tier2), tmp_path)
    api_only = TestClient(create_app(tmp_path, FIXTURES / "standardized"))
    assert api_only.get("/health").status_code == 200
    assert api_only.get("/").status_code == 404


def test_the_viewer_folder_can_come_from_the_environment(records, tier2, tmp_path, built_viewer, monkeypatch):
    monkeypatch.setenv("DENDROMETER_VIEWER", str(built_viewer))
    write_results(results(records, tier2), tmp_path / "results")
    from_env = TestClient(create_app(tmp_path / "results", FIXTURES / "standardized"))
    assert "<title>Dendrometer</title>" in from_env.get("/").text


def test_the_app_will_not_start_with_an_unbuilt_viewer(records, tier2, tmp_path):
    write_results(results(records, tier2), tmp_path / "results")
    (tmp_path / "dist").mkdir()
    with pytest.raises(RuntimeError, match="npm run build"):
        create_app(tmp_path / "results", FIXTURES / "standardized", tmp_path / "dist")


def test_large_answers_are_compressed(client, viewer_client, built_viewer):
    # The test client asks for gzip, as browsers do, and unpacks the answer itself.
    neurons = client.get("/neurons")
    assert neurons.headers["content-encoding"] == "gzip"
    assert neurons.json()["total"] == 20  # and it still reads back correctly

    (built_viewer / "assets" / "big.js").write_text("console.log('viewer');\n" * 500)
    script = viewer_client.get("/assets/big.js")
    assert script.headers["content-encoding"] == "gzip"
    assert script.text.count("console.log") == 500


def test_small_answers_are_left_alone(client):
    assert "content-encoding" not in client.get("/health").headers


def test_a_client_that_does_not_accept_gzip_gets_plain_text(client):
    plain = client.get("/neurons", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers
    assert plain.json()["total"] == 20