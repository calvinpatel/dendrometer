"""The fetch script's own logic, run against a stand-in for caveclient.

The script is loaded from its path with a fake `caveclient` module in place,
so these tests need neither the real package nor the network.
"""

import ast
import importlib.util
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fetch_microns.py"

SKELETON_CALLS = {
    "get_skeleton",
    "get_bulk_skeletons",
    "fetch_skeletons",
    "skeletons_exist",
    "generate_bulk_skeletons_async",
}


@pytest.fixture
def fetch_microns(monkeypatch):
    """The script as a module, importable without the real caveclient."""
    fake = types.ModuleType("caveclient")
    fake.CAVEclient = object
    monkeypatch.setitem(sys.modules, "caveclient", fake)
    spec = importlib.util.spec_from_file_location("fetch_microns", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeSkeletonService:
    """Answers get_skeleton with a one-point skeleton and records each call."""

    def __init__(self, served_version: int):
        self.served_version = served_version
        self.calls = []

    def get_skeleton(self, root_id, **kwargs):
        self.calls.append((root_id, kwargs))
        return {
            "vertices": [[0, 0, 0]],
            "meta": {"skeleton_version": self.served_version},
        }


def fake_client(served_version: int):
    return types.SimpleNamespace(skeleton=FakeSkeletonService(served_version))


def test_skeleton_version_is_the_one_in_the_spec(fetch_microns):
    assert fetch_microns.SKELETON_VERSION == 4


def test_fetch_skeleton_names_the_pinned_version(fetch_microns):
    client = fake_client(served_version=4)
    sk = fetch_microns.fetch_skeleton(client, 864691135572530981)
    assert sk["vertices"] == [[0, 0, 0]]
    assert client.skeleton.calls == [
        (864691135572530981, {"skeleton_version": 4, "output_format": "dict"})
    ]


def test_fetch_skeleton_refuses_another_version(fetch_microns):
    client = fake_client(served_version=3)
    with pytest.raises(ValueError, match="asked for skeleton version 4, got 3"):
        fetch_microns.fetch_skeleton(client, 864691135572530981)


def test_every_skeleton_call_names_the_pinned_version():
    unpinned = []
    for node in ast.walk(ast.parse(SCRIPT.read_text())):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr not in SKELETON_CALLS:
            continue
        given = {kw.arg: kw.value for kw in node.keywords}
        value = given.get("skeleton_version")
        if not (isinstance(value, ast.Name) and value.id == "SKELETON_VERSION"):
            unpinned.append(f"line {node.lineno}: {node.func.attr}")
    assert unpinned == []


# Six proofread cells, one for each way through the funnel of SPEC_V2 §3.2.
#   A  one nucleus (10); v117 root A_OLD, also one nucleus     -> cohort, changed id
#   B  one nucleus (20); v117 root is still B                  -> cohort, same id
#   C  one nucleus (30); v117 root M held three nuclei         -> dropped at step 4
#   D  two nuclei (40, 41)                                     -> dropped at step 2
#   E  no nucleus                                              -> dropped at step 2
#   F  one nucleus (60); no root under it at v117 (root id 0)  -> dropped at step 3
A, A_OLD, B, C = (
    864691135572530981,
    864691135337845734,
    864691135686494647,
    864691135939998724,
)
D, E, F, M = (
    864691136195284556,
    864691135479404742,
    864691136210344892,
    864691135358985048,
)


def hand_built_tables():
    proofreading = pd.DataFrame(
        {
            "id": [1, 2, 3, 4, 5, 6],
            "pt_root_id": [A, B, C, D, E, F],
            "strategy_dendrite": [
                "dendrite_extended",
                "dendrite_clean",
                "dendrite_extended",
                "none",
                "none",
                "dendrite_clean",
            ],
            "strategy_axon": [
                "axon_interareal",
                "none",
                "axon_fully_extended",
                "none",
                "none",
                "axon_partially_extended",
            ],
        }
    )
    nucleus_ids = [10, 20, 30, 40, 41, 60, 70, 71]
    nucleus_new = pd.DataFrame(
        {"id": nucleus_ids, "pt_root_id": [A, B, C, D, D, F, 0, 0]}
    )
    nucleus_old = pd.DataFrame(
        {"id": nucleus_ids, "pt_root_id": [A_OLD, B, M, 7, 8, 0, M, M]}
    )
    return proofreading, nucleus_new, nucleus_old


def test_nuclei_per_root_leaves_out_root_zero(fetch_microns):
    _, nucleus_new, nucleus_old = hand_built_tables()
    assert fetch_microns.nuclei_per_root(nucleus_new).to_dict() == {
        A: 1,
        B: 1,
        C: 1,
        D: 2,
        F: 1,
    }
    assert fetch_microns.nuclei_per_root(nucleus_old).to_dict() == {
        A_OLD: 1,
        B: 1,
        M: 3,
        7: 1,
        8: 1,
    }


def test_build_cohort_follows_the_four_steps(fetch_microns):
    cohort, counts = fetch_microns.build_cohort(*hand_built_tables())
    assert cohort.to_dict("records") == [
        {
            "nucleus_id": 10,
            "root_id_v117": A_OLD,
            "root_id_v1926": A,
            "strategy_dendrite": "dendrite_extended",
            "strategy_axon": "axon_interareal",
        },
        {
            "nucleus_id": 20,
            "root_id_v117": B,
            "root_id_v1926": B,
            "strategy_dendrite": "dendrite_clean",
            "strategy_axon": "none",
        },
    ]
    assert counts == {
        "proofread": 6,
        "one_nucleus_v1926": 4,
        "with_v117_root": 3,
        "changed_id": 2,
        "same_id": 1,
        "cohort": 2,
        "cohort_changed_id": 1,
        "cohort_same_id": 1,
    }
    for column in ("nucleus_id", "root_id_v117", "root_id_v1926"):
        assert cohort[column].dtype == "int64"


class FakeMaterialize:
    """Answers query_table with one table and says how many rows the server holds."""

    def __init__(self, table: pd.DataFrame, rows_on_server: int):
        self.table = table
        self.rows_on_server = rows_on_server
        self.queries = 0

    def query_table(self, name, split_positions=False):
        self.queries += 1
        return self.table.copy()

    def get_annotation_count(self, name):
        return self.rows_on_server


def test_fetch_table_saves_once_and_keeps_ids_exact(fetch_microns, tmp_path):
    # The service returns pandas' nullable types, with an all-empty column.
    served = pd.DataFrame(
        {
            "id": pd.array([10, 20], dtype="Int64"),
            "superceded_id": pd.array([None, None], dtype="Int64"),
            "strategy_axon": pd.array(["none", "axon_interareal"], dtype="string"),
            "pt_root_id": pd.array([A, 0], dtype="Int64"),
        }
    )
    client = types.SimpleNamespace(
        materialize=FakeMaterialize(served, rows_on_server=2)
    )
    path = tmp_path / "tables" / "some_table_v1926.csv"

    fetch_microns.fetch_table(client, "some_table", path)
    fetch_microns.fetch_table(
        client, "some_table", path
    )  # already saved: no second download

    assert client.materialize.queries == 1
    saved = fetch_microns.read_table(path)
    assert saved["pt_root_id"].tolist() == [A, 0]
    assert saved["pt_root_id"].dtype == "int64"
    assert saved["strategy_axon"].tolist() == ["none", "axon_interareal"]
    assert list(path.parent.iterdir()) == [path]  # no .part file left behind


def test_fetch_table_refuses_a_short_table(fetch_microns, tmp_path):
    served = pd.DataFrame({"id": [10, 20], "pt_root_id": [A, B]})
    client = types.SimpleNamespace(
        materialize=FakeMaterialize(served, rows_on_server=3)
    )
    path = tmp_path / "some_table_v1926.csv"
    with pytest.raises(ValueError, match="got 2 rows, the server holds 3"):
        fetch_microns.fetch_table(client, "some_table", path)
    assert not path.exists()
