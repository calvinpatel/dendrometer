from dataclasses import asdict
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from dendrometer.cli import write_results
from dendrometer.metrics import compute_all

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


@pytest.fixture(scope="module")
def client(records, tmp_path_factory) -> TestClient:
    results_dir = tmp_path_factory.mktemp("results")
    flagged = {records[0]["neuron_id"]: [{"code": "DUPLICATE_POINT", "detail": "points 4 and 5 share coordinates"}]}
    write_results({"neurons.json": records, "issues.json": flagged}, results_dir)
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