"""The Tier 5 to 7 report (SPEC_V2 §7), which `dendrometer microns` writes as tiers.json.

Runs on the six fixture cells, which are the reference cells, and on hand-built results.
The cohort-wide checks need the full cohort of 2,167 cells, so here the numbers they expect
are swapped for the fixture cohort's. On Cal's machine the command runs them on the real one.
"""

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import breadth_first_order

from dendrometer import microns
from dendrometer.microns import cache_fetch, label_agreement, read_cohort, run_cell, tier5_cells, tier_report
from dendrometer.schema import AXON, DENDRITE, SOMA, CohortCell

S, A, D = SOMA, AXON, DENDRITE
REPO = Path(__file__).parent.parent
COHORT = REPO / "data" / "microns" / "cohort.csv"
FIXTURE_NUCLEI = {269247, 269485, 324332, 517898, 588839, 588983}

FETCH = cache_fetch(REPO / "data" / "fixtures" / "microns" / "skeletons")
NO_SWC = Path("no-such-folder")


@pytest.fixture(scope="module")
def cells() -> list[CohortCell]:
    """The six fixture cells, as the committed cohort table has them."""
    return [cell for cell in read_cohort(COHORT) if cell.nucleus_id in FIXTURE_NUCLEI]


@pytest.fixture(scope="module")
def results(cells) -> list[dict]:
    return [run_cell(cell, FETCH) for cell in cells]


@pytest.fixture
def six_is_the_full_cohort(monkeypatch):
    """Make the cohort-wide checks expect the fixture cohort: six cells, all measured, none with the same id."""
    monkeypatch.setattr(microns, "COHORT_CELLS", 6)
    monkeypatch.setattr(microns, "MEASURED_CELLS", 6)
    monkeypatch.setattr(microns, "NOT_MEASURED_CELLS", 0)
    monkeypatch.setattr(microns, "SAME_ID_CELLS", 0)
    monkeypatch.setattr(microns, "CODED_AT_BOTH", 5)  # all but 517898, which has no axon codes at v117
    monkeypatch.setattr(microns, "AGREEMENT_PERCENT", 100.0)


def check(report: dict, tier: str, name: str) -> dict:
    [found] = [c for c in report[tier]["checks"] if c["name"] == name]
    return found


def statuses(report: dict) -> dict[str, list[str]]:
    return {tier: [c["status"] for c in report[tier]["checks"]] for tier in report}


# --- On the six fixture cells, as they are ---


def test_the_report_has_three_tiers_of_named_checks(cells, results):
    report = tier_report(results, cells, FETCH, NO_SWC)
    assert list(report) == ["tier5", "tier6", "tier7"]
    assert [c["name"] for c in report["tier5"]["checks"]] == [
        "reference cell 588983 at v1926", "converter against the service's own SWC",
    ]  # fmt: skip
    assert [c["name"] for c in report["tier6"]["checks"]] == [
        "reference table", "carried codes against the service's v117 codes",
    ]  # fmt: skip
    assert [c["name"] for c in report["tier7"]["checks"]] == [
        "same-id cells have no difference", "nucleus 269247 has no difference and no change", "cohort counts",
    ]  # fmt: skip
    for tier in report.values():
        assert all(list(c) == ["name", "status", "detail"] for c in tier["checks"])
    json.dumps(report, allow_nan=False)


def test_the_reference_checks_pass_on_the_fixture_cells(cells, results):
    report = tier_report(results, cells, FETCH, NO_SWC)
    assert check(report, "tier5", "reference cell 588983 at v1926") == {
        "name": "reference cell 588983 at v1926",
        "status": "passed",
        "detail": "7,445 points, soma at row 7444, 1 / 3,962 / 3,482 soma / axon / dendrite, 14,846.251 µm",
    }
    assert check(report, "tier6", "reference table")["status"] == "passed"
    assert check(report, "tier6", "reference table")["detail"] == "12 of 12 rows match"
    assert check(report, "tier7", "nucleus 269247 has no difference and no change")["status"] == "passed"


def test_the_cohort_wide_checks_are_skipped_on_a_partial_cohort(cells, results):
    report = tier_report(results, cells, FETCH, NO_SWC)
    assert statuses(report) == {
        "tier5": ["passed", "skipped"],
        "tier6": ["passed", "skipped"],
        "tier7": ["skipped", "passed", "skipped"],
    }
    assert check(report, "tier7", "cohort counts")["detail"] == "needs the full cohort of 2,167 cells; this one has 6"
    assert all(tier["passed"] for tier in report.values())  # skipped is not failed


