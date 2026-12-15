"""`dendrometer microns` (SPEC_V2 §8): the command, on small caches built in a temporary folder.

Also the tables it writes beside the per-cell files: cells.json and summary.json (SPEC_V2 §6),
and tiers.json (SPEC_V2 §7), whose checks are tested in tests/test_tiers.py.
Last, the sample of cells whose skeletons it copies into skeletons/ for the viewer (SPEC_V2 §8).
"""

import csv
import json
import shutil
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from dendrometer import cli, microns
from dendrometer.compare import group_summaries
from dendrometer.microns import cache_fetch, cohort_summary, read_cohort, run_cell, run_cohort, sample_cells, write_sample
from dendrometer.schema import AXON, DENDRITE, SOMA, CohortCell

S, A, D = SOMA, AXON, DENDRITE
REPO = Path(__file__).parent.parent
COHORT_COLUMNS = ["nucleus_id", "root_id_v117", "root_id_v1926", "strategy_dendrite", "strategy_axon"]
FIXTURE_NUCLEI = {269247, 269485, 324332, 517898, 588839, 588983}  # the six cells of SPEC_V2 §7's table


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


WHOLE = skeleton_of([(0, 0, S, -1), (10, 0, D, 0), (20, 0, D, 1), (0, -10, A, 0), (0, -20, A, 3)])
SHORTER = skeleton_of([(0, 0, S, -1), (10, 0, D, 0), (0, -10, D, 0)])
FRAGMENT = {
    "vertices": np.array([[5000.0, 5000.0, 0.0]]), "edges": np.zeros((0, 2), dtype=int),
    "radius": np.array([np.nan]), "compartment": np.array([D]), "root": np.int64(0),
}  # fmt: skip


def make_cache(folder: Path, cells: list[tuple[int, str, str]], skeletons: dict[str, dict]) -> Path:
    """A cache folder: cohort.csv with one row per (nucleus id, v117 root, v1926 root), and skeletons/."""
    (folder / "skeletons").mkdir(parents=True)
    with (folder / "cohort.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COHORT_COLUMNS)
        for nucleus_id, old_root, new_root in cells:
            writer.writerow([nucleus_id, old_root, new_root, "dendrite_extended", "axon_fully_extended"])
    for root_id, sk in skeletons.items():
        np.savez_compressed(folder / "skeletons" / f"{root_id}.npz", **sk)
    return folder


@pytest.fixture
def mixed_cache(tmp_path) -> Path:
    """Three cells: one that measures, one whose v117 skeleton is a fragment, one whose v117 file is missing."""
    cells = [
        (101, "864691130000000101", "864691130000000201"),
        (102, "864691130000000102", "864691130000000202"),
        (103, "864691130000000103", "864691130000000203"),
    ]
    skeletons = {
        "864691130000000101": SHORTER, "864691130000000201": WHOLE,
        "864691130000000102": FRAGMENT, "864691130000000202": WHOLE,
        "864691130000000203": WHOLE,
    }  # fmt: skip
    return make_cache(tmp_path / "cache", cells, skeletons)


def test_run_cohort_writes_every_cell_and_returns_them_in_order(mixed_cache, tmp_path):
    cells = read_cohort(mixed_cache / "cohort.csv")
    results = run_cohort(cells, cache_fetch(mixed_cache / "skeletons"), tmp_path / "out")
    assert [result["nucleus_id"] for result in results] == [101, 102, 103]
    assert [result["status"] for result in results] == ["ok", "not_measured", "failed"]
    for result in results:
        written = json.loads((tmp_path / "out" / f"{result['nucleus_id']}.json").read_text())
        assert written == json.loads(json.dumps(result))


def test_run_cohort_carries_on_past_a_failed_cell(tmp_path):
    def fetch(root_id: str) -> dict:
        if root_id == "bad":
            raise OSError("unreadable")
        return WHOLE

    cells = [CohortCell(1, "bad", "new", "dendrite_clean", "none"), CohortCell(2, "old", "new", "dendrite_clean", "none")]
    results = run_cohort(cells, fetch, tmp_path)
    assert [result["status"] for result in results] == ["failed", "ok"]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["1.json", "2.json"]


def test_microns_reports_the_three_counts_and_exits_1_when_a_cell_failed(mixed_cache, tmp_path, capsys):
    out = tmp_path / "results" / "microns"
    assert cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)]) == 1
    printed = capsys.readouterr().out
    assert "cells     3: 1 measured, 1 not measured, 1 failed" in printed
    assert "failed    nucleus 103: FileNotFoundError" in printed
    assert f"wrote     {out / 'cells'} (3 files)" in printed
    assert sorted(path.name for path in (out / "cells").iterdir()) == ["101.json", "102.json", "103.json"]
    assert json.loads((out / "cells" / "103.json").read_text())["status"] == "failed"  # written, to show what failed


