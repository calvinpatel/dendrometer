"""The fetch script's own logic, run against a stand-in for caveclient.

The script is loaded from its path with a fake `caveclient` module in place,
so these tests need neither the real package nor the network.
"""

import ast
import importlib.util
import sys
import types
from pathlib import Path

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