"""The MICrONS run (SPEC_V2 §8): read the cache, measure each cell at both releases, write its result.

Also, the two things made from every cell's result: the cohort summary (§6) and the Tier 5 to 7 report (§7).
"""

import csv
import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any
import shutil

import numpy as np

from dendrometer.metrics import compute_metrics
from dendrometer.schema import AXON, DENDRITE, SOMA, CohortCell, Metrics, Morphology
from dendrometer.skeleton import compartment_issues, skeleton_to_morphology
from dendrometer.compare import (
    MATCHING_DISTANCE_UM,
    added_length,
    carry_labels,
    group_summaries,
    metric_differences,
    nearest,
    removed_length,
    summary_cells,
)

# A fetch takes a root id and returns that skeleton's arrays. Passing it in keeps run_cell free of file reads.
Fetch = Callable[[str], Mapping[str, Any]]

NO_SOMA = "the v117 skeleton has no soma point"

# The compartments every cell is measured in, by the name they have in a result file.
COMPARTMENTS = {"dendrite": DENDRITE, "axon": AXON}

COHORT_CELLS = 2167     # SPEC_V2 §3.2
MEASURED_CELLS = 2158
NOT_MEASURED_CELLS = 9
SAME_ID_CELLS = 68
TIER5_CELLS = 20
CODED_AT_BOTH = 1146    # cells the service gives axon codes at both releases (SPEC_V2 §5)
AGREEMENT_PERCENT = 99.5
AGREEMENT_WITHIN = 0.1

# Nucleus 588983 at v1926, as the cache holds it (Tier 5).
REFERENCE_CELL = {
    "nucleus_id": 588983, "root_id": "864691135572530981", "points": 7445, "soma_row": 7444,
    "soma_points": 1, "axon_points": 3962, "dendrite_points": 3482, "total_um": 14846.251,
}  # fmt: skip

# SPEC_V2 §7's table: nucleus id, release, root id, points, dendrite µm, dendrite tips, axon µm, axon tips.
# Checked by hand on 2026-12-11 with a script that used none of Dendrometer's code.
# Each row is measured with that skeleton's own codes, not carried ones.
REFERENCE_TABLE = [
    (588983,  117, "864691135337845734",  7389, 7126.2, 64,  7603.0,  33),
    (588983, 1926, "864691135572530981",  7445, 7243.2, 65,  7603.0,  33),
    (517898,  117, "864691135341159877",  1534, 3269.2, 53,     0.0,   0),
    (517898, 1926, "864691135686494647",  5044, 4350.4, 55,  6360.1,  46),
    (324332,  117, "864691135431750898",  9138, 2735.6, 33, 14975.8, 245),
    (324332, 1926, "864691135939998724", 17080, 3667.9, 35, 30283.7, 210),
    (269485,  117, "864691135730415801", 11458, 2912.8, 30, 20045.7, 195),
    (269485, 1926, "864691136195284556", 11653, 3075.1, 31, 20342.7, 197),
    (269247,  117, "864691135584074360",  4738, 2858.1, 16,  6824.2,  53),
    (269247, 1926, "864691135479404742",  4738, 2858.1, 16,  6824.2,  53),
    (588839,  117, "864691135358985048",  8737, 5588.8, 39, 12154.3,  43),
    (588839, 1926, "864691136210344892",  8805, 5756.2, 39, 12154.3,  43),
]  # fmt: skip
IDENTICAL_NUCLEUS = 269247  # two root ids, the same points, edges and codes (Tier 7)
SAMPLE_CELLS = 100


def read_cohort(path: Path) -> list[CohortCell]:
    """The cohort table, one CohortCell per row. Root ids are read as text, so no digit is lost."""
    with path.open(newline="") as f:
        return [
            CohortCell(
                nucleus_id=int(row["nucleus_id"]),
                root_id_v117=row["root_id_v117"],
                root_id_v1926=row["root_id_v1926"],
                strategy_dendrite=row["strategy_dendrite"],
                strategy_axon=row["strategy_axon"],
            )
            for row in csv.DictReader(f)
        ]


def cache_fetch(skeletons_dir: Path) -> Fetch:
    """A fetch that reads `<root id>.npz` from a folder of cached skeletons."""
    def fetch(root_id: str) -> dict[str, np.ndarray]:
        with np.load(skeletons_dir / f"{root_id}.npz") as saved:
            return {name: saved[name] for name in saved.files}

    return fetch


