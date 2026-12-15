"""`dendrometer microns` (SPEC_V2 §8): the command, on small caches built in a temporary folder."""

import csv
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from dendrometer import cli
from dendrometer.microns import cache_fetch, read_cohort, run_cell, run_cohort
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


def test_microns_on_the_six_fixture_cells(tmp_path, capsys):
    # A cache holding only the fixture cells: their rows of the committed cohort table, and their skeletons.
    cache = tmp_path / "cache"
    cache.mkdir()
    shutil.copytree(REPO / "data" / "fixtures" / "microns" / "skeletons", cache / "skeletons")
    with (REPO / "data" / "microns" / "cohort.csv").open(newline="") as f:
        rows = [row for row in csv.DictReader(f) if int(row["nucleus_id"]) in FIXTURE_NUCLEI]
    with (cache / "cohort.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COHORT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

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