def test_microns_exits_0_when_no_cell_failed(tmp_path, capsys):
    cache = make_cache(
        tmp_path / "cache",
        [(101, "864691130000000101", "864691130000000201"), (102, "864691130000000102", "864691130000000202")],
        {"864691130000000101": SHORTER, "864691130000000201": WHOLE,
         "864691130000000102": FRAGMENT, "864691130000000202": WHOLE},
    )  # fmt: skip
    assert cli.main(["microns", "--cache", str(cache), "--out", str(tmp_path / "out")]) == 0
    assert "cells     2: 1 measured, 1 not measured, 0 failed" in capsys.readouterr().out


def test_microns_recomputes_every_cell_on_every_run(mixed_cache, tmp_path):
    out = tmp_path / "out"
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)])
    (out / "cells" / "101.json").write_text('{"status": "left over from an earlier run"}')
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)])
    assert json.loads((out / "cells" / "101.json").read_text())["status"] == "ok"


def test_microns_lists_at_most_ten_failed_cells(tmp_path, capsys):
    cells = [(n, f"8646911300000001{n:02d}", f"8646911300000002{n:02d}") for n in range(12)]
    cache = make_cache(tmp_path / "cache", cells, {})  # no skeleton files at all
    assert cli.main(["microns", "--cache", str(cache), "--out", str(tmp_path / "out")]) == 1
    printed = capsys.readouterr().out
    assert "cells     12: 0 measured, 0 not measured, 12 failed" in printed
    assert printed.count("failed    nucleus") == 10
    assert "failed    and 2 more; each cell's file holds its error" in printed


def test_microns_stops_when_the_cache_is_missing(tmp_path, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["microns", "--cache", str(tmp_path / "nowhere"), "--out", str(tmp_path / "out")])
    assert stopped.value.code == 2
    assert "run scripts/fetch_microns.py first" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()  # nothing is written


def test_microns_stops_when_only_the_cohort_table_is_there(tmp_path, capsys):
    # A fresh clone has data/microns/cohort.csv, which is committed, and no skeletons yet.
    (tmp_path / "cache").mkdir()
    shutil.copyfile(REPO / "data" / "microns" / "cohort.csv", tmp_path / "cache" / "cohort.csv")
    with pytest.raises(SystemExit):
        cli.main(["microns", "--cache", str(tmp_path / "cache"), "--out", str(tmp_path / "out")])
    assert "run scripts/fetch_microns.py first" in capsys.readouterr().err


