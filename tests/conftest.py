from pathlib import Path

import pytest

REFERENCE_DIR = Path(__file__).parent.parent / "data" / "reference"


@pytest.fixture(scope="session")
def reference_dir() -> Path:
    if not (REFERENCE_DIR / "morpho_2466CPneurons_with_community.csv").exists():
        pytest.skip("reference tables not present (expected in CI)")
    return REFERENCE_DIR