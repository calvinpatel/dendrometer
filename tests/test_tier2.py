import json
from pathlib import Path

import pandas as pd

from dendrometer.metrics import compute_all
from dendrometer.reference import load_lab_table, load_measurements, tier2_report
from dendrometer.schema import Metrics

FIXTURES = Path(__file__).parents[1] / "data" / "fixtures"


def test_tier2_report_on_fixtures():
    metrics, issues = compute_all(FIXTURES / "standardized")
    report = tier2_report(
        metrics, load_measurements(FIXTURES / "measurements"), pd.read_csv(FIXTURES / "lab_values.csv")
    )
    assert issues == {}
    assert report["neurons"] == 20
    assert report["passed"]
    assert report["neuromorpho"]["mismatches"] == []
    assert report["lab"]["neurons"] == 2  # 154 and 318 are the only lab rows in the fixtures
    assert set(report["lab"]["count_match_rate"].values()) == {1.0}
    assert all(gap["largest"] < 0.01 for gap in report["lab"]["length_difference"].values())
    json.dumps(report)  # must be JSON-ready for results/ and the API


def test_tier2_report_fails_when_neuromorpho_disagrees():
    name = "1_07-1_30x_01A_xyz-1-2-3"
    ours = Metrics(
        total_length=30.0, n_stems=1, n_bifurcations=1, n_tips=2, n_branches=3,
        max_branch_order=1, max_path_distance=25.0, max_euclidean_distance=23.0,
    )
    theirs = {
        "length": 30.0, "n_stems": 2.0, "n_bifs": 1.0, "n_branch": 3.0,
        "branch_Order": 1.0, "pathDistance": 25.0, "eucDistance": 23.0,
    }
    report = tier2_report({name: ours}, {name: theirs}, pd.DataFrame({"file_path": []}))
    assert not report["passed"]
    assert report["neuromorpho"]["mismatches"] == [
        {"neuron_id": name, "metric": "n_stems", "ours": 1, "theirs": 2.0}
    ]
    assert report["lab"] == {"neurons": 0}


def test_tier2_passes_on_the_snapshot(snapshot_dir, reference_dir):
    metrics, issues = compute_all(snapshot_dir / "swc")
    report = tier2_report(
        metrics, load_measurements(snapshot_dir / "measurements"), load_lab_table(reference_dir)
    )
    assert issues == {}
    assert report["neurons"] == 2465
    assert report["lab"]["neurons"] == 2465
    assert report["passed"]
    assert report["neuromorpho"]["mismatches"] == []