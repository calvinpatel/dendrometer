"""The lab's reference tables and the analysis cohort (SPEC §3.4)."""

from pathlib import Path

import pandas as pd
import re
from typing import NamedTuple, Any
import json
import statistics

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from dendrometer.analysis import GROUP_COLUMNS, OVERALL, TYPE_COLUMN
from dendrometer.schema import Comparison, Metrics

LAB_TABLE = "morpho_2466CPneurons_with_community.csv"
DEPTH_TABLE = "2466CPneurons_with_standardized_z.csv"
CP_SUBREGIONS = ("CPr", "CPi", "CPc")
MIN_STANDARDIZED_Z = 0.3

WORKBOOK = "41593_2025_2085_MOESM13_ESM.xlsx"
LINKS_SHEET = "reconstruction_repository_links"

# Lab neurons the snapshot leaves out, with the reason (SPEC §3.2).
SNAPSHOT_EXCLUDED = {
    "1192_TME07-1_30x_Str_06B_xyz-5091-4511-103":
        "NeuroMorpho holds it as two reconstructions (_a and _b); neither matches the lab's row",
}

NEUROMORPHO_FIELDS = {
    "total_length": "length",
    "n_stems": "n_stems",
    "n_bifurcations": "n_bifs",
    "n_branches": "n_branch",
    "max_branch_order": "branch_Order",
    "max_path_distance": "pathDistance",
    "max_euclidean_distance": "eucDistance",
}
LAB_COLUMNS = {
    "total_length": "Length",
    "n_stems": "N_stems",
    "n_bifurcations": "N_bifs",
    "n_tips": "N_tips",
    "n_branches": "N_branch",
    "max_branch_order": "Branch_Order",
    "max_path_distance": "Max_PathDistance",
    "max_euclidean_distance": "Max_EucDistance",
}
LENGTH_METRICS = ("total_length", "max_path_distance", "max_euclidean_distance")
RELATIVE_TOLERANCE = 1e-4  # 0.01%

# The 31 features the paper compares between D1 and D2, in the lab table's column order.
LAB_FEATURES = (
    "Bif_ampl_local", "Bif_ampl_remote", "Branch_Order", "Depth", "Sum_EucDistance", "Max_EucDistance",
    "Fractal_Dim", "Height", "Length", "N_bifs", "N_branch", "N_stems", "N_tips", "Partition_asymmetry",
    "Sum_PathDistance", "Max_PathDistance", "Width", "Terminal_degree", "Bif_tilt_local", "Bif_tilt_remote",
    "Bif_torque_local", "Bif_torque_remote", "ABEL_All", "BAPL_All", "ABEL_Internal", "BAPL_Internal",
    "ABEL_Terminal", "BAPL_Terminal", "Balancing_Factor", "Centripetal_Bias", "Convexity",
)


def load_lab_table(reference_dir: Path) -> pd.DataFrame:
    """The lab's table with standardized_z joined on: one row per neuron."""
    lab = pd.read_csv(reference_dir / LAB_TABLE, encoding="utf-8-sig")
    depth = pd.read_csv(reference_dir / DEPTH_TABLE, encoding="utf-8-sig")
    return pd.merge(lab, depth, on="file_path", validate="one_to_one")

def cohort(lab: pd.DataFrame) -> pd.DataFrame:
    """CP neurons with surface neurons removed."""
    in_cp = lab["Striatal.Subregion"].isin(CP_SUBREGIONS)
    not_surface = lab["standardized_z"] >= MIN_STANDARDIZED_Z
    return lab[in_cp & not_surface]


class NeuronKey(NamedTuple):
    index: int
    brain: str
    section: str
    x: int
    y: int
    z: int


_NEURON_ID = re.compile(
    r"(\d+)_"                # index
    r"(?:TME)?(\d+-\d+)_"    # brain, with or without the TME prefix
    r"\d+x_"                 # magnification (30x), not kept
    r"(?:Str_)?"             # Str_, if present
    r"([^_]+)_"              # section
    r"(?:xyz-(\d+)-(\d+)-(\d+)|x(\d+)_y(\d+)_z(\d+))"  # coordinates, either form
)

def parse_neuron_id(text: str) -> NeuronKey:
    """Read a neuron ID in the lab, NeuroMorpho or BIL form. Raises ValueError if it is none of them."""
    name = text.rsplit("/", 1)[-1].removesuffix(".swc").removesuffix(".CNG")
    match = _NEURON_ID.fullmatch(name)
    if match is None:
        raise ValueError(f"not a neuron ID: {text!r}")
    index, brain, section, *coords = match.groups()
    x, y, z = (int(c) for c in coords if c is not None)
    return NeuronKey(int(index), "TME" + brain, section, x, y, z)


def load_reconstruction_links(reference_dir: Path) -> pd.DataFrame:
    """The paper's list of P56 reconstructions and where each one is deposited."""
    links = pd.read_excel(reference_dir / WORKBOOK, sheet_name=LINKS_SHEET)
    return links[links["Age"] == "P56"]


