"""The HTTP API (SPEC §7, SPEC_V2 §8).

Serves what `dendrometer run` wrote to results/, plus the snapshot's SWC files, and what
`dendrometer microns` wrote to results/microns/ when that folder is there.
"""

import json
import os
from pathlib import Path
from typing import Any, Literal
from dataclasses import asdict
from enum import IntEnum
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from dendrometer.compare import carry_labels, matched_points
from dendrometer.schema import Morphology
from dendrometer.sholl import sholl_profile
from dendrometer.swc import load_swc, neuron_id_of, parse_swc
from dendrometer.metrics import branch_orders, compute_metrics
from dendrometer.microns import cache_fetch
from dendrometer.skeleton import skeleton_to_morphology

RESULT_FILES = ("neurons.json", "issues.json", "tier2.json", "tier4.json")
MICRONS_FILES = ("cells.json", "summary.json", "tiers.json")
NO_MICRONS = "no MICrONS results here; run `uv run dendrometer microns` first"
MAX_UPLOAD_BYTES = 2_000_000  # about twenty times the largest file in the fixture set
MORPHOLOGIES_KEPT = 32  # converted cells kept in memory, so switching between two releases is not two conversions


class Neuron(BaseModel):
    neuron_id: str
    type: str | None                   # "D1" or "D2"
    subregion: str | None
    community: str | None
    in_cohort: bool
    total_length: float           # µm
    n_stems: int
    n_bifurcations: int
    n_tips: int
    n_branches: int
    max_branch_order: int
    max_path_distance: float      # µm
    max_euclidean_distance: float # µm


class Issue(BaseModel):
    code: str
    detail: str


class NeuronDetail(Neuron):
    issues: list[Issue]


class Validation(BaseModel):
    passed: bool                  # True only when every report below passed
    tier2: dict[str, Any]         # metrics against NeuroMorpho's measurements, with the lab's table reported
    tier4a: dict[str, Any]        # the statistics code against the paper's published values
    tier4b: dict[str, Any]        # the D1 vs. D2 analysis on our metrics against the same analysis on the lab's
    # Tiers 5 to 7 (SPEC_V2 §7) are left out of the answer when there are no MICrONS results.
    tier5: dict[str, Any] | None = None   # skeleton conversion
    tier6: dict[str, Any] | None = None   # metrics by compartment, and carried labels
    tier7: dict[str, Any] | None = None   # the comparison of the two releases


class NeuronPage(BaseModel):
    total: int                    # neurons matching the filters, across all pages
    limit: int
    offset: int
    neurons: list[Neuron]


class MorphologyResponse(BaseModel):
    neuron_id: str
    x: list[float]                # µm, one entry per point; point 0 is the soma root
    y: list[float]
    z: list[float]
    radius: list[float]           # µm
    type: list[int]                    # SWC type code: 1 soma, 3 dendrite
    parent: list[int]                  # position of each point's parent in these lists; -1 for the root
    branch_order: list[int]            # 0 on a stem, one more past each bifurcation; 0 for soma points


class ShollResponse(BaseModel):
    neuron_id: str
    step_um: float
    radii: list[float]            # µm: step, 2·step, …
    crossings: list[int]               # dendrite segments crossing the sphere of each radius


# --- MICrONS: the same cell at two releases (SPEC_V2 §8) ---

DendriteStrategy = Literal["dendrite_extended", "dendrite_clean"]
AxonStrategy = Literal["axon_partially_extended", "axon_fully_extended", "axon_interareal", "none"]


class MetricValues(BaseModel):
    total_length: float           # µm
    n_stems: int
    n_bifurcations: int
    n_tips: int
    n_branches: int
    max_branch_order: int
    max_path_distance: float      # µm
    max_euclidean_distance: float # µm


class MetricDifferences(BaseModel):
    """(v117 − v1926) / v1926 × 100 for each metric. None where the v1926 value is zero and the v117 value is not."""
    total_length: float | None
    n_stems: float | None
    n_bifurcations: float | None
    n_tips: float | None
    n_branches: float | None
    max_branch_order: float | None
    max_path_distance: float | None
    max_euclidean_distance: float | None


