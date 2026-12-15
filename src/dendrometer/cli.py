"""`dendrometer run`: rebuild everything in results/ from the snapshot and the reference tables (SPEC §7).

`dendrometer microns`: rebuild everything in results/microns/ from the MICrONS cache (SPEC_V2 §8).
"""

import argparse
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from dendrometer.analysis import compare_groups
from dendrometer.metrics import compute_all
from dendrometer.microns import (
    Fetch,
    cache_fetch,
    read_cohort,
    run_cohort,
    cohort_summary,
    tier_report,
    write_sample,
)
from dendrometer.schema import CohortCell
from dendrometer.reference import (
    LAB_COLUMNS,
    LAB_FEATURES,
    LAB_TABLE,
    cohort,
    cohort_metrics_table,
    load_lab_table,
    load_measurements,
    load_published_statistics,
    neuron_records,
    tier2_report,
    tier4a_report,
    tier4b_report,
)

SNAPSHOT_DIR = Path("data/snapshot")
REFERENCE_DIR = Path("data/reference")
RESULTS_DIR = Path("results")
MICRONS_DIR = Path("data/microns")
MICRONS_RESULTS_DIR = Path("results/microns")


def build_results(snapshot_dir: Path, reference_dir: Path) -> dict[str, Any]:
    """Everything `dendrometer run` writes, as {file name: JSON-ready content}. Reads only."""
    # 1. Measure every neuron in the snapshot.
    metrics, issues = compute_all(snapshot_dir / "swc")

    # 2. The same D1 vs. D2 analysis twice: on the lab's values, and on ours.
    lab = load_lab_table(reference_dir)
    lab_cohort = cohort(lab)
    table, not_joined = cohort_metrics_table(metrics, lab_cohort)
    on_lab = compare_groups(lab_cohort, LAB_FEATURES)
    on_ours = compare_groups(table, list(LAB_COLUMNS))

    return {
        "neurons.json": neuron_records(metrics, lab),
        "issues.json": {neuron_id: [asdict(issue) for issue in found] for neuron_id, found in issues.items()},
        "tier2.json": tier2_report(metrics, load_measurements(snapshot_dir / "measurements"), lab),
        "tier4.json": {
            "tier4a": tier4a_report(on_lab, load_published_statistics(reference_dir)),
            "tier4b": tier4b_report(on_lab, on_ours, not_joined),
            "comparisons": {group: [asdict(c) for c in comparisons] for group, comparisons in on_ours.items()},
        },
    }