def neuromorpho_name(lab_id: str) -> str:
    """The lab's ID as NeuroMorpho.Org writes it: TME and _Str removed."""
    return lab_id.replace("_TME", "_", 1).replace("_Str_", "_", 1)


def mismatches(
    metrics: Metrics, reference: Mapping[str, Any], names: Mapping[str, str]
) -> dict[str, tuple[float, float]]:
    """Metrics that disagree with a reference, as {metric: (ours, theirs)}. Empty means all match.

    `names` maps our metric names to the reference's names. Counts must match
    exactly; lengths and distances must agree within 0.01%.
    """
    computed = asdict(metrics)
    found = {}
    for metric, their_name in names.items():
        ours = computed[metric]
        theirs = float(reference[their_name])
        if metric in LENGTH_METRICS:
            matches = abs(ours - theirs) <= RELATIVE_TOLERANCE * abs(theirs)
        else:
            matches = ours == theirs
        if not matches:
            found[metric] = (ours, theirs)
    return found


COUNT_METRICS = tuple(metric for metric in LAB_COLUMNS if metric not in LENGTH_METRICS)
PASS_RATE = 0.99


def load_measurements(folder: Path) -> dict[str, dict[str, Any]]:
    """NeuroMorpho's measurements by neuron name, from a folder with one JSON file per neuron."""
    return {path.stem: json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))}


def tier2_report(
    metrics: Mapping[str, Metrics], neuromorpho: Mapping[str, Mapping[str, Any]], lab: pd.DataFrame
) -> dict[str, Any]:
    """Compare computed metrics with both references (SPEC §5, Tier 2).

    NeuroMorpho's measurements are judged. The lab's table is reported only,
    for the neurons it has a row for.
    """
    lab_rows = {parse_neuron_id(row["file_path"]): row for row in lab.to_dict("records")}

    failures = {metric: 0 for metric in NEUROMORPHO_FIELDS}
    listed = []
    lab_neurons = 0
    count_matches = {metric: 0 for metric in COUNT_METRICS}
    length_gaps: dict[str, list[float]] = {metric: [] for metric in LENGTH_METRICS}

    for neuron_id, ours in metrics.items():
        # Judged: NeuroMorpho.
        for metric, (our_value, their_value) in mismatches(ours, neuromorpho[neuron_id], NEUROMORPHO_FIELDS).items():
            failures[metric] += 1
            listed.append({"neuron_id": neuron_id, "metric": metric, "ours": our_value, "theirs": their_value})

        # Reported: the lab's table.
        row = lab_rows.get(parse_neuron_id(neuron_id))
        if row is None:
            continue
        lab_neurons += 1
        for metric in COUNT_METRICS:
            if getattr(ours, metric) == row[LAB_COLUMNS[metric]]:
                count_matches[metric] += 1
        for metric in LENGTH_METRICS:
            theirs = float(row[LAB_COLUMNS[metric]])
            length_gaps[metric].append(abs(getattr(ours, metric) - theirs) / theirs)

    pass_rate = {metric: 1 - failed / len(metrics) for metric, failed in failures.items()}
    lab_report: dict[str, Any] = {"neurons": lab_neurons}
    if lab_neurons:
        lab_report["count_match_rate"] = {metric: matched / lab_neurons for metric, matched in count_matches.items()}
        lab_report["length_difference"] = {
            metric: {"median": statistics.median(gaps), "largest": max(gaps)} for metric, gaps in length_gaps.items()
        }

    return {
        "neurons": len(metrics),
        "passed": all(rate >= PASS_RATE for rate in pass_rate.values()),
        "neuromorpho": {"pass_rate": pass_rate, "mismatches": listed},
        "lab": lab_report,
    }


FIG3_WORKBOOK = "41593_2025_2085_MOESM4_ESM.xlsx"
FIG3F_SHEET = "Fig.3f"
# The workbook's name for each published number, and the Comparison field it is checked against.
PUBLISHED_FIELDS = {"statistic": "f_statistic", "p": "p_value", "p.adjusted": "p_adjusted"}


def load_published_statistics(reference_dir: Path) -> dict[str, dict[str, dict[str, float]]]:
    """The paper's Fig. 3f source data as {group: {feature: {field: value}}}.

    Groups are named as compare_groups names them, and fields as Comparison names them.
    """
    sheet = pd.read_excel(reference_dir / FIG3_WORKBOOK, sheet_name=FIG3F_SHEET, index_col="Morphometric")
    published: dict[str, dict[str, dict[str, float]]] = {}
    for title, column in sheet.items():
        # A title reads "p.adjusted for Type_in_CPr", or "p.adjusted for Type" for the whole cohort.
        kind, _, name = title.partition(" for ")
        group = OVERALL if name == "Type" else name.removeprefix("Type_in_")
        for feature, value in column.items():
            published.setdefault(group, {}).setdefault(feature, {})[PUBLISHED_FIELDS[kind]] = float(value)
    return published


