"""`dendrometer run`: rebuild everything in results/ from the snapshot and the reference tables (SPEC §7)."""

import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from dendrometer.analysis import compare_groups
from dendrometer.metrics import compute_all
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


def main(argv: Sequence[str] | None = None) -> int:
    """The `dendrometer` command. Returns the exit code: 0 when every tier passes, 1 when one fails."""
    parser = argparse.ArgumentParser(prog="dendrometer", description="Measure neuron morphology from SWC files.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="rebuild results/ from the snapshot and the reference tables")
    run.add_argument("--snapshot", type=Path, default=SNAPSHOT_DIR, help="folder holding swc/ and measurements/")
    run.add_argument("--reference", type=Path, default=REFERENCE_DIR, help="folder holding the lab's tables")
    run.add_argument("--out", type=Path, default=RESULTS_DIR, help="folder to write the results to")
    args = parser.parse_args(argv)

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