import json

import pandas as pd
import pytest

from dendrometer import cli
from dendrometer.reference import LAB_COLUMNS, neuron_records
from dendrometer.schema import Metrics

METRICS = Metrics(
    total_length=2158.96, n_stems=9, n_bifurcations=9, n_tips=18, n_branches=27,
    max_branch_order=3, max_path_distance=295.065, max_euclidean_distance=218.294,
)


def fake_results(tier4b_passed: bool = True) -> dict:
    """The shape build_results returns, small enough to read."""
    return {
        "neurons.json": [{"neuron_id": "154_07-1_30x_01B_xyz-3898-10758-110", "n_stems": 9}],
        "issues.json": {},
        "tier2.json": {"passed": True},
        "tier4.json": {"tier4a": {"passed": True}, "tier4b": {"passed": tier4b_passed}, "comparisons": {}},
    }


def test_neuron_records_carry_labels_then_metrics():
    lab = pd.DataFrame({
        "file_path": ["154_TME07-1_30x_Str_01B_xyz-3898-10758-110", "318_TME07-1_30x_Str_02B_xyz-6466-12196-12"],
        "Type": ["D1", "D2"],
        "Striatal.Subregion": ["CPi", "CPi"],
        "Striatal.Community": ["CPi_dm", "CPi_dl"],
        "standardized_z": [0.5, 0.1],  # 318 is a surface neuron, so it is outside the cohort
    })
    metrics = {
        "154_07-1_30x_01B_xyz-3898-10758-110": METRICS,
        "318_07-1_30x_02B_xyz-6466-12196-12": METRICS,
        "999_07-1_30x_09Z_xyz-1-2-3": METRICS,  # no row in the lab's table
    }

    records = neuron_records(metrics, lab)

    assert [record["neuron_id"] for record in records] == list(metrics)
    assert list(records[0]) == ["neuron_id", "type", "subregion", "community", "in_cohort", *LAB_COLUMNS]
    assert records[0] == {
        "neuron_id": "154_07-1_30x_01B_xyz-3898-10758-110", "type": "D1", "subregion": "CPi",
        "community": "CPi_dm", "in_cohort": True, "total_length": 2158.96, "n_stems": 9, "n_bifurcations": 9,
        "n_tips": 18, "n_branches": 27, "max_branch_order": 3, "max_path_distance": 295.065,
        "max_euclidean_distance": 218.294,
    }
    assert (records[1]["type"], records[1]["in_cohort"]) == ("D2", False)
    assert (records[2]["type"], records[2]["subregion"], records[2]["in_cohort"]) == (None, None, False)
    json.dumps(records, allow_nan=False)


def test_write_results_makes_one_json_file_per_entry(tmp_path):
    out = tmp_path / "nested" / "results"
    written = cli.write_results(fake_results(), out)
    assert [path.name for path in written] == ["neurons.json", "issues.json", "tier2.json", "tier4.json"]
    assert json.loads((out / "neurons.json").read_text()) == fake_results()["neurons.json"]
    assert json.loads((out / "issues.json").read_text()) == {}


def test_write_results_refuses_values_json_cannot_hold(tmp_path):
    with pytest.raises(ValueError):
        cli.write_results({"bad.json": {"value": float("nan")}}, tmp_path)


def folders(tmp_path):
    """A snapshot folder and a reference folder that pass main's checks; nothing reads their contents."""
    (tmp_path / "snapshot" / "swc").mkdir(parents=True)
    (tmp_path / "reference").mkdir()
    (tmp_path / "reference" / "morpho_2466CPneurons_with_community.csv").touch()
    return ["--snapshot", str(tmp_path / "snapshot"), "--reference", str(tmp_path / "reference"), "--out", str(tmp_path / "out")]


def test_run_writes_the_results_and_reports_success(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_results", lambda snapshot_dir, reference_dir: fake_results())
    assert cli.main(["run", *folders(tmp_path)]) == 0
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["issues.json", "neurons.json", "tier2.json", "tier4.json"]
    printed = capsys.readouterr().out
    assert "1 measured, 0 with issues" in printed
    assert "Tier 4b   passed" in printed


def test_run_exits_with_1_when_a_tier_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_results", lambda snapshot_dir, reference_dir: fake_results(tier4b_passed=False))
    assert cli.main(["run", *folders(tmp_path)]) == 1
    assert "Tier 4b   FAILED" in capsys.readouterr().out
    assert (tmp_path / "out" / "tier4.json").exists()  # the results are still written, to show what failed


def test_run_stops_when_the_snapshot_is_missing(tmp_path, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["run", "--snapshot", str(tmp_path / "nowhere"), "--out", str(tmp_path / "out")])
    assert stopped.value.code == 2
    assert "fetch_snapshot.py" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_a_command_is_required(capsys):
    with pytest.raises(SystemExit):
        cli.main([])


def test_build_results_on_the_snapshot(snapshot_dir, reference_dir):
    results = cli.build_results(snapshot_dir, reference_dir)
    assert list(results) == ["neurons.json", "issues.json", "tier2.json", "tier4.json"]
    assert len(results["neurons.json"]) == 2465
    assert sum(record["in_cohort"] for record in results["neurons.json"]) == 1870
    assert results["issues.json"] == {}
    assert results["tier2.json"]["passed"] is True
    assert results["tier4.json"]["tier4a"]["passed"] is True
    assert results["tier4.json"]["tier4b"]["passed"] is True
    assert len(results["tier4.json"]["comparisons"]) == 15
    json.dumps(results, allow_nan=False)