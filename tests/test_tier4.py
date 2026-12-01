"""Tier 4: the D1 vs. D2 analysis on real data (SPEC §5). Skipped when the reference tables are absent."""

import pytest

from dendrometer.analysis import compare_groups
from dendrometer.reference import CP_SUBREGIONS, LAB_COLUMNS, LAB_FEATURES, cohort, load_lab_table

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