def write_results(results: Mapping[str, Any], out_dir: Path) -> list[Path]:
    """Write each entry to its own JSON file in `out_dir`, creating the folder if needed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, content in results.items():
        path = out_dir / name
        path.write_text(json.dumps(content, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        written.append(path)
    return written


def build_microns_results(
    results: Sequence[Mapping[str, Any]], cells: Sequence[CohortCell], fetch: Fetch, cache_dir: Path
) -> dict[str, Any]:
    """What `dendrometer microns` writes beside the per-cell files, as {file name: JSON-ready content}.

    The first two are made from the results alone. The tier report also reads the cache.
    """
    return {
        "cells.json": list(results),  # the cohort table: every cell's result, in the order of cohort.csv
        "summary.json": cohort_summary(results),
        "tiers.json": tier_report(results, cells, fetch, cache_dir / "service_swc"),
    }


def tier_lines(name: str, tier: Mapping[str, Any]) -> list[str]:
    """What the command prints for one tier of tiers.json: one line, plus one for each failed check."""
    label = f"Tier {name.removeprefix('tier')}"
    statuses = Counter(check["status"] for check in tier["checks"])
    if not tier["passed"]:
        failed = [check for check in tier["checks"] if check["status"] == "failed"]
        return [f"{label:9s} FAILED"] + [f"          {check['name']}: {check['detail']}" for check in failed]
    if not statuses["passed"]:
        return [f"{label:9s} not run ({statuses['skipped']} checks skipped)"]
    skipped = f", {statuses['skipped']} skipped" if statuses["skipped"] else ""
    return [f"{label:9s} passed ({statuses['passed']} checks{skipped})"]


def run_microns(cache_dir: Path, out_dir: Path) -> int:
    """`dendrometer microns`: measure every cohort cell at both releases, then write the cohort's tables.

    Writes one result file per cell as it goes, then cells.json, summary.json and tiers.json,
    then copies the skeletons of the cells the viewer can draw into skeletons/.
    Returns the exit code: 0 when no cell failed and no tier failed, 1 otherwise.
    """
    cells = read_cohort(cache_dir / "cohort.csv")
    fetch = cache_fetch(cache_dir / "skeletons")
    results = run_cohort(cells, fetch, out_dir / "cells")
    tables = build_microns_results(results, cells, fetch, cache_dir)
    written = write_results(tables, out_dir)
    sample = write_sample(results, cache_dir / "skeletons", out_dir / "skeletons")

    counts = tables["summary.json"]["cells"]
    print(
        f"cells     {counts['cohort']}: {counts['measured']} measured, "
        f"{counts['not_measured']} not measured, {counts['failed']} failed"
    )
    failed = [result for result in results if result["status"] == "failed"]
    for result in failed[:10]:
        print(f"failed    nucleus {result['nucleus_id']}: {result['error']}")
    if len(failed) > 10:
        print(f"failed    and {len(failed) - 10} more; each cell's file holds its error")
    # Total length at v117 against v1926, one line per group. The other metrics are in summary.json.
    for group in tables["summary.json"]["groups"]:
        if group["metric"] == "total_length" and group["n_cells"] > 0:
            print(
                f"length    {group['strategy']}: {group['n_cells']} cells, median {group['median']:+.1f}% "
                f"(quartiles {group['q1']:+.1f}% to {group['q3']:+.1f}%)"
            )
    tiers = tables["tiers.json"]
    for name, tier in tiers.items():
        print("\n".join(tier_lines(name, tier)))
    print(f"wrote     {out_dir / 'cells'} ({len(results)} files)")
    print("wrote     " + ", ".join(str(path) for path in written))
    print(f"wrote     {out_dir / 'skeletons'} (both releases of {len(sample)} cells, for the viewer)")
    return 0 if not failed and all(tier["passed"] for tier in tiers.values()) else 1


def main(argv: Sequence[str] | None = None) -> int:
    """The `dendrometer` command. Returns the exit code: 0 when every tier passes, 1 when one fails."""
    parser = argparse.ArgumentParser(prog="dendrometer", description="Measure neuron morphology from SWC files.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="rebuild results/ from the snapshot and the reference tables")
    run.add_argument("--snapshot", type=Path, default=SNAPSHOT_DIR, help="folder holding swc/ and measurements/")
    run.add_argument("--reference", type=Path, default=REFERENCE_DIR, help="folder holding the lab's tables")
    run.add_argument("--out", type=Path, default=RESULTS_DIR, help="folder to write the results to")
    microns = commands.add_parser("microns", help="rebuild results/microns/ from the MICrONS skeleton cache")
    microns.add_argument("--cache", type=Path, default=MICRONS_DIR, help="folder holding cohort.csv and skeletons/")
    microns.add_argument("--out", type=Path, default=MICRONS_RESULTS_DIR, help="folder to write the results to")
    args = parser.parse_args(argv)

    if args.command == "microns":
        if not (args.cache / "cohort.csv").exists() or not (args.cache / "skeletons").is_dir():
            parser.error(f"no MICrONS cache in {args.cache}; run scripts/fetch_microns.py first")
        return run_microns(args.cache, args.out)

    if not (args.snapshot / "swc").is_dir():
        parser.error(f"no snapshot in {args.snapshot}; run scripts/fetch_snapshot.py first")
    if not (args.reference / LAB_TABLE).exists():
        parser.error(f"no reference tables in {args.reference}; run scripts/fetch_snapshot.py first")

    results = build_results(args.snapshot, args.reference)
    written = write_results(results, args.out)

    tier4 = results["tier4.json"]
    tiers = {
        "Tier 2": results["tier2.json"]["passed"],
        "Tier 4a": tier4["tier4a"]["passed"],
        "Tier 4b": tier4["tier4b"]["passed"],
    }
    print(f"neurons   {len(results['neurons.json'])} measured, {len(results['issues.json'])} with issues")
    for tier, passed in tiers.items():
        print(f"{tier:9s} {'passed' if passed else 'FAILED'}")
    print("wrote     " + ", ".join(str(path) for path in written))
    return 0 if all(tiers.values()) else 1