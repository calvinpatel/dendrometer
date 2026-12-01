"""The Tier 4b join and comparison, on small made-up inputs. Runs in CI."""

import json

import pandas as pd

from dendrometer.reference import LAB_COLUMNS, cohort_metrics_table, tier4b_report
from dendrometer.schema import Comparison, Metrics

METRICS = Metrics(
    total_length=2158.96, n_stems=9, n_bifurcations=9, n_tips=18, n_branches=27,
    max_branch_order=3, max_path_distance=295.065, max_euclidean_distance=218.294,
)


def test_metrics_join_the_cohort_through_the_neuron_key():
    lab_cohort = pd.DataFrame({
        "file_path": ["154_TME07-1_30x_Str_01B_xyz-3898-10758-110", "1192_TME07-1_30x_Str_06B_xyz-5091-4511-103"],
        "Type": ["D1", "D2"],
        "Striatal.Subregion": ["CPi", "CPc"],
        "Striatal.Community": ["CPi_dm", "CPc_d"],
        "Length": [2158.96, 3000.0],  # a lab column that must not be carried over
    })
    # NeuroMorpho's form of the first name, plus a neuron outside the cohort.
    metrics = {"154_07-1_30x_01B_xyz-3898-10758-110": METRICS, "0039_10-3_30x_02A_xyz-9316-12055-188": METRICS}

    table, not_joined = cohort_metrics_table(metrics, lab_cohort)

    assert not_joined == ["1192_TME07-1_30x_Str_06B_xyz-5091-4511-103"]
    assert list(table.columns) == ["file_path", "Type", "Striatal.Subregion", "Striatal.Community", *LAB_COLUMNS]
    assert table.to_dict("records") == [{
        "file_path": "154_TME07-1_30x_Str_01B_xyz-3898-10758-110", "Type": "D1",
        "Striatal.Subregion": "CPi", "Striatal.Community": "CPi_dm",
        "total_length": 2158.96, "n_stems": 9, "n_bifurcations": 9, "n_tips": 18, "n_branches": 27,
        "max_branch_order": 3, "max_path_distance": 295.065, "max_euclidean_distance": 218.294,
    }]


def test_an_empty_join_still_has_every_column():
    lab_cohort = pd.DataFrame({"file_path": [], "Type": [], "Striatal.Subregion": [], "Striatal.Community": []})
    table, not_joined = cohort_metrics_table({}, lab_cohort)
    assert len(table) == 0 and not_joined == []
    assert "n_stems" in table.columns


def result(feature: str, percent_change: float, significant: bool) -> Comparison:
    return Comparison(
        feature=feature, n_d1=10, n_d2=9, percent_change=percent_change,
        f_statistic=1.0, p_value=0.01, p_adjusted=0.01 if significant else 1.0, significant=significant,
    )


def runs(**changes: tuple[float, bool]):
    """The same analysis twice: on the lab's columns, and on our metrics with `changes` applied."""
    base = {metric: (-5.0, True) for metric in LAB_COLUMNS} | {"max_branch_order": (3.5, False)}
    on_lab = {"overall": [result(LAB_COLUMNS[metric], *values) for metric, values in base.items()]}
    on_ours = {"overall": [result(metric, *values) for metric, values in (base | changes).items()]}
    return on_lab, on_ours


def test_report_passes_when_direction_and_significance_agree():
    report = tier4b_report(*runs(total_length=(-4.8, True)))
    assert report["passed"] is True
    assert report["neurons"] == 19
    assert [row["metric"] for row in report["overall"]] == list(LAB_COLUMNS)
    assert report["overall"][0]["lab"] == {"percent_change": -5.0, "p_adjusted": 0.01, "significant": True}
    assert report["overall"][0]["ours"] == {"percent_change": -4.8, "p_adjusted": 0.01, "significant": True}
    json.dumps(report)  # must be JSON-ready for results/ and the API


def test_report_fails_when_a_direction_flips():
    report = tier4b_report(*runs(n_stems=(2.0, True)))
    assert report["passed"] is False
    assert [row["metric"] for row in report["overall"] if not row["same_direction"]] == ["n_stems"]


def test_report_fails_when_a_significance_flips():
    report = tier4b_report(*runs(n_stems=(-5.0, False)))
    assert report["passed"] is False
    assert [row["metric"] for row in report["overall"] if not row["same_significance"]] == ["n_stems"]


def test_branch_order_may_change_significance_but_not_direction():
    flipped_significance = tier4b_report(*runs(max_branch_order=(3.5, True)))
    assert flipped_significance["passed"] is True
    assert flipped_significance["overall"][5]["same_significance"] is False
    assert tier4b_report(*runs(max_branch_order=(-3.5, False)))["passed"] is False


def test_subregions_and_communities_are_reported_not_judged():
    on_lab, on_ours = runs()
    on_lab["CPr"] = on_lab["overall"]
    on_ours["CPr"] = runs(n_stems=(-5.0, False), n_tips=(4.0, True))[1]["overall"]
    on_lab["CPr_m"], on_ours["CPr_m"] = on_lab["overall"], on_ours["overall"]
    report = tier4b_report(on_lab, on_ours, not_joined=["1192_TME07-1_30x_Str_06B_xyz-5091-4511-103"])
    assert report["passed"] is True
    assert report["significance_differs"] == {"CPr": ["n_stems"], "CPr_m": []}
    assert report["not_joined"] == ["1192_TME07-1_30x_Str_06B_xyz-5091-4511-103"]