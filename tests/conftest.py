from pathlib import Path

import pytest
import pandas as pd

import numpy as np

import importlib.util
import sys
import types

REFERENCE_DIR = Path(__file__).parent.parent / "data" / "reference"
SNAPSHOT_DIR = Path(__file__).parent.parent / "data" / "snapshot"
MICRONS_DIR = Path(__file__).parent.parent / "data" / "microns"

MICRONS_FIXTURES = Path(__file__).parent.parent / "data" / "fixtures" / "microns"

FETCH_MICRONS = Path(__file__).parent.parent / "scripts" / "fetch_microns.py"


@pytest.fixture(scope="session")
def reference_dir() -> Path:
    if not (REFERENCE_DIR / "morpho_2466CPneurons_with_community.csv").exists():
        pytest.skip("reference tables not present (expected in CI)")
    return REFERENCE_DIR


@pytest.fixture(scope="session")
def fetch_list(reference_dir: Path) -> pd.DataFrame:
    path = reference_dir / "fetch_list.csv"
    if not path.exists():
        pytest.skip("fetch_list.csv is a hand-built cross-check and is not fetched")
    return pd.read_csv(path)


@pytest.fixture(scope="session")
def snapshot_dir() -> Path:
    if not (SNAPSHOT_DIR / "swc").is_dir():
        pytest.skip("snapshot not present (expected in CI)")
    return SNAPSHOT_DIR


@pytest.fixture(scope="session")
def microns_cache() -> Path:
    """data/microns, for the tests that open cached skeletons. They skip where the cache is absent."""
    if not (MICRONS_DIR / "skeletons").is_dir():
        pytest.skip("MICrONS skeletons not present (expected in CI)")
    return MICRONS_DIR


@pytest.fixture(scope="session")
def fixture_skeleton():
    """A reader for the committed MICrONS skeletons (data/fixtures/microns), by root id.

    They are the twelve skeletons of SPEC_V2 §7's reference table, so these tests run everywhere.
    """
    def read(root_id: str) -> dict[str, np.ndarray]:
        with np.load(MICRONS_FIXTURES / "skeletons" / f"{root_id}.npz") as saved:
            return {name: saved[name] for name in saved.files}

    return read


@pytest.fixture
def fetch_microns(monkeypatch):
    """scripts/fetch_microns.py as a module, importable without the real caveclient."""
    fake = types.ModuleType("caveclient")
    fake.CAVEclient = object
    monkeypatch.setitem(sys.modules, "caveclient", fake)
    spec = importlib.util.spec_from_file_location("fetch_microns", FETCH_MICRONS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module