class MicronsCell(BaseModel):
    nucleus_id: int
    status: Literal["ok", "not_measured", "failed"]
    root_id_v117: str             # root ids are strings: they have 18 digits, more than a JavaScript number holds
    root_id_v1926: str
    same_id: bool
    strategy_dendrite: str
    strategy_axon: str
    has_morphology: bool          # True when both of the cell's skeletons are here, so /morphology can answer
    # The rest is there only for a measured cell (status "ok").
    points: dict[str, int] | None = None                         # by release: "v117", "v1926"
    metrics: dict[str, dict[str, MetricValues]] | None = None    # by release, then "dendrite" or "axon"
    differences: dict[str, MetricDifferences] | None = None      # by "dendrite" or "axon"


class LengthByCompartment(BaseModel):
    total: float                  # µm
    dendrite: float
    axon: float


class LengthChange(BaseModel):
    net: float                    # µm: total length at v1926 minus at v117
    added_minus_removed: float
    gap: float                    # added_minus_removed minus net


class MicronsCellDetail(MicronsCell):
    added_um: LengthByCompartment | None = None
    removed_um: LengthByCompartment | None = None
    length_change_um: LengthChange | None = None
    issues: dict[str, list[Issue]] | None = None   # by release
    reason: str | None = None     # why a cell was not measured
    error: str | None = None      # what went wrong for a failed cell


class MicronsCellPage(BaseModel):
    total: int                    # cells matching the filters, across all pages
    limit: int
    offset: int
    cells: list[MicronsCell]


class GroupSummary(BaseModel):
    compartment: str
    strategy: str
    metric: str
    n_cells: int
    n_undefined: int
    median: float | None          # percent, like q1 and q3
    q1: float | None
    q3: float | None
    share_zero: float | None      # 0 to 1
    share_beyond_5: float | None


class MicronsSummary(BaseModel):
    cells: dict[str, int]                         # cohort, measured, not_measured, failed
    axon_left_out: dict[str, int]                 # strategy_none, no_axon_at_v1926
    length_change_um: dict[str, float | None]     # added_median, removed_median, gap_median_size
    groups: list[GroupSummary]


class Release(IntEnum):
    """The two public releases compared. A query string is text, and an enum of whole numbers turns "117" into 117."""
    FIRST = 117
    REFERENCE = 1926


class MicronsMorphology(BaseModel):
    nucleus_id: int
    version: Literal[117, 1926]
    root_id: str
    x: list[float]                # µm, one entry per point, in the dataset's frame so the two releases line up
    y: list[float]
    z: list[float]
    type: list[int]               # 1 soma, 2 axon, 3 dendrite; at v117 these are v1926's codes carried over
    parent: list[int]             # position of each point's parent in these lists; -1 for the soma, which is point 0
    matched: list[bool]           # True where the other release has a point within 0.5 µm; False is removed at v117, added at v1926


