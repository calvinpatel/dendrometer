from pathlib import Path

import pytest
import pandas as pd

REFERENCE_DIR = Path(__file__).parent.parent / "data" / "reference"
SNAPSHOT_DIR = Path(__file__).parent.parent / "data" / "snapshot"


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