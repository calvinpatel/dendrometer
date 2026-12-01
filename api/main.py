"""The HTTP API (SPEC §7). Serves what `dendrometer run` wrote to results/, plus the snapshot's SWC files."""

import json
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel


class Neuron(BaseModel):
    neuron_id: str
    type: str | None              # "D1" or "D2"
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


class NeuronPage(BaseModel):
    total: int                    # neurons matching the filters, across all pages
    limit: int
    offset: int
    neurons: list[Neuron]


def create_app(results_dir: Path | None = None, swc_dir: Path | None = None) -> FastAPI:
    """Build the app. The folders default to DENDROMETER_RESULTS and DENDROMETER_SWC, then to the repo's own."""
    results_dir = Path(results_dir or os.environ.get("DENDROMETER_RESULTS", "results"))
    swc_dir = Path(swc_dir or os.environ.get("DENDROMETER_SWC", "data/snapshot/swc"))
    if not (results_dir / "neurons.json").exists():
        raise RuntimeError(f"no results in {results_dir}; run `uv run dendrometer run` first")

    # Read once at startup. Every request is then a lookup in memory.
    neurons = json.loads((results_dir / "neurons.json").read_text(encoding="utf-8"))
    issues = json.loads((results_dir / "issues.json").read_text(encoding="utf-8"))
    by_id = {record["neuron_id"]: record for record in neurons}

    app = FastAPI(title="Dendrometer", description="Neuron morphology metrics from SWC reconstructions.")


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

    return app