def create_app(
    results_dir: Path | None = None, swc_dir: Path | None = None, viewer_dir: Path | None = None,
) -> FastAPI:
    """Build the app.

    The data folders default to DENDROMETER_RESULTS and DENDROMETER_SWC, then to the repo's own.
    The built viewer is served only when viewer_dir or DENDROMETER_VIEWER names it, as the image does.
    """
    results_dir = Path(results_dir or os.environ.get("DENDROMETER_RESULTS", "results"))
    swc_dir = Path(swc_dir or os.environ.get("DENDROMETER_SWC", "data/snapshot/swc"))
    missing = [name for name in RESULT_FILES if not (results_dir / name).exists()]
    if missing:
        raise RuntimeError(f"{results_dir} is missing {', '.join(missing)}; run `uv run dendrometer run` first")

    viewer_dir = viewer_dir or os.environ.get("DENDROMETER_VIEWER") or None
    if viewer_dir is not None and not (Path(viewer_dir) / "index.html").exists():
        raise RuntimeError(f"{viewer_dir} has no index.html; run `npm run build` in viewer/ first")

    def read(name: str) -> Any:
        return json.loads((results_dir / name).read_text(encoding="utf-8"))

    # Read once at startup. Every request is then a lookup in memory.
    neurons = read("neurons.json")
    issues = read("issues.json")
    tier2 = read("tier2.json")
    tier4 = read("tier4.json")

    by_id = {record["neuron_id"]: record for record in neurons}

    # MICrONS results are optional: a clone that has only run `dendrometer run` still serves v1.
    microns_dir = results_dir / "microns"
    microns = None
    cell_by_nucleus: dict[int, dict[str, Any]] = {}
    if microns_dir.is_dir():
        missing = [name for name in MICRONS_FILES if not (microns_dir / name).exists()]
        if missing:
            raise RuntimeError(f"{microns_dir} is missing {', '.join(missing)}; run `uv run dendrometer microns` again")
        microns = {name: json.loads((microns_dir / name).read_text(encoding="utf-8")) for name in MICRONS_FILES}
        cell_by_nucleus = {cell["nucleus_id"]: cell for cell in microns["cells.json"]}
        # The image holds skeletons for a sample of cells only (SPEC_V2 §8). A cell can be drawn when both of its are here.
        skeleton_dir = microns_dir / "skeletons"
        here = {path.stem for path in skeleton_dir.glob("*.npz")}
        for cell in microns["cells.json"]:
            cell["has_morphology"] = cell["root_id_v117"] in here and cell["root_id_v1926"] in here
        fetch_skeleton = cache_fetch(skeleton_dir)

    # Every SWC file by neuron id. Requests look files up here and never build a path from their input.
    swc_files = {neuron_id_of(path): path for path in swc_dir.glob("*.swc")}

    app = FastAPI(title="Dendrometer", description="Neuron morphology metrics from SWC reconstructions.")
    # Compress any answer over 1 kB for browsers that accept it. The viewer's script shrinks to about a third.
    app.add_middleware(GZipMiddleware, minimum_size=1000)


    @app.get("/health")
    def health() -> dict[str, str | int]:
        return {"status": "ok", "neurons": len(neurons)}

    @app.get("/neurons", response_model=NeuronPage)
    def list_neurons(
        neuron_type: Literal["D1", "D2"] | None = Query(None, alias="type"),
        subregion: str | None = None,
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        matching = [
            record for record in neurons
            if (neuron_type is None or record["type"] == neuron_type)
            and (subregion is None or record["subregion"] == subregion)
        ]
        return {"total": len(matching), "limit": limit, "offset": offset, "neurons": matching[offset:offset + limit]}

    @app.get("/neurons/{neuron_id}", response_model=NeuronDetail)
    def get_neuron(neuron_id: str):
        if neuron_id not in by_id:
            raise HTTPException(status_code=404, detail=f"no neuron named {neuron_id}")
        return by_id[neuron_id] | {"issues": issues.get(neuron_id, [])}


    def load_morphology(neuron_id: str) -> Morphology:
        """The neuron's points, read from its SWC file. Answers 404 if the neuron or its file is unknown."""
        if neuron_id not in by_id:
            raise HTTPException(status_code=404, detail=f"no neuron named {neuron_id}")
        if neuron_id not in swc_files:
            raise HTTPException(status_code=404, detail=f"no SWC file for {neuron_id}")
        morphology = load_swc(swc_files[neuron_id]).morphology
        if morphology is None:
            raise HTTPException(status_code=404, detail=f"the SWC file for {neuron_id} is unusable")
        return morphology

    @app.get("/neurons/{neuron_id}/morphology", response_model=MorphologyResponse)
    def get_morphology(neuron_id: str):
        m = load_morphology(neuron_id)
        return {
            "neuron_id": neuron_id,
            "x": m.xyz[:, 0].tolist(),
            "y": m.xyz[:, 1].tolist(),
            "z": m.xyz[:, 2].tolist(),
            "radius": m.radius.tolist(),
            "type": m.types.tolist(),
            "parent": m.parent_index.tolist(),
            "branch_order": branch_orders(m).tolist(),
        }

    @app.get("/neurons/{neuron_id}/sholl", response_model=ShollResponse)
    def get_sholl(neuron_id: str, step: float = Query(10.0, ge=1.0, le=1000.0)):
        profile = sholl_profile(load_morphology(neuron_id), step)
        return {
            "neuron_id": neuron_id,
            "step_um": profile.step_um,
            "radii": profile.radii.tolist(),
            "crossings": profile.crossings.tolist(),
        }

    # exclude_none drops tier5 to tier7 from the answer when they are None. Values inside a report are untouched.
    @app.get("/validation", response_model=Validation, response_model_exclude_none=True)
    def validation():
        reports = {"tier2": tier2, "tier4a": tier4["tier4a"], "tier4b": tier4["tier4b"]}
        if microns is not None:
            reports |= microns["tiers.json"]  # tier5, tier6, tier7
        return {"passed": all(report["passed"] for report in reports.values())} | reports

    def microns_results() -> dict[str, Any]:
        """The MICrONS results, or 404 where `dendrometer microns` has not been run."""
        if microns is None:
            raise HTTPException(status_code=404, detail=NO_MICRONS)
        return microns

    @app.get("/microns/cells", response_model=MicronsCellPage)
    def list_cells(
        strategy_dendrite: DendriteStrategy | None = None,
        strategy_axon: AxonStrategy | None = None,
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
        has_morphology: bool | None = None,
    ):
        matching = [
            cell for cell in microns_results()["cells.json"]
            if (strategy_dendrite is None or cell["strategy_dendrite"] == strategy_dendrite)
            and (strategy_axon is None or cell["strategy_axon"] == strategy_axon)
            and (has_morphology is None or cell["has_morphology"] == has_morphology)
        ]
        return {"total": len(matching), "limit": limit, "offset": offset, "cells": matching[offset:offset + limit]}

    @app.get("/microns/cells/{nucleus_id}", response_model=MicronsCellDetail)
    def get_cell(nucleus_id: int):
        microns_results()  # 404 first where there are no results at all
        if nucleus_id not in cell_by_nucleus:
            raise HTTPException(status_code=404, detail=f"no cell with nucleus id {nucleus_id}")
        return cell_by_nucleus[nucleus_id]

    @lru_cache(maxsize=MORPHOLOGIES_KEPT)
    def both_releases(nucleus_id: int) -> dict[int, dict[str, Any]]:
        """One cell converted at both releases, as the two answers /morphology can give for it."""
        cell = cell_by_nucleus[nucleus_id]
        old, _ = skeleton_to_morphology(fetch_skeleton(cell["root_id_v117"]), cell["root_id_v117"])
        new, _ = skeleton_to_morphology(fetch_skeleton(cell["root_id_v1926"]), cell["root_id_v1926"])

        def answer(version: int, m: Morphology, other: Morphology) -> dict[str, Any]:
            xyz = m.xyz.round(3)  # to the nanometre, which is as fine as the skeletons are and keeps the answer small
            return {
                "nucleus_id": nucleus_id, "version": version, "root_id": m.neuron_id,
                "x": xyz[:, 0].tolist(), "y": xyz[:, 1].tolist(), "z": xyz[:, 2].tolist(),
                "type": m.types.tolist(), "parent": m.parent_index.tolist(),
                "matched": matched_points(m, other).tolist(),
            }  # fmt: skip

        # v117 is drawn with v1926's codes carried over, as it is measured (SPEC_V2 §5).
        return {117: answer(117, carry_labels(old, new), new), 1926: answer(1926, new, old)}

    @app.get("/microns/cells/{nucleus_id}/morphology", response_model=MicronsMorphology)
    def get_cell_morphology(nucleus_id: int, version: Release):
        microns_results()
        if nucleus_id not in cell_by_nucleus:
            raise HTTPException(status_code=404, detail=f"no cell with nucleus id {nucleus_id}")
        if not cell_by_nucleus[nucleus_id]["has_morphology"]:
            raise HTTPException(status_code=404, detail=f"the skeletons of nucleus {nucleus_id} are not in this image")
        return both_releases(nucleus_id)[version.value]

    @app.get("/microns/summary", response_model=MicronsSummary)
    def microns_summary():
        return microns_results()["summary.json"]

    @app.post("/analyze", response_model=NeuronDetail)
    def analyze(file: UploadFile):
        """Measure an uploaded SWC file. Nothing is stored."""
        # 1. Read at most one byte past the limit, so an oversized upload is never held in full.
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=f"the file is larger than {MAX_UPLOAD_BYTES} bytes")

        # 2. SWC is plain text.
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=422, detail={"message": "the file is not text", "issues": []}) from None

        # 3. The same loader the snapshot goes through. A fatal issue means there is nothing to measure.
        neuron_id = neuron_id_of(Path(file.filename or "upload.swc"))
        morphology, found = parse_swc(text, neuron_id)
        found = [{"code": issue.code, "detail": issue.detail} for issue in found]
        if morphology is None:
            raise HTTPException(status_code=422, detail={"message": "the file can't be measured", "issues": found})

        return {
            "neuron_id": neuron_id, "type": None, "subregion": None, "community": None, "in_cohort": False,
            **asdict(compute_metrics(morphology)),
            "issues": found,
        }

    # Mounted last: every route above is matched first, and the viewer's files answer whatever is left.
    if viewer_dir is not None:
        app.mount("/", StaticFiles(directory=viewer_dir, html=True), name="viewer")

    return app