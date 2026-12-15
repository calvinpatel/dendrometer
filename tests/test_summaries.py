"""Group summaries of the differences (SPEC_V2 §6).

Hand-built lists and results with known answers, property tests, and the six fixture
cells run end to end. All of it runs everywhere.
"""

import json
import statistics
from dataclasses import asdict
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from dendrometer.compare import group_summaries, summarize, summary_cells
from dendrometer.microns import cache_fetch, read_cohort, run_cell
from dendrometer.schema import GroupSummary

REPO = Path(__file__).parent.parent
METRIC_NAMES = [
    "total_length", "n_stems", "n_bifurcations", "n_tips", "n_branches",
    "max_branch_order", "max_path_distance", "max_euclidean_distance",
]  # fmt: skip


def summary_of(differences: list[float | None]) -> GroupSummary:
    return summarize("dendrite", "dendrite_clean", "total_length", differences)


# --- One group, one metric ---


def test_a_summary_holds_the_count_the_median_and_the_quartiles():
    #                     sorted: -10, 0, 0, 10, 20
    summary = summary_of([10, 0, -10, 20, 0])
    assert (summary.compartment, summary.strategy, summary.metric) == ("dendrite", "dendrite_clean", "total_length")
    assert (summary.n_cells, summary.n_undefined) == (5, 0)
    assert (summary.q1, summary.median, summary.q3) == (0, 0, 10)
    assert summary.share_zero == pytest.approx(2 / 5)
    assert summary.share_beyond_5 == pytest.approx(3 / 5)  # -10, 10 and 20: size counts, not sign


def test_quartiles_fall_between_two_cells_when_they_must():
    summary = summary_of([0, 10, 20, 30])
    assert (summary.q1, summary.median, summary.q3) == pytest.approx((7.5, 15, 22.5))


def test_zero_means_smaller_than_a_millionth_of_a_percent():
    summary = summary_of([0.0, 1e-7, -1e-7, 1e-5])
    assert summary.share_zero == pytest.approx(3 / 4)


def test_far_means_more_than_5_percent_either_way():
    summary = summary_of([5.0, -5.0, 5.001, -5.001])  # exactly 5 is not beyond 5
    assert summary.share_beyond_5 == pytest.approx(2 / 4)


def test_undefined_differences_are_left_out_and_counted():
    summary = summary_of([None, 10, None, 30])
    assert (summary.n_cells, summary.n_undefined) == (2, 2)
    assert summary.median == pytest.approx(20)
    assert summary.share_beyond_5 == 1  # of the two cells that have a difference


def test_a_group_with_no_defined_difference_has_counts_and_nothing_else():
    assert summary_of([None, None]) == GroupSummary(
        "dendrite", "dendrite_clean", "total_length", n_cells=0, n_undefined=2,
        median=None, q1=None, q3=None, share_zero=None, share_beyond_5=None,
    )  # fmt: skip
    assert summary_of([]).n_cells == 0


def test_one_cell_is_its_own_median_and_quartiles():
    summary = summary_of([-12.5])
    assert (summary.q1, summary.median, summary.q3) == (-12.5, -12.5, -12.5)


# --- Grouping the per-cell results ---


def result(nucleus_id: int, dendrite: str, axon: str, dendrite_difference: float | None, axon_difference: float | None,
           axon_tips: int = 4, status: str = "ok") -> dict:  # fmt: skip
    """A per-cell result with only what the summaries read. Every metric of a compartment gets the same difference."""
    head = {"nucleus_id": nucleus_id, "status": status, "strategy_dendrite": dendrite, "strategy_axon": axon}
    if status != "ok":
        return head
    return head | {
        "metrics": {"v1926": {"axon": {"n_tips": axon_tips}}},
        "differences": {
            "dendrite": dict.fromkeys(METRIC_NAMES, dendrite_difference),
            "axon": dict.fromkeys(METRIC_NAMES, axon_difference),
        },
    }


RESULTS = [
    result(1, "dendrite_extended", "axon_fully_extended",     -10, -50),
    result(2, "dendrite_extended", "axon_fully_extended",     -20, -70),
    result(3, "dendrite_extended", "axon_partially_extended", -30, -90),
    result(4, "dendrite_clean",    "axon_partially_extended",   0, -10),
    result(5, "dendrite_clean",    "none",                      2,   0, axon_tips=0),  # no axon strategy
    result(6, "dendrite_clean",    "axon_partially_extended",   4,   0, axon_tips=0),  # a strategy, but no axon
    result(7, "dendrite_clean",    "none",                      6, -40),               # an axon, but no strategy
    result(8, "dendrite_clean",    "axon_fully_extended",    None, None, status="not_measured"),
    result(9, "dendrite_extended", "axon_interareal",        None, None, status="failed"),
]  # fmt: skip


def row(summaries: list[GroupSummary], compartment: str, strategy: str, metric: str = "total_length") -> GroupSummary:
    [found] = [s for s in summaries if (s.compartment, s.strategy, s.metric) == (compartment, strategy, metric)]
    return found


def test_dendrite_metrics_are_grouped_by_dendrite_strategy():
    summaries = group_summaries(RESULTS)
    extended, clean = row(summaries, "dendrite", "dendrite_extended"), row(summaries, "dendrite", "dendrite_clean")
    assert (extended.n_cells, extended.median) == (3, -20)
    assert (clean.n_cells, clean.median) == (4, 3)  # 0, 2, 4, 6: the cells without an axon still count here
    assert clean.share_zero == pytest.approx(1 / 4)


