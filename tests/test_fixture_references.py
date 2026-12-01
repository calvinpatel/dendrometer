import json
from pathlib import Path

import pandas as pd
import pytest

from dendrometer.metrics import compute_metrics
from dendrometer.reference import LAB_COLUMNS, NEUROMORPHO_FIELDS, mismatches, parse_neuron_id
from dendrometer.schema import Metrics
from dendrometer.swc import load_swc

FIXTURES = Path(__file__).parents[1] / "data" / "fixtures"
STANDARDIZED = sorted((FIXTURES / "standardized").glob("*.swc"))
ORIGINAL = sorted((FIXTURES / "original").glob("*.swc"))


def test_mismatches_applies_the_tolerance():
    ours = Metrics(
        total_length=1000.0, n_stems=5, n_bifurcations=7, n_tips=12, n_branches=19,
        max_branch_order=3, max_path_distance=200.0, max_euclidean_distance=150.0,
    )
    theirs = {
        "Length": 1000.05,          # 0.005% off: inside tolerance
        "N_stems": 5, "N_bifs": 8,  # one count off by one
        "N_tips": 12, "N_branch": 19, "Branch_Order": 3,
        "Max_PathDistance": 200.04,  # 0.02% off: outside tolerance
        "Max_EucDistance": 150.0,
    }
    assert mismatches(ours, theirs, LAB_COLUMNS) == {
        "n_bifurcations": (7, 8.0),
        "max_path_distance": (200.0, 200.04),
    }


@pytest.mark.parametrize("path", STANDARDIZED, ids=lambda p: p.name)
def test_standardized_fixture_matches_neuromorpho(path):
    morphology = load_swc(path).morphology
    measured = json.loads((FIXTURES / "measurements" / f"{morphology.neuron_id}.json").read_text())
    assert mismatches(compute_metrics(morphology), measured, NEUROMORPHO_FIELDS) == {}


@pytest.mark.parametrize("path", ORIGINAL, ids=lambda p: p.name)
def test_original_fixture_matches_lab_table(path):
    morphology = load_swc(path).morphology
    key = parse_neuron_id(morphology.neuron_id)
    rows = pd.read_csv(FIXTURES / "lab_values.csv").to_dict("records")
    row = next(r for r in rows if parse_neuron_id(r["file_path"]) == key)
    assert mismatches(compute_metrics(morphology), row, LAB_COLUMNS) == {}