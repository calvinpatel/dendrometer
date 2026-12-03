"""The HTTP API (SPEC §7). Serves what `dendrometer run` wrote to results/, plus the snapshot's SWC files."""

import json
import os
from pathlib import Path
from typing import Any, Literal
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from dendrometer.schema import Morphology
from dendrometer.sholl import sholl_profile
from dendrometer.swc import load_swc, neuron_id_of, parse_swc
from dendrometer.metrics import branch_orders, compute_metrics

RESULT_FILES = ("neurons.json", "issues.json", "tier2.json", "tier4.json")
MAX_UPLOAD_BYTES = 2_000_000  # about twenty times the largest file in the fixture set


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
    passed: bool                  # True only when all three reports below passed
    tier2: dict[str, Any]         # metrics against NeuroMorpho's measurements, with the lab's table reported
    tier4a: dict[str, Any]        # the statistics code against the paper's published values
    tier4b: dict[str, Any]        # the D1 vs. D2 analysis on our metrics against the same analysis on the lab's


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

    @app.get("/validation", response_model=Validation)
    def validation():
        tier4a, tier4b = tier4["tier4a"], tier4["tier4b"]
        return {
            "passed": tier2["passed"] and tier4a["passed"] and tier4b["passed"],
            "tier2": tier2,
            "tier4a": tier4a,
            "tier4b": tier4b,
        }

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