def same_to_three_figures(a: float, b: float) -> bool:
    """Whether two numbers agree once both are written to three significant figures."""
    return f"{a:.3g}" == f"{b:.3g}"


def tier4a_report(
    results: Mapping[str, Sequence[Comparison]], published: Mapping[str, Mapping[str, Mapping[str, float]]]
) -> dict[str, Any]:
    """Compare the D1 vs. D2 statistics with the paper's published values (SPEC §5, Tier 4a)."""
    checked = 0
    listed = []
    for group, features in published.items():
        ours = {comparison.feature: comparison for comparison in results[group]}
        for feature, values in features.items():
            for field, theirs in values.items():
                checked += 1
                mine = getattr(ours[feature], field)
                if not same_to_three_figures(mine, theirs):
                    listed.append({"group": group, "feature": feature, "value": field, "ours": mine, "published": theirs})
    return {"values": checked, "passed": checked > 0 and not listed, "mismatches": listed}


LABEL_COLUMNS = ("file_path", TYPE_COLUMN, *GROUP_COLUMNS)
# Tier 4b reports a change in significance for these metrics without failing (SPEC §5).
SIGNIFICANCE_MAY_DIFFER = ("max_branch_order",)


def cohort_metrics_table(metrics: Mapping[str, Metrics], lab_cohort: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """The cohort's labels with our metrics joined on, one row per neuron.

    Also returns the lab IDs of cohort neurons we have no metrics for, so none is dropped silently.
    """
    by_key = {parse_neuron_id(neuron_id): ours for neuron_id, ours in metrics.items()}
    rows = []
    not_joined = []
    for row in lab_cohort.to_dict("records"):
        ours = by_key.get(parse_neuron_id(row["file_path"]))
        if ours is None:
            not_joined.append(row["file_path"])
        else:
            rows.append({label: row[label] for label in LABEL_COLUMNS} | asdict(ours))
    return pd.DataFrame(rows, columns=[*LABEL_COLUMNS, *LAB_COLUMNS]), not_joined


def _summary(comparison: Comparison) -> dict[str, Any]:
    return {
        "percent_change": comparison.percent_change,
        "p_adjusted": comparison.p_adjusted,
        "significant": comparison.significant,
    }


def _agreement(on_lab: Sequence[Comparison], on_ours: Sequence[Comparison]) -> list[dict[str, Any]]:
    """One row per metric: the result on the lab's values, the result on ours, and whether they agree."""
    lab = {comparison.feature: comparison for comparison in on_lab}
    ours = {comparison.feature: comparison for comparison in on_ours}
    rows = []
    for metric, column in LAB_COLUMNS.items():
        theirs, mine = lab[column], ours[metric]
        rows.append({
            "metric": metric,
            "lab": _summary(theirs),
            "ours": _summary(mine),
            "same_direction": (theirs.percent_change > 0) == (mine.percent_change > 0),
            "same_significance": theirs.significant == mine.significant,
        })
    return rows


def tier4b_report(
    on_lab: Mapping[str, Sequence[Comparison]],
    on_ours: Mapping[str, Sequence[Comparison]],
    not_joined: Sequence[str] = (),
) -> dict[str, Any]:
    """Compare the analysis on our metrics with the same analysis on the lab's values (SPEC §5, Tier 4b).

    Judged on the overall group: every metric must point the same way and have the same
    significance, except that a change in significance for max_branch_order is only reported.
    Subregions and communities are reported, not judged.
    """
    overall = _agreement(on_lab[OVERALL], on_ours[OVERALL])
    passed = all(
        row["same_direction"] and (row["same_significance"] or row["metric"] in SIGNIFICANCE_MAY_DIFFER)
        for row in overall
    )
    groups = {
        group: [row["metric"] for row in _agreement(on_lab[group], on_ours[group]) if not row["same_significance"]]
        for group in on_ours
        if group != OVERALL
    }
    first = on_ours[OVERALL][0]
    return {
        "neurons": first.n_d1 + first.n_d2,
        "not_joined": list(not_joined),
        "passed": passed,
        "overall": overall,
        "significance_differs": groups,
    }


def neuron_records(metrics: Mapping[str, Metrics], lab: pd.DataFrame) -> list[dict[str, Any]]:
    """One JSON-ready record per measured neuron: its labels from the lab's table, then its metrics.

    A neuron the lab's table has no row for keeps its metrics and gets None for each label.
    """
    lab_rows = {parse_neuron_id(row["file_path"]): row for row in lab.to_dict("records")}
    in_cohort = set(cohort(lab)["file_path"])
    records = []
    for neuron_id, ours in metrics.items():
        row = lab_rows.get(parse_neuron_id(neuron_id), {})
        records.append({
            "neuron_id": neuron_id,
            "type": row.get(TYPE_COLUMN),
            "subregion": row.get("Striatal.Subregion"),
            "community": row.get("Striatal.Community"),
            "in_cohort": row.get("file_path") in in_cohort,
        } | asdict(ours))
    return records