def make_fixture_cache(folder: Path) -> Path:
    """A cache holding only the fixture cells: their rows of the committed cohort table, and their skeletons."""
    folder.mkdir()
    shutil.copytree(REPO / "data" / "fixtures" / "microns" / "skeletons", folder / "skeletons")
    with (REPO / "data" / "microns" / "cohort.csv").open(newline="") as f:
        rows = [row for row in csv.DictReader(f) if int(row["nucleus_id"]) in FIXTURE_NUCLEI]
    with (folder / "cohort.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COHORT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return folder


def test_microns_on_the_six_fixture_cells(tmp_path, capsys):
    cache = make_fixture_cache(tmp_path / "cache")
    out = tmp_path / "out"
    assert cli.main(["microns", "--cache", str(cache), "--out", str(out)]) == 0
    assert "cells     6: 6 measured, 0 not measured, 0 failed" in capsys.readouterr().out

    written = json.loads((out / "cells" / "588983.json").read_text())
    cell = next(cell for cell in read_cohort(cache / "cohort.csv") if cell.nucleus_id == 588983)
    assert written == json.loads(json.dumps(run_cell(cell, cache_fetch(cache / "skeletons"))))
    assert written["root_id_v1926"] == "864691135572530981"
    assert written["metrics"]["v1926"]["dendrite"]["n_tips"] == 65


def test_run_is_still_there_and_a_command_is_still_required(capsys):
    with pytest.raises(SystemExit):
        cli.main([])
    assert "{run,microns}" in capsys.readouterr().err


# --- The cohort's tables: cells.json and summary.json ---


def test_microns_writes_the_cohort_table_and_the_summary(mixed_cache, tmp_path, capsys):
    out = tmp_path / "out"
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)])
    assert f"wrote     {out / 'cells.json'}, {out / 'summary.json'}" in capsys.readouterr().out

    # cells.json is every cell's result in the order of cohort.csv, the same as the per-cell files.
    table = json.loads((out / "cells.json").read_text())
    assert [(cell["nucleus_id"], cell["status"]) for cell in table] == [(101, "ok"), (102, "not_measured"), (103, "failed")]
    for cell in table:
        assert cell == json.loads((out / "cells" / f"{cell['nucleus_id']}.json").read_text())
    assert table[0]["root_id_v117"] == "864691130000000101"  # still a string

    summary = json.loads((out / "summary.json").read_text())
    assert list(summary) == ["cells", "axon_left_out", "length_change_um", "groups"]
    assert summary["cells"] == {"cohort": 3, "measured": 1, "not_measured": 1, "failed": 1}


def test_microns_prints_the_difference_in_total_length_for_each_group(mixed_cache, tmp_path, capsys):
    # Cell 101 had 10 µm of dendrite and of axon at v117, and has 20 µm of each at v1926.
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(tmp_path / "out")])
    printed = capsys.readouterr().out
    assert "length    dendrite_extended: 1 cells, median -50.0% (quartiles -50.0% to -50.0%)" in printed
    assert "length    axon_fully_extended: 1 cells, median -50.0% (quartiles -50.0% to -50.0%)" in printed
    assert printed.count("length    ") == 2  # total length only; the other metrics are in summary.json


def test_microns_rewrites_the_tables_on_every_run(mixed_cache, tmp_path):
    out = tmp_path / "out"
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)])
    (out / "summary.json").write_text('{"left over": true}')
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)])
    assert "groups" in json.loads((out / "summary.json").read_text())


# Dendrite only, at v1926 and (shorter) at v117.
NO_AXON = skeleton_of([(0, 0, S, -1), (10, 0, D, 0), (20, 0, D, 1)])
NO_AXON_SHORTER = skeleton_of([(0, 0, S, -1), (10, 0, D, 0)])


@pytest.fixture(scope="module")
def five_results() -> list[dict]:
    """One cell of each kind the summary tells apart."""
    skeletons = {
        "old": SHORTER, "new": WHOLE, "old-bare": NO_AXON_SHORTER, "new-bare": NO_AXON, "fragment": FRAGMENT,
    }  # fmt: skip
    cells = [
        CohortCell(1, "old", "new", "dendrite_extended", "axon_fully_extended"),               # in every summary
        CohortCell(2, "old", "new", "dendrite_extended", "none"),                              # no axon strategy
        CohortCell(3, "old-bare", "new-bare", "dendrite_clean", "axon_partially_extended"),    # a strategy, no axon
        CohortCell(4, "fragment", "new", "dendrite_clean", "axon_fully_extended"),             # not measured
        CohortCell(5, "missing", "new", "dendrite_clean", "axon_fully_extended"),              # failed
    ]  # fmt: skip
    return [run_cell(cell, skeletons.__getitem__) for cell in cells]