def run_cell(cell: CohortCell, fetch: Fetch) -> dict[str, Any]:
    """Measure one cell at v117 and v1926. Returns a JSON-ready result and never raises.

    Every result holds the cell's ids and strategies, `same_id`, and a `status`:
    - "ok": plus `points`, `metrics` and `issues`, each keyed by "v117" and "v1926".
      v117 is measured with v1926's compartment codes carried over (SPEC_V2 §5).
    - "not_measured": plus `reason`. The v117 skeleton has no soma point (SPEC_V2 §3.2).
    - "failed": plus `error`. Anything that went wrong, so one bad cell never stops a run.
    """
    head = {"nucleus_id": cell.nucleus_id}
    ids = {
        "root_id_v117": cell.root_id_v117,
        "root_id_v1926": cell.root_id_v1926,
        "same_id": cell.root_id_v117 == cell.root_id_v1926,
        "strategy_dendrite": cell.strategy_dendrite,
        "strategy_axon": cell.strategy_axon,
    }
    try:
        old_sk = fetch(cell.root_id_v117)
        if np.asarray(old_sk["compartment"])[int(old_sk["root"])] != SOMA:
            return head | {"status": "not_measured"} | ids | {"reason": NO_SOMA}

        old, _ = skeleton_to_morphology(old_sk, cell.root_id_v117)
        new, new_issues = skeleton_to_morphology(fetch(cell.root_id_v1926), cell.root_id_v1926)
        carried = carry_labels(old, new)
        old_metrics, new_metrics = _both_compartments(carried), _both_compartments(new)
        added, removed = added_length(old, new), removed_length(old, new)
        # Net change is v1926 minus v117, so it has the sign of added minus removed: positive when the cell grew.
        net = sum(m.total_length for m in new_metrics.values()) - sum(m.total_length for m in old_metrics.values())
        added_minus_removed = added["total"] - removed["total"]
        return head | {"status": "ok"} | ids | {
            "points": {"v117": len(old.parent_index), "v1926": len(new.parent_index)},
            "metrics": {"v117": _as_dicts(old_metrics), "v1926": _as_dicts(new_metrics)},
            "differences": {
                name: metric_differences(old_metrics[name], new_metrics[name]) for name in COMPARTMENTS
            },
            "added_um": added,
            "removed_um": removed,
            "length_change_um": {
                "net": net,
                "added_minus_removed": added_minus_removed,
                "gap": added_minus_removed - net,
            },
            "issues": {
                "v117": [asdict(issue) for issue in compartment_issues(carried)],
                "v1926": [asdict(issue) for issue in new_issues],
            },
        }
    except Exception as error:  # on purpose: whatever went wrong belongs in this cell's result
        return head | {"status": "failed"} | ids | {"error": f"{type(error).__name__}: {error}"}


def run_cohort(cells: Sequence[CohortCell], fetch: Fetch, out_dir: Path) -> list[dict[str, Any]]:
    """Run every cell, writing each result as it finishes. Returns the results in the order of `cells`.

    A cell that fails is written like any other, and the run carries on.
    """
    results = []
    for cell in cells:
        result = run_cell(cell, fetch)
        write_result(result, out_dir)
        results.append(result)
    return results


