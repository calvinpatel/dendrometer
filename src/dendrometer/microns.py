"""The per-cell MICrONS run (SPEC_V2 §8): read the cache, measure a cell at both releases, write its result."""

import csv
import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from dendrometer.metrics import compute_metrics
from dendrometer.schema import AXON, DENDRITE, SOMA, CohortCell, Metrics, Morphology
from dendrometer.skeleton import compartment_issues, skeleton_to_morphology
from dendrometer.compare import (
    added_length, carry_labels, group_summaries, metric_differences, removed_length, summary_cells
)

# A fetch takes a root id and returns that skeleton's arrays. Passing it in keeps run_cell free of file reads.
Fetch = Callable[[str], Mapping[str, Any]]

NO_SOMA = "the v117 skeleton has no soma point"

# The compartments every cell is measured in, by the name they have in a result file.
COMPARTMENTS = {"dendrite": DENDRITE, "axon": AXON}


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