def test_the_summary_counts_the_cohort_by_status(five_results):
    assert [r["status"] for r in five_results] == ["ok", "ok", "ok", "not_measured", "failed"]
    assert cohort_summary(five_results)["cells"] == {"cohort": 5, "measured": 3, "not_measured": 1, "failed": 1}


def test_the_summary_counts_what_the_axon_groups_leave_out(five_results):
    summary = cohort_summary(five_results)
    assert summary["axon_left_out"] == {"strategy_none": 1, "no_axon_at_v1926": 1}
    axon_cells = sum(g["n_cells"] for g in summary["groups"] if g["compartment"] == "axon" and g["metric"] == "total_length")
    assert axon_cells == 3 - 1 - 1


def test_the_summary_holds_the_median_added_and_removed_length(five_results):
    # Added: 20 µm in cells 1 and 2 (10 of dendrite, 10 of axon) and 10 µm in cell 3. Nothing was removed.
    assert [r["added_um"]["total"] for r in five_results[:3]] == pytest.approx([20, 20, 10])
    assert cohort_summary(five_results)["length_change_um"] == pytest.approx(
        {"added_median": 20, "removed_median": 0, "gap_median_size": 0}
    )


def test_the_summarys_groups_are_the_group_summaries(five_results):
    summary = cohort_summary(five_results)
    assert summary["groups"] == [asdict(s) for s in group_summaries(five_results)]
    assert len(summary["groups"]) == (2 + 1) * 8  # two dendrite groups and one axon group, eight metrics each
    json.dumps(summary, allow_nan=False)


def test_a_cohort_with_nothing_measured_still_has_a_summary(five_results):
    for results in ([], five_results[3:]):
        summary = cohort_summary(results)
        assert summary["cells"]["measured"] == 0
        assert summary["axon_left_out"] == {"strategy_none": 0, "no_axon_at_v1926": 0}
        assert summary["length_change_um"] == {"added_median": None, "removed_median": None, "gap_median_size": None}
        assert summary["groups"] == []
        json.dumps(summary, allow_nan=False)


def test_the_summary_reads_its_results_once(five_results):
    assert cohort_summary(r for r in five_results) == cohort_summary(five_results)


def test_microns_summary_on_the_six_fixture_cells(tmp_path):
    cache = make_fixture_cache(tmp_path / "cache")
    out = tmp_path / "out"
    assert cli.main(["microns", "--cache", str(cache), "--out", str(out)]) == 0

    summary = json.loads((out / "summary.json").read_text())
    assert summary["cells"] == {"cohort": 6, "measured": 6, "not_measured": 0, "failed": 0}
    assert summary["axon_left_out"] == {"strategy_none": 0, "no_axon_at_v1926": 0}
    # The six are all dendrite_extended; three are axon_fully_extended and three axon_interareal.
    assert sorted({(g["strategy"], g["n_cells"]) for g in summary["groups"]}) == [
        ("axon_fully_extended", 3), ("axon_interareal", 3), ("dendrite_extended", 6),
    ]  # fmt: skip
    assert summary["length_change_um"]["gap_median_size"] == pytest.approx(2.432, abs=0.001)
    assert len(json.loads((out / "cells.json").read_text())) == 6


# --- The tier report: tiers.json ---


def test_microns_writes_the_tier_report(mixed_cache, tmp_path, capsys):
    out = tmp_path / "out"
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)])
    printed = capsys.readouterr().out
    assert f"{out / 'summary.json'}, {out / 'tiers.json'}" in printed
    tiers = json.loads((out / "tiers.json").read_text())
    assert list(tiers) == ["tier5", "tier6", "tier7"]
    # A hand-built cache holds none of the reference cells and is not the full cohort.
    assert "Tier 5    not run (2 checks skipped)" in printed
    assert "Tier 6    not run (2 checks skipped)" in printed
    assert "Tier 7    not run (3 checks skipped)" in printed