def sample_cells(results: Iterable[Mapping[str, Any]], n: int = SAMPLE_CELLS) -> list[int]:
    """The nucleus ids of the cells whose skeletons go out with the results (SPEC_V2 §8).

    Measured cells sorted by their difference in dendrite total length, taking `n` evenly spaced
    from the lowest to the highest, plus the reference cells of SPEC_V2 §7. In nucleus id order.
    """
    measured = [r for r in results if r["status"] == "ok"]
    known = [r for r in measured if r["differences"]["dendrite"]["total_length"] is not None]
    ordered = sorted(known, key=lambda r: (r["differences"]["dendrite"]["total_length"], r["nucleus_id"]))
    if len(ordered) > n:
        ordered = [ordered[i * (len(ordered) - 1) // (n - 1)] for i in range(n)]
    reference = {row[0] for row in REFERENCE_TABLE}
    return sorted({r["nucleus_id"] for r in ordered} | {r["nucleus_id"] for r in measured if r["nucleus_id"] in reference})


def write_sample(results: Sequence[Mapping[str, Any]], skeleton_dir: Path, out_dir: Path, n: int = SAMPLE_CELLS) -> list[int]:
    """Copy the sample cells' skeletons from the cache into `out_dir`, and return their nucleus ids.

    Skeletons left there by an earlier run are removed first, so the folder holds this sample and nothing else.
    """
    nuclei = sample_cells(results, n)
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("*.npz"):
        stale.unlink()
    for result in results:
        if result["nucleus_id"] in nuclei:
            for root_id in {result["root_id_v117"], result["root_id_v1926"]}:  # one file when the id is the same
                shutil.copyfile(skeleton_dir / f"{root_id}.npz", out_dir / f"{root_id}.npz")
    return nuclei


def write_result(result: Mapping[str, Any], out_dir: Path) -> Path:
    """Write one cell's result to `<out_dir>/<nucleus id>.json`.

    The text goes to a temporary name first and is renamed when complete, so a crash
    never leaves a half-written file under the final name.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{result['nucleus_id']}.json"
    partial = path.with_name(path.name + ".part")
    partial.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    partial.replace(path)
    return path


def _both_compartments(m: Morphology) -> dict[str, Metrics]:
    return {name: compute_metrics(m, code) for name, code in COMPARTMENTS.items()}


def _as_dicts(metrics: Mapping[str, Metrics]) -> dict[str, dict[str, Any]]:
    return {name: asdict(found) for name, found in metrics.items()}


def cohort_summary(results: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The whole cohort in numbers, JSON-ready (SPEC_V2 §6).

    - `cells`: how many cells are in the cohort, and how many have each status.
    - `axon_left_out`: measured cells the axon summaries leave out, by reason.
    - `length_change_um`: across measured cells, the median added length, removed length, and size of the gap.
    - `groups`: every metric's differences summarized by strategy, one entry per GroupSummary.
    """
    results = list(results)
    statuses = Counter(r["status"] for r in results)
    measured = [r for r in results if r["status"] == "ok"]
    no_strategy = sum(r["strategy_axon"] == "none" for r in measured)
    return {
        "cells": {
            "cohort": len(results),
            "measured": statuses["ok"],
            "not_measured": statuses["not_measured"],
            "failed": statuses["failed"],
        },
        "axon_left_out": {
            "strategy_none": no_strategy,
            "no_axon_at_v1926": len(measured) - no_strategy - len(summary_cells(results, "axon")),
        },
        "length_change_um": {
            "added_median": _median(r["added_um"]["total"] for r in measured),
            "removed_median": _median(r["removed_um"]["total"] for r in measured),
            "gap_median_size": _median(abs(r["length_change_um"]["gap"]) for r in measured),
        },
        "groups": [asdict(summary) for summary in group_summaries(results)],
    }


def _median(values: Iterable[float]) -> float | None:
    """The median, or None when there are no values: JSON has no NaN to stand for "nothing"."""
    values = list(values)
    return float(np.median(values)) if values else None


def tier_report(
    results: Sequence[Mapping[str, Any]], cells: Sequence[CohortCell], fetch: Fetch, service_swc_dir: Path
) -> dict[str, Any]:
    """Tiers 5 to 7 on real cells, JSON-ready: {"tier5": {"passed", "checks"}, "tier6": ..., "tier7": ...}.

    Each check is {"name", "status", "detail"} with status "passed", "failed" or "skipped".
    A tier passes when none of its checks failed. A check that raises has failed.
    """
    tiers = {
        "tier5": [
            _run("reference cell 588983 at v1926", _check_reference_cell, cells, fetch),
            _run("converter against the service's own SWC", _check_service_swc, cells, fetch, service_swc_dir),
        ],
        "tier6": [
            _run("reference table", _check_reference_table, cells, fetch),
            _run("carried codes against the service's v117 codes", _check_label_agreement, cells, fetch),
        ],
        "tier7": [
            _run("same-id cells have no difference", _check_same_id, results),
            _run("nucleus 269247 has no difference and no change", _check_identical_cell, results),
            _run("cohort counts", _check_counts, results),
        ],
    }
    return {
        name: {"passed": all(check["status"] != "failed" for check in checks), "checks": checks}
        for name, checks in tiers.items()
    }


def tier5_cells(cells: Sequence[CohortCell]) -> list[CohortCell]:
    """The cells Tier 5 compares with the service's own SWC: 20, evenly spaced through the cohort by nucleus id."""
    ordered = sorted(cells, key=lambda cell: cell.nucleus_id)
    return [ordered[i * (len(ordered) - 1) // (TIER5_CELLS - 1)] for i in range(TIER5_CELLS)]


def label_agreement(cells: Iterable[CohortCell], fetch: Fetch) -> tuple[int, int, int]:
    """How often carried codes equal the service's own v117 codes (SPEC_V2 §5).

    Over the cells the service gives axon codes at both releases, and over their kept points.
    Returns (cells, kept points, kept points whose two codes are the same).
    """
    n_cells = kept_points = same_code = 0
    for cell in cells:
        old_sk, new_sk = fetch(cell.root_id_v117), fetch(cell.root_id_v1926)
        if not (np.asarray(old_sk["compartment"]) == AXON).any() or not (np.asarray(new_sk["compartment"]) == AXON).any():
            continue  # checked before converting, which is the slow part
        old, _ = skeleton_to_morphology(old_sk, cell.root_id_v117)
        new, _ = skeleton_to_morphology(new_sk, cell.root_id_v1926)
        distance, _ = nearest(old.xyz, new.xyz)
        kept = distance <= MATCHING_DISTANCE_UM
        n_cells += 1
        kept_points += int(kept.sum())
        same_code += int((carry_labels(old, new).types[kept] == old.types[kept]).sum())
    return n_cells, kept_points, same_code


def _run(name: str, check: Callable[..., tuple[bool | None, str]], *args: Any) -> dict[str, str]:
    """Run one check. It returns (True, False or None for skipped, a detail). An error is a failed check."""
    try:
        passed, detail = check(*args)
    except Exception as error:  # on purpose: a check that can't run has not passed
        passed, detail = False, f"{type(error).__name__}: {error}"
    status = "skipped" if passed is None else "passed" if passed else "failed"
    return {"name": name, "status": status, "detail": detail}


def _needs_full_cohort(n_cells: int) -> tuple[None, str] | None:
    """The skip for a cohort-wide check on anything but the full cohort, or None on the full cohort."""
    if n_cells == COHORT_CELLS:
        return None
    return None, f"needs the full cohort of {COHORT_CELLS:,} cells; this one has {n_cells:,}"


def _total_length(m: Morphology) -> float:
    return sum(found.total_length for found in _both_compartments(m).values())


def _check_reference_cell(cells: Sequence[CohortCell], fetch: Fetch) -> tuple[bool | None, str]:
    want = REFERENCE_CELL
    cell = next((cell for cell in cells if cell.nucleus_id == want["nucleus_id"]), None)
    if cell is None:
        return None, f"nucleus {want['nucleus_id']} is not in this cohort"
    sk = fetch(cell.root_id_v1926)
    m, _ = skeleton_to_morphology(sk, cell.root_id_v1926)
    codes = Counter(m.types.tolist())
    found = {
        "nucleus_id": cell.nucleus_id, "root_id": cell.root_id_v1926, "points": len(m.parent_index),
        "soma_row": int(sk["root"]), "soma_points": codes[SOMA], "axon_points": codes[AXON],
        "dendrite_points": codes[DENDRITE], "total_um": round(_total_length(m), 3),
    }  # fmt: skip
    detail = (
        f"{found['points']:,} points, soma at row {found['soma_row']}, "
        f"{found['soma_points']} / {found['axon_points']:,} / {found['dendrite_points']:,} soma / axon / dendrite, "
        f"{found['total_um']:,.3f} µm"
    )
    return found == want, detail


def _check_service_swc(cells: Sequence[CohortCell], fetch: Fetch, service_swc_dir: Path) -> tuple[bool | None, str]:
    if skip := _needs_full_cohort(len(cells)):
        return skip
    if not service_swc_dir.is_dir():
        return None, f"no service SWC files in {service_swc_dir}"
    matching, largest, wrong = 0, 0.0, []
    for cell in tier5_cells(cells):
        root_id = cell.root_id_v1926
        with (service_swc_dir / f"{root_id}.csv").open(newline="") as f:
            swc = list(csv.DictReader(f))
        # The service's SWC is in µm, with a parent id on each row. Its length is measured straight from those rows.
        row_of = {row["id"]: i for i, row in enumerate(swc)}
        xyz = np.array([[float(row[axis]) for axis in "xyz"] for row in swc])
        child = [i for i, row in enumerate(swc) if row["parent"] != "-1"]
        parent = [row_of[swc[i]["parent"]] for i in child]
        swc_um = float(np.linalg.norm(xyz[child] - xyz[parent], axis=1).sum())

        m, _ = skeleton_to_morphology(fetch(root_id), root_id)
        relative = abs(_total_length(m) - swc_um) / swc_um
        largest = max(largest, relative)
        same_points = len(m.parent_index) == len(swc)
        same_codes = Counter(m.types.tolist()) == Counter(int(row["type"]) for row in swc)
        if same_points and same_codes and relative <= 1e-9:
            matching += 1
        else:
            wrong.append(root_id)
    detail = f"{matching} of {TIER5_CELLS} cells within 1e-9 of the service's total length; largest relative difference {largest:.1e}"
    if wrong:
        detail += f"; differs: {', '.join(wrong)}"
    return matching == TIER5_CELLS, detail


def _check_reference_table(cells: Sequence[CohortCell], fetch: Fetch) -> tuple[bool | None, str]:
    by_nucleus = {cell.nucleus_id: cell for cell in cells}
    rows = [row for row in REFERENCE_TABLE if row[0] in by_nucleus]
    if not rows:
        return None, "none of the reference cells are in this cohort"
    wrong = []
    for nucleus_id, release, root_id, points, dendrite_um, dendrite_tips, axon_um, axon_tips in rows:
        cell = by_nucleus[nucleus_id]
        cohort_root = cell.root_id_v117 if release == 117 else cell.root_id_v1926
        m, _ = skeleton_to_morphology(fetch(cohort_root), cohort_root)
        dendrite, axon = compute_metrics(m, DENDRITE), compute_metrics(m, AXON)
        matches = (
            cohort_root == root_id
            and len(m.parent_index) == points
            and abs(dendrite.total_length - dendrite_um) <= 0.1  # lengths within 0.1 µm
            and abs(axon.total_length - axon_um) <= 0.1
            and (dendrite.n_tips, axon.n_tips) == (dendrite_tips, axon_tips)  # tip counts exactly
        )
        if not matches:
            wrong.append(f"{nucleus_id} at v{release}")
    detail = f"{len(rows) - len(wrong)} of {len(rows)} rows match"
    if len(rows) < len(REFERENCE_TABLE):
        detail += f"; {len(REFERENCE_TABLE) - len(rows)} rows are not in this cohort"
    if wrong:
        detail += f"; differs: {', '.join(wrong)}"
    return not wrong, detail


def _check_label_agreement(cells: Sequence[CohortCell], fetch: Fetch) -> tuple[bool | None, str]:
    if skip := _needs_full_cohort(len(cells)):
        return skip
    n_cells, kept_points, same_code = label_agreement(cells, fetch)
    percent = 100 * same_code / kept_points
    passed = n_cells == CODED_AT_BOTH and abs(percent - AGREEMENT_PERCENT) <= AGREEMENT_WITHIN
    return passed, f"{n_cells:,} cells coded at both releases, {percent:.2f}% of {kept_points:,} kept points agree"


def _no_change(result: Mapping[str, Any]) -> bool:
    """True for a measured cell with every difference exactly zero and nothing added or removed."""
    return (
        result["status"] == "ok"
        and all(value == 0 for part in result["differences"].values() for value in part.values())
        and result["added_um"]["total"] == 0
        and result["removed_um"]["total"] == 0
    )


def _check_same_id(results: Sequence[Mapping[str, Any]]) -> tuple[bool | None, str]:
    if skip := _needs_full_cohort(len(results)):
        return skip
    same_id = [r for r in results if r["same_id"]]
    unchanged = sum(_no_change(r) for r in same_id)
    passed = len(same_id) == SAME_ID_CELLS and unchanged == len(same_id)
    return passed, f"{unchanged} of {len(same_id)} same-id cells have every difference exactly zero"


def _check_identical_cell(results: Sequence[Mapping[str, Any]]) -> tuple[bool | None, str]:
    result = next((r for r in results if r["nucleus_id"] == IDENTICAL_NUCLEUS), None)
    if result is None:
        return None, f"nucleus {IDENTICAL_NUCLEUS} is not in this cohort"
    passed = not result["same_id"] and _no_change(result)
    return passed, "two root ids, zero difference on every metric, nothing added or removed" if passed else "it differs"


def _check_counts(results: Sequence[Mapping[str, Any]]) -> tuple[bool | None, str]:
    if skip := _needs_full_cohort(len(results)):
        return skip
    statuses = Counter(r["status"] for r in results)
    same_id = sum(r["same_id"] for r in results)
    found = (len(results), same_id, statuses["ok"], statuses["not_measured"], statuses["failed"])
    detail = (
        f"{found[0]:,} cells ({found[0] - same_id:,} with a changed root id, {same_id} with the same): "
        f"{found[2]:,} measured, {found[3]} not measured, {found[4]} failed"
    )
    return found == (COHORT_CELLS, SAME_ID_CELLS, MEASURED_CELLS, NOT_MEASURED_CELLS, 0), detail