def test_axon_metrics_are_grouped_by_axon_strategy():
    summaries = group_summaries(RESULTS)
    fully, partially = row(summaries, "axon", "axon_fully_extended"), row(summaries, "axon", "axon_partially_extended")
    assert (fully.n_cells, fully.median) == (2, -60)
    assert (partially.n_cells, partially.median) == (2, -50)  # cells 3 and 4, not cell 6


def test_axon_summaries_leave_out_cells_with_no_strategy_or_no_axon():
    assert [r["nucleus_id"] for r in summary_cells(RESULTS, "axon")] == [1, 2, 3, 4]
    assert [r["nucleus_id"] for r in summary_cells(RESULTS, "dendrite")] == [1, 2, 3, 4, 5, 6, 7]
    assert not any(s.strategy == "none" for s in group_summaries(RESULTS))
    # Cell 6 would have pulled its group's share at zero up from 0 to a third.
    assert row(group_summaries(RESULTS), "axon", "axon_partially_extended").share_zero == 0


def test_cells_that_were_not_measured_or_failed_are_in_no_group():
    summaries = group_summaries(RESULTS)
    assert not any(s.strategy == "axon_interareal" for s in summaries)  # its only cell failed
    assert sum(s.n_cells for s in summaries if s.compartment == "dendrite" and s.metric == "n_tips") == 7


def test_there_is_one_row_per_compartment_strategy_and_metric_in_a_fixed_order():
    summaries = group_summaries(RESULTS)
    assert len(summaries) == 4 * 8
    assert [(s.compartment, s.strategy) for s in summaries[::8]] == [
        ("dendrite", "dendrite_clean"), ("dendrite", "dendrite_extended"),
        ("axon", "axon_fully_extended"), ("axon", "axon_partially_extended"),
    ]  # fmt: skip
    assert [s.metric for s in summaries[:8]] == METRIC_NAMES


def test_an_undefined_difference_is_counted_in_its_own_metric_only():
    results = [result(1, "dendrite_clean", "none", -10, 0), result(2, "dendrite_clean", "none", -30, 0)]
    results[0]["differences"]["dendrite"]["n_bifurcations"] = None
    summaries = group_summaries(results)
    bifurcations = row(summaries, "dendrite", "dendrite_clean", "n_bifurcations")
    assert (bifurcations.n_cells, bifurcations.n_undefined, bifurcations.median) == (1, 1, -30)
    assert row(summaries, "dendrite", "dendrite_clean", "n_tips").n_cells == 2


def test_no_results_give_no_summaries():
    assert group_summaries([]) == []


def test_group_summaries_reads_its_results_once():
    # A generator can be read only once, and the results are needed for both compartments.
    assert group_summaries(r for r in RESULTS) == group_summaries(RESULTS)


# --- Property tests ---

differences = st.lists(st.none() | st.floats(-1000, 1000), max_size=40)


@given(differences)
def test_any_summary_is_consistent_with_its_cells(found: list[float | None]):
    summary = summary_of(found)
    defined = [d for d in found if d is not None]
    assert summary.n_cells == len(defined)
    assert summary.n_cells + summary.n_undefined == len(found)
    if not defined:
        return
    assert summary.median == pytest.approx(statistics.median(defined))
    slack = 1e-9  # the quartiles are worked out between two cells, so allow for rounding
    assert min(defined) - slack <= summary.q1 <= summary.median + slack <= summary.q3 + 2 * slack <= max(defined) + 3 * slack
    assert summary.share_zero == pytest.approx(sum(abs(d) < 1e-6 for d in defined) / len(defined))
    assert summary.share_beyond_5 == pytest.approx(sum(abs(d) > 5 for d in defined) / len(defined))
    assert summary.share_zero + summary.share_beyond_5 <= 1 + 1e-12


# --- The six fixture cells, end to end ---


@pytest.fixture(scope="module")
def fixture_results() -> list[dict]:
    fixture_nuclei = {269247, 269485, 324332, 517898, 588839, 588983}
    cohort = [cell for cell in read_cohort(REPO / "data" / "microns" / "cohort.csv") if cell.nucleus_id in fixture_nuclei]
    fetch = cache_fetch(REPO / "data" / "fixtures" / "microns" / "skeletons")
    return [run_cell(cell, fetch) for cell in cohort]


def test_fixture_cells_summarize_from_real_results(fixture_results):
    summaries = group_summaries(fixture_results)
    for compartment in ("dendrite", "axon"):
        rows = [s for s in summaries if s.compartment == compartment and s.metric == "total_length"]
        assert sum(s.n_cells for s in rows) == len(summary_cells(fixture_results, compartment))
        assert {s.strategy for s in rows} == {r[f"strategy_{compartment}"] for r in summary_cells(fixture_results, compartment)}
    assert all(s.n_undefined == 0 for s in summaries)
    json.dumps([asdict(s) for s in summaries], allow_nan=False)  # what the command will write


def test_the_fixture_cells_dendrites_were_short_at_v117(fixture_results):
    # Five of the six had less dendrite at v117, and nucleus 269247 had the same: -25.8, -25.4, -5.3, -2.9, -1.6, 0.
    differences = sorted(r["differences"]["dendrite"]["total_length"] for r in fixture_results)
    assert differences == pytest.approx([-25.845, -25.416, -5.278, -2.908, -1.616, 0], abs=0.001)
    summary = summarize("dendrite", "all six", "total_length", differences)
    assert summary.median == pytest.approx((-5.278 - 2.908) / 2, abs=0.001)
    assert summary.share_zero == pytest.approx(1 / 6)
    assert summary.share_beyond_5 == pytest.approx(3 / 6)