def test_skipped_checks_do_not_change_the_exit_code(tmp_path):
    cache = make_cache(
        tmp_path / "cache",
        [(101, "864691130000000101", "864691130000000201")],
        {"864691130000000101": SHORTER, "864691130000000201": WHOLE},
    )
    assert cli.main(["microns", "--cache", str(cache), "--out", str(tmp_path / "out")]) == 0


def test_microns_runs_the_reference_checks_on_the_fixture_cells(tmp_path, capsys):
    cache = make_fixture_cache(tmp_path / "cache")
    out = tmp_path / "out"
    assert cli.main(["microns", "--cache", str(cache), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "Tier 5    passed (1 checks, 1 skipped)" in printed
    assert "Tier 6    passed (1 checks, 1 skipped)" in printed
    assert "Tier 7    passed (1 checks, 2 skipped)" in printed
    tiers = json.loads((out / "tiers.json").read_text())
    assert all(tier["passed"] for tier in tiers.values())
    assert tiers["tier6"]["checks"][0] == {"name": "reference table", "status": "passed", "detail": "12 of 12 rows match"}


def test_microns_exits_1_and_says_which_check_failed(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(microns, "REFERENCE_CELL", microns.REFERENCE_CELL | {"points": 7446})
    cache = make_fixture_cache(tmp_path / "cache")
    assert cli.main(["microns", "--cache", str(cache), "--out", str(tmp_path / "out")]) == 1  # no cell failed, a tier did
    printed = capsys.readouterr().out
    assert "Tier 5    FAILED\n          reference cell 588983 at v1926: 7,445 points, soma at row 7444" in printed
    assert "Tier 6    passed" in printed
    assert json.loads((tmp_path / "out" / "tiers.json").read_text())["tier5"]["passed"] is False  # still written


def test_a_tier_line_counts_its_checks():
    passed = {"name": "a", "status": "passed", "detail": "fine"}
    skipped = {"name": "b", "status": "skipped", "detail": "not here"}
    failed = {"name": "c", "status": "failed", "detail": "3 of 4"}
    assert cli.tier_lines("tier5", {"passed": True, "checks": [passed, passed]}) == ["Tier 5    passed (2 checks)"]
    assert cli.tier_lines("tier6", {"passed": True, "checks": [passed, skipped]}) == ["Tier 6    passed (1 checks, 1 skipped)"]
    assert cli.tier_lines("tier7", {"passed": True, "checks": [skipped]}) == ["Tier 7    not run (1 checks skipped)"]
    assert cli.tier_lines("tier7", {"passed": False, "checks": [passed, failed, skipped]}) == [
        "Tier 7    FAILED",
        "          c: 3 of 4",
    ]


# --- The sample of cells the viewer can draw: skeletons/ ---


def measured(nucleus_id: int, dendrite_difference: float | None) -> dict:
    """A result with only what the sample reads."""
    return {
        "nucleus_id": nucleus_id, "status": "ok", "root_id_v117": f"old{nucleus_id}", "root_id_v1926": f"new{nucleus_id}",
        "differences": {"dendrite": {"total_length": dendrite_difference}},
    }  # fmt: skip


def test_a_small_cohort_is_sampled_whole():
    results = [measured(3, 5.0), measured(1, -20.0), measured(2, 0.0)]
    assert sample_cells(results) == [1, 2, 3]  # in nucleus id order


def test_a_large_cohort_is_sampled_evenly_across_the_difference():
    # 1,000 cells whose difference rises with their nucleus id: -500 % ... +499 %.
    results = [measured(n, float(n - 500)) for n in range(1000)]
    sample = sample_cells(results, n=100)
    assert len(sample) == 100
    assert (sample[0], sample[-1]) == (0, 999)  # the two ends are always in
    steps = {later - earlier for earlier, later in zip(sample, sample[1:])}
    assert steps <= {10, 11}  # 999 / 99 is a little over 10


def test_the_sample_goes_by_the_difference_not_the_nucleus_id():
    results = [measured(n, float(-n)) for n in range(1000)]  # now the difference falls as the id rises
    assert sample_cells(results, n=3) == [0, 500, 999]
    results = [measured(1, 9.0), measured(2, -9.0), measured(3, 0.0), measured(4, 1.0), measured(5, 2.0)]
    assert sample_cells(results, n=2) == [1, 2]  # the lowest and the highest


def test_cells_with_the_same_difference_are_sampled_the_same_way_every_time():
    results = [measured(n, 0.0) for n in range(50)]
    assert sample_cells(results, n=5) == sample_cells(list(reversed(results)), n=5) == [0, 12, 24, 36, 49]


def test_the_reference_cells_are_always_in_the_sample():
    results = [measured(n, float(n)) for n in range(1000)] + [measured(588983, 3.5), measured(269247, 0.0)]
    sample = sample_cells(results, n=10)
    assert {588983, 269247} <= set(sample)
    assert 10 <= len(sample) <= 12


def test_only_measured_cells_with_a_difference_are_sampled():
    results = [
        measured(1, -5.0),
        measured(2, None),  # no dendrite at v1926 to take a percentage of
        {"nucleus_id": 3, "status": "not_measured", "root_id_v117": "old3", "root_id_v1926": "new3"},
        {"nucleus_id": 4, "status": "failed", "root_id_v117": "old4", "root_id_v1926": "new4"},
        {"nucleus_id": 588839, "status": "not_measured", "root_id_v117": "o", "root_id_v1926": "n"},  # even a reference cell
    ]
    assert sample_cells(results) == [1]
    assert sample_cells([]) == []


def test_write_sample_copies_both_skeletons_of_each_sampled_cell(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    for name in ("old1", "new1", "old2", "new2", "both3"):
        (cache / f"{name}.npz").write_bytes(name.encode())
    results = [measured(1, -5.0), measured(2, 5.0), measured(3, 0.0) | {"root_id_v117": "both3", "root_id_v1926": "both3"}]
    out = tmp_path / "out" / "skeletons"

    assert write_sample(results, cache, out, n=2) == [1, 2]
    assert sorted(path.name for path in out.iterdir()) == ["new1.npz", "new2.npz", "old1.npz", "old2.npz"]
    assert (out / "old1.npz").read_bytes() == b"old1"

    # A second run with another sample leaves only that sample's files. A same-id cell is one file.
    assert write_sample(results[1:], cache, out) == [2, 3]
    assert sorted(path.name for path in out.iterdir()) == ["both3.npz", "new2.npz", "old2.npz"]


def test_microns_copies_the_samples_skeletons(mixed_cache, tmp_path, capsys):
    out = tmp_path / "out"
    cli.main(["microns", "--cache", str(mixed_cache), "--out", str(out)])
    # Of the three cells only 101 was measured, so only its two skeletons are copied.
    assert sorted(path.name for path in (out / "skeletons").iterdir()) == ["864691130000000101.npz", "864691130000000201.npz"]
    assert (out / "skeletons" / "864691130000000201.npz").read_bytes() == (mixed_cache / "skeletons" / "864691130000000201.npz").read_bytes()
    assert f"wrote     {out / 'skeletons'} (both releases of 1 cells, for the viewer)" in capsys.readouterr().out


def test_microns_samples_all_six_fixture_cells(tmp_path):
    cache = make_fixture_cache(tmp_path / "cache")
    out = tmp_path / "out"
    cli.main(["microns", "--cache", str(cache), "--out", str(out)])
    assert len(list((out / "skeletons").glob("*.npz"))) == 12
