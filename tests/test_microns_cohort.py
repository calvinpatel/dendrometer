"""The cohort counts of SPEC_V2 §3.2, worked out a second time.

The fetch script builds data/microns/cohort.csv with pandas merges. These
tests rebuild the cohort from the saved tables with plain dicts and counters,
then check every count in the spec and compare the two results.

cohort.csv is committed, so its own tests run in CI. The saved tables are not,
so the tests that read them run on Cal's machine and skip elsewhere.
"""

import csv
from collections import Counter
from pathlib import Path

import pytest

MICRONS_DIR = Path(__file__).parent.parent / "data" / "microns"
TABLES_DIR = MICRONS_DIR / "tables"
COHORT_PATH = MICRONS_DIR / "cohort.csv"

# SPEC_V2 §7: nucleus id -> (root id at v117, root id at v1926).
REFERENCE_CELLS = {
    "588983": ("864691135337845734", "864691135572530981"),
    "517898": ("864691135341159877", "864691135686494647"),
    "324332": ("864691135431750898", "864691135939998724"),
    "269485": ("864691135730415801", "864691136195284556"),
    "269247": ("864691135584074360", "864691135479404742"),
    "588839": ("864691135358985048", "864691136210344892"),
}
SAME_ID_CELLS = ("581967", "582056", "559081")

COHORT_DENDRITE = {"dendrite_extended": 1932, "dendrite_clean": 235}
COHORT_AXON = {
    "axon_partially_extended": 1266,
    "axon_fully_extended": 740,
    "axon_interareal": 120,
    "none": 41,
}


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def cohort_rows() -> list[dict[str, str]]:
    if not COHORT_PATH.exists():
        pytest.skip("data/microns/cohort.csv not built yet")
    return read_rows(COHORT_PATH)


@pytest.fixture(scope="module")
def funnel() -> dict:
    """Each step of §3.2, rebuilt from the saved tables without pandas."""
    if not TABLES_DIR.is_dir():
        pytest.skip("MICrONS tables not present (expected in CI)")
    proofreading = read_rows(TABLES_DIR / "proofreading_status_and_strategy_v1926.csv")
    root_new = {
        r["id"]: r["pt_root_id"]
        for r in read_rows(TABLES_DIR / "nucleus_detection_v0_v1926.csv")
    }
    root_old = {
        r["id"]: r["pt_root_id"]
        for r in read_rows(TABLES_DIR / "nucleus_detection_v0_v117.csv")
    }
    per_new = Counter(root for root in root_new.values() if root != "0")
    per_old = Counter(root for root in root_old.values() if root != "0")
    nucleus_under = {
        root: nucleus for nucleus, root in root_new.items() if per_new[root] == 1
    }

    step2 = [row for row in proofreading if row["pt_root_id"] in nucleus_under]
    cells = []
    for row in step2:
        nucleus = nucleus_under[row["pt_root_id"]]
        cells.append(
            {
                "nucleus_id": nucleus,
                "root_id_v117": root_old.get(nucleus, "0"),
                "root_id_v1926": row["pt_root_id"],
                "strategy_dendrite": row["strategy_dendrite"],
                "strategy_axon": row["strategy_axon"],
            }
        )
    step3 = [cell for cell in cells if cell["root_id_v117"] != "0"]
    step4 = [cell for cell in step3 if per_old[cell["root_id_v117"]] == 1]
    return {
        "proofreading": proofreading,
        "dropped2": [
            row for row in proofreading if row["pt_root_id"] not in nucleus_under
        ],
        "step2": cells,
        "step3": step3,
        "step4": step4,
        "dropped4": [cell for cell in step3 if per_old[cell["root_id_v117"]] != 1],
        "per_new": per_new,
        "per_old": per_old,
    }


def same_id(cell: dict[str, str]) -> bool:
    return cell["root_id_v117"] == cell["root_id_v1926"]


def test_step_1_proofreading_table(funnel):
    roots = [row["pt_root_id"] for row in funnel["proofreading"]]
    assert len(roots) == 2345
    assert len(set(roots)) == 2345


def test_step_2_one_nucleus_at_v1926(funnel):
    assert len(funnel["step2"]) == 2261
    assert len(funnel["dropped2"]) == 84
    assert {funnel["per_new"][row["pt_root_id"]] for row in funnel["dropped2"]} == {0}
    assert {row["strategy_dendrite"] for row in funnel["dropped2"]} == {"none"}
    assert Counter(cell["strategy_dendrite"] for cell in funnel["step2"]) == {
        "dendrite_extended": 2022,
        "dendrite_clean": 239,
    }
    assert Counter(cell["strategy_axon"] for cell in funnel["step2"]) == {
        "axon_partially_extended": 1343,
        "axon_fully_extended": 757,
        "axon_interareal": 120,
        "none": 41,
    }


def test_step_3_every_cell_has_a_v117_root(funnel):
    assert len(funnel["step3"]) == 2261
    assert sum(same_id(cell) for cell in funnel["step3"]) == 68
    assert sum(not same_id(cell) for cell in funnel["step3"]) == 2193


def test_step_4_one_nucleus_at_v117_too(funnel):
    assert len(funnel["step4"]) == 2167
    assert sum(same_id(cell) for cell in funnel["step4"]) == 68
    assert sum(not same_id(cell) for cell in funnel["step4"]) == 2099
    crowd = [funnel["per_old"][cell["root_id_v117"]] for cell in funnel["dropped4"]]
    assert len(crowd) == 94
    assert min(crowd) == 2
    assert max(crowd) == 1740


def test_cohort_csv_is_the_rebuilt_cohort(funnel, cohort_rows):
    rebuilt = sorted(funnel["step4"], key=lambda cell: int(cell["nucleus_id"]))
    assert cohort_rows == rebuilt


def test_cohort_csv_shape(cohort_rows):
    assert len(cohort_rows) == 2167
    assert list(cohort_rows[0]) == [
        "nucleus_id",
        "root_id_v117",
        "root_id_v1926",
        "strategy_dendrite",
        "strategy_axon",
    ]
    nuclei = [int(cell["nucleus_id"]) for cell in cohort_rows]
    assert nuclei == sorted(set(nuclei))
    assert sum(same_id(cell) for cell in cohort_rows) == 68
    assert (
        len(
            {cell["root_id_v117"] for cell in cohort_rows}
            | {cell["root_id_v1926"] for cell in cohort_rows}
        )
        == 4266
    )


def test_cohort_csv_strategy_split(cohort_rows):
    assert Counter(cell["strategy_dendrite"] for cell in cohort_rows) == COHORT_DENDRITE
    assert Counter(cell["strategy_axon"] for cell in cohort_rows) == COHORT_AXON


def test_cohort_csv_keeps_root_ids_exact(cohort_rows):
    by_nucleus = {cell["nucleus_id"]: cell for cell in cohort_rows}
    for nucleus, (root_old, root_new) in REFERENCE_CELLS.items():
        assert (
            by_nucleus[nucleus]["root_id_v117"],
            by_nucleus[nucleus]["root_id_v1926"],
        ) == (root_old, root_new)
    for nucleus in SAME_ID_CELLS:
        assert same_id(by_nucleus[nucleus])