def test_a_cohort_without_the_reference_cells_skips_every_check():
    cell = CohortCell(1, "old", "new", "dendrite_clean", "none")
    whole = {
        "vertices": np.array([[10_000.0, 0, 0], [0, 0, 0]]), "edges": np.array([[0, 1]]),
        "radius": np.ones(2), "compartment": np.array([D, S]), "root": np.int64(1),
    }  # fmt: skip
    fetch = {"old": whole, "new": whole}.__getitem__
    report = tier_report([run_cell(cell, fetch)], [cell], fetch, NO_SWC)
    assert {status for found in statuses(report).values() for status in found} == {"skipped"}
    assert check(report, "tier5", "reference cell 588983 at v1926")["detail"] == "nucleus 588983 is not in this cohort"
    assert check(report, "tier6", "reference table")["detail"] == "none of the reference cells are in this cohort"


def test_the_reference_table_checks_the_rows_a_cohort_has(cells, results):
    three = [cell for cell in cells if cell.nucleus_id in {269247, 269485, 324332}]
    found = check(tier_report(results, three, FETCH, NO_SWC), "tier6", "reference table")
    assert (found["status"], found["detail"]) == ("passed", "6 of 6 rows match; 6 rows are not in this cohort")


# --- When something is wrong ---


def test_a_reference_cell_that_measures_differently_fails_its_tier(cells, results, monkeypatch):
    monkeypatch.setattr(microns, "REFERENCE_CELL", microns.REFERENCE_CELL | {"total_um": 14846.3})
    report = tier_report(results, cells, FETCH, NO_SWC)
    assert check(report, "tier5", "reference cell 588983 at v1926")["status"] == "failed"
    assert report["tier5"]["passed"] is False
    assert report["tier6"]["passed"] is True  # the other tiers are judged on their own


@pytest.mark.parametrize("column, change", [(3, 1), (4, 0.2), (5, 1), (6, -0.2), (7, -1), (2, "8")],
                         ids=["points", "dendrite µm", "dendrite tips", "axon µm", "axon tips", "root id"])  # fmt: skip
def test_a_reference_row_that_differs_is_named(cells, results, monkeypatch, column, change):
    row = list(microns.REFERENCE_TABLE[3])  # 517898 at v1926
    row[column] = row[column] + change
    monkeypatch.setattr(microns, "REFERENCE_TABLE", [*microns.REFERENCE_TABLE[:3], tuple(row), *microns.REFERENCE_TABLE[4:]])
    found = check(tier_report(results, cells, FETCH, NO_SWC), "tier6", "reference table")
    assert (found["status"], found["detail"]) == ("failed", "11 of 12 rows match; differs: 517898 at v1926")


def test_reference_lengths_may_be_off_by_a_tenth_of_a_micrometre(cells, results, monkeypatch):
    row = list(microns.REFERENCE_TABLE[3])
    row[4] += 0.04  # 4,350.44: the cell measures 4,350.4 to one decimal
    monkeypatch.setattr(microns, "REFERENCE_TABLE", [*microns.REFERENCE_TABLE[:3], tuple(row), *microns.REFERENCE_TABLE[4:]])
    assert check(tier_report(results, cells, FETCH, NO_SWC), "tier6", "reference table")["status"] == "passed"


def test_a_check_that_raises_has_failed_and_says_why(cells, results):
    def fetch(root_id: str):
        raise OSError("disk on fire")

    report = tier_report(results, cells, fetch, NO_SWC)
    found = check(report, "tier5", "reference cell 588983 at v1926")
    assert (found["status"], found["detail"]) == ("failed", "OSError: disk on fire")
    assert check(report, "tier6", "reference table")["status"] == "failed"
    assert check(report, "tier7", "nucleus 269247 has no difference and no change")["status"] == "passed"  # reads results only


def test_the_identical_cell_fails_if_anything_changed(cells, results):
    changed = [r | {"added_um": {"total": 1.0, "dendrite": 1.0, "axon": 0.0}} if r["nucleus_id"] == 269247 else r for r in results]
    found = check(tier_report(changed, cells, FETCH, NO_SWC), "tier7", "nucleus 269247 has no difference and no change")
    assert (found["status"], found["detail"]) == ("failed", "it differs")


# --- The cohort-wide checks, with the fixture cohort standing in for the full one ---


def test_cohort_counts_pass_when_they_are_the_expected_ones(cells, results, six_is_the_full_cohort):
    found = check(tier_report(results, cells, FETCH, NO_SWC), "tier7", "cohort counts")
    assert found["status"] == "passed"
    assert found["detail"] == "6 cells (6 with a changed root id, 0 with the same): 6 measured, 0 not measured, 0 failed"


def test_cohort_counts_fail_when_a_cell_was_not_measured(cells, results, six_is_the_full_cohort):
    one_lost = [results[0] | {"status": "failed"}, *results[1:]]
    found = check(tier_report(one_lost, cells, FETCH, NO_SWC), "tier7", "cohort counts")
    assert found["status"] == "failed"
    assert "5 measured, 0 not measured, 1 failed" in found["detail"]


def test_same_id_cells_must_all_be_unchanged(cells, results, six_is_the_full_cohort, monkeypatch):
    # Pretend two of the six have the same root id at both releases: 269247, which did not change, and 588983, which did.
    monkeypatch.setattr(microns, "SAME_ID_CELLS", 1)
    name = "same-id cells have no difference"
    one = [r | {"same_id": r["nucleus_id"] == 269247} for r in results]
    found = check(tier_report(one, cells, FETCH, NO_SWC), "tier7", name)
    assert (found["status"], found["detail"]) == ("passed", "1 of 1 same-id cells have every difference exactly zero")

    monkeypatch.setattr(microns, "SAME_ID_CELLS", 2)
    two = [r | {"same_id": r["nucleus_id"] in {269247, 588983}} for r in results]
    found = check(tier_report(two, cells, FETCH, NO_SWC), "tier7", name)
    assert (found["status"], found["detail"]) == ("failed", "1 of 2 same-id cells have every difference exactly zero")


def test_the_number_of_same_id_cells_is_checked_too(cells, results, six_is_the_full_cohort, monkeypatch):
    monkeypatch.setattr(microns, "SAME_ID_CELLS", 68)
    found = check(tier_report(results, cells, FETCH, NO_SWC), "tier7", "same-id cells have no difference")
    assert found["status"] == "failed"  # none of the six has the same id, and 68 were expected


def test_carried_codes_agree_with_the_services_on_the_fixture_cells(cells, results, six_is_the_full_cohort):
    assert label_agreement(cells, FETCH) == (5, 36313, 36313)
    found = check(tier_report(results, cells, FETCH, NO_SWC), "tier6", "carried codes against the service's v117 codes")
    assert found["status"] == "passed"
    assert found["detail"] == "5 cells coded at both releases, 100.00% of 36,313 kept points agree"


def test_agreement_must_be_within_a_tenth_of_a_point(cells, results, six_is_the_full_cohort, monkeypatch):
    name = "carried codes against the service's v117 codes"
    monkeypatch.setattr(microns, "AGREEMENT_PERCENT", 99.5)  # the fixture cells agree at 100%
    assert check(tier_report(results, cells, FETCH, NO_SWC), "tier6", name)["status"] == "failed"
    monkeypatch.setattr(microns, "AGREEMENT_PERCENT", 99.95)
    assert check(tier_report(results, cells, FETCH, NO_SWC), "tier6", name)["status"] == "passed"
    monkeypatch.setattr(microns, "CODED_AT_BOTH", 6)  # the right share over the wrong number of cells
    assert check(tier_report(results, cells, FETCH, NO_SWC), "tier6", name)["status"] == "failed"


def skeleton_of(rows: list[tuple[float, float, int, int]]) -> dict:
    """A skeleton as the cache holds it, from (x µm, y µm, code, parent row) rows with the soma in row 0."""
    table = np.array(rows, dtype=float).reshape(-1, 4)
    n = len(table)
    parent = table[:, 3].astype(int)
    return {
        "vertices": np.column_stack([table[:, 0], table[:, 1], np.zeros(n)]) * 1000,
        "edges": np.array([(i, parent[i]) for i in range(1, n)], dtype=int).reshape(-1, 2),
        "radius": np.full(n, 100.0),
        "compartment": table[:, 2].astype(int),
        "root": np.int64(0),
    }


def test_label_agreement_counts_kept_points_and_matching_codes():
    new = skeleton_of([(0, 0, S, -1), (10, 0, D, 0), (0, -10, A, 0)])
    # The service coded (10, 0) as axon at v117. It also had a 5 µm piece that v1926 does not.
    old = skeleton_of([(0, 0, S, -1), (10, 0, A, 0), (0, -10, A, 0), (0, -15, A, 2)])
    no_axon_at_v117 = skeleton_of([(0, 0, S, -1), (10, 0, D, 0), (0, -10, D, 0)])
    skeletons = {"old": old, "new": new, "bare": no_axon_at_v117}
    cells = [
        CohortCell(1, "old", "new", "dendrite_clean", "axon_fully_extended"),
        CohortCell(2, "bare", "new", "dendrite_clean", "axon_fully_extended"),  # left out: no axon codes at v117
    ]
    # Three kept points (the soma and two more). Two have the same code under both labellings.
    assert label_agreement(cells, skeletons.__getitem__) == (1, 3, 2)


# --- Tier 5 against the service's own SWC ---


def write_service_swc(folder: Path, root_id: str, scale: float = 1.0) -> None:
    """A file like the ones in data/microns/service_swc: id, type, x, y, z, radius, parent, in µm.

    Parents come from SciPy's walk of the raw edges, so nothing here uses Dendrometer's converter.
    """
    sk = FETCH(root_id)
    n, root, edges = len(sk["vertices"]), int(sk["root"]), sk["edges"]
    graph = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n))
    _, parent = breadth_first_order(graph, root, directed=False)
    xyz = sk["vertices"] / 1000 * scale
    folder.mkdir(exist_ok=True)
    with (folder / f"{root_id}.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "type", "x", "y", "z", "radius", "parent"])
        for row in range(n):
            writer.writerow([row, sk["compartment"][row], *xyz[row].tolist(), 1.0, -1 if row == root else parent[row]])


def test_the_converter_matches_service_swcs(cells, results, six_is_the_full_cohort, tmp_path):
    for cell in cells:
        write_service_swc(tmp_path, cell.root_id_v1926)
    found = check(tier_report(results, cells, FETCH, tmp_path), "tier5", "converter against the service's own SWC")
    assert found["status"] == "passed"
    assert found["detail"].startswith("20 of 20 cells within 1e-9 of the service's total length; largest relative difference ")


def test_a_service_swc_that_differs_is_named(cells, results, six_is_the_full_cohort, tmp_path):
    for cell in cells:
        write_service_swc(tmp_path, cell.root_id_v1926)
    longest = max(cells, key=lambda cell: cell.nucleus_id)  # the last of the twenty picks
    write_service_swc(tmp_path, longest.root_id_v1926, scale=1.000001)  # one part in a million longer
    found = check(tier_report(results, cells, FETCH, tmp_path), "tier5", "converter against the service's own SWC")
    assert found["status"] == "failed"
    assert found["detail"].endswith(f"differs: {longest.root_id_v1926}")
    assert "largest relative difference 1.0e-06" in found["detail"]


def test_without_service_swcs_the_check_is_skipped_or_fails_by_what_is_missing(cells, results, six_is_the_full_cohort, tmp_path):
    name = "converter against the service's own SWC"
    found = check(tier_report(results, cells, FETCH, tmp_path / "nowhere"), "tier5", name)
    assert (found["status"], found["detail"]) == ("skipped", f"no service SWC files in {tmp_path / 'nowhere'}")
    (tmp_path / "empty").mkdir()  # the folder is there and a file is not: that is a failure, not a skip
    found = check(tier_report(results, cells, FETCH, tmp_path / "empty"), "tier5", name)
    assert found["status"] == "failed"
    assert found["detail"].startswith("FileNotFoundError")


def test_tier5_cells_are_twenty_evenly_spaced_by_nucleus_id():
    cells = [CohortCell(n, f"old{n}", f"new{n}", "dendrite_clean", "none") for n in (50, 10, 40, 20, 30, *range(100, 195))]
    picked = tier5_cells(cells)  # 100 cells: every 99/19th
    assert len(picked) == 20
    assert (picked[0].nucleus_id, picked[-1].nucleus_id) == (10, 194)
    assert [cell.nucleus_id for cell in picked] == sorted(cell.nucleus_id for cell in picked)


def test_tier5_cells_are_the_ones_the_fetch_script_fetched(fetch_microns):
    # The fetch script picks the cells whose service SWC it downloads. It shares no code with the report.
    cohort = pd.read_csv(COHORT, dtype={"root_id_v117": str, "root_id_v1926": str})
    assert [cell.root_id_v1926 for cell in tier5_cells(read_cohort(COHORT))] == fetch_microns.tier5_roots(cohort)
