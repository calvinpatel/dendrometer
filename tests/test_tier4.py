"""Tier 4: the D1 vs. D2 analysis on real data (SPEC §5). Skipped when the reference tables are absent."""

import pytest

from dendrometer.analysis import compare_features, compare_groups
from dendrometer.metrics import compute_all
from dendrometer.reference import (
    CP_SUBREGIONS,
    FIG3_WORKBOOK,
    LAB_COLUMNS,
    LAB_FEATURES,
    cohort,
    load_lab_table,
    load_published_statistics,
    tier4a_report,
    SNAPSHOT_EXCLUDED,
    cohort_metrics_table,
    tier4b_report,
)

# SPEC §5: D2 vs. D1 on the lab's values, for the metrics Dendrometer computes.
SPEC_TABLE = {
    "max_euclidean_distance": (-8.4, True),
    "max_path_distance": (-6.7, True),
    "total_length": (-6.0, True),
    "n_stems": (-5.1, True),
    "max_branch_order": (3.5, False),
    "n_bifurcations": (1.0, False),
    "n_branches": (0.4, False),
    "n_tips": (-0.1, False),
}


@pytest.fixture(scope="module")
def lab_results(reference_dir):
    return compare_groups(cohort(load_lab_table(reference_dir)), LAB_FEATURES)


def test_the_lab_table_has_all_31_features(reference_dir):
    lab = load_lab_table(reference_dir)
    assert len(LAB_FEATURES) == len(set(LAB_FEATURES)) == 31
    assert set(LAB_FEATURES) <= set(lab.columns)
    assert set(LAB_COLUMNS.values()) <= set(LAB_FEATURES)


def test_fifteen_groups_of_31_comparisons(lab_results):
    assert len(lab_results) == 15  # overall + 3 subregions + 11 communities
    assert all(len(comparisons) == 31 for comparisons in lab_results.values())


def test_every_cohort_neuron_is_counted_once_at_each_level(lab_results):
    def size(group):
        return lab_results[group][0].n_d1 + lab_results[group][0].n_d2

    overall = lab_results["overall"][0]
    assert (overall.n_d1, overall.n_d2) == (1017, 854)
    assert sum(size(group) for group in CP_SUBREGIONS) == 1871
    communities = [group for group in lab_results if group != "overall" and group not in CP_SUBREGIONS]
    assert len(communities) == 11
    assert sum(size(group) for group in communities) == 1871


def test_twenty_features_differ_overall(lab_results):
    assert sum(c.significant for c in lab_results["overall"]) == 20


def test_dendrometer_metrics_match_the_spec_table(lab_results):
    overall = {c.feature: c for c in lab_results["overall"]}
    for metric, (percent, significant) in SPEC_TABLE.items():
        result = overall[LAB_COLUMNS[metric]]
        assert round(result.percent_change, 1) == percent, metric
        assert result.significant is significant, metric
    assert overall["Branch_Order"].p_adjusted == pytest.approx(0.052, abs=0.0005)


@pytest.fixture(scope="module")
def published(reference_dir):
    if not (reference_dir / FIG3_WORKBOOK).exists():
        pytest.skip("the paper's Fig. 3 source data is not present")
    return load_published_statistics(reference_dir)


def test_the_paper_publishes_the_same_groups_and_features(lab_results, published):
    assert set(published) == set(lab_results)
    for features in published.values():
        assert set(features) == set(LAB_FEATURES)


def test_tier4a_reproduces_every_published_value(lab_results, published):
    report = tier4a_report(lab_results, published)
    assert report["values"] == 1395  # 15 groups × 31 features × 3 numbers
    assert report["mismatches"] == []
    assert report["passed"] is True


def test_tier4a_fails_without_the_surface_filter(reference_dir, published):
    # The 2,248 CP neurons, before surface neurons are removed (SPEC §3.4, step 2).
    lab = load_lab_table(reference_dir)
    in_cp = lab[lab["Striatal.Subregion"].isin(CP_SUBREGIONS)]
    assert len(in_cp) == 2248
    report = tier4a_report({"overall": compare_features(in_cp, LAB_FEATURES)}, {"overall": published["overall"]})
    assert report["values"] == 93  # 31 features × 3 numbers
    assert report["passed"] is False


@pytest.fixture(scope="module")
def snapshot_table(snapshot_dir, reference_dir):
    metrics, _ = compute_all(snapshot_dir / "swc")
    return cohort_metrics_table(metrics, cohort(load_lab_table(reference_dir)))


def test_every_cohort_neuron_but_one_joins_its_metrics(snapshot_table):
    table, not_joined = snapshot_table
    assert not_joined == list(SNAPSHOT_EXCLUDED)
    assert len(table) == 1870
    assert table["Type"].value_counts().to_dict() == {"D1": 1017, "D2": 853}
    assert table["Striatal.Subregion"].value_counts().to_dict() == {"CPi": 951, "CPc": 640, "CPr": 279}


def test_tier4b_agrees_with_tier4a(snapshot_table, lab_results):
    table, not_joined = snapshot_table
    report = tier4b_report(lab_results, compare_groups(table, list(LAB_COLUMNS)), not_joined)
    assert report["neurons"] == 1870
    assert report["passed"] is True