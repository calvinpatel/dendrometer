"""Fetch the Dendrometer snapshot from NeuroMorpho.Org (SPEC §3.2).

So far this does the first part only: list the Yang_XW archive and check that
it holds every neuron in the lab's table.
"""

import json
import sys
import time
from pathlib import Path

import httpx

from dendrometer.reference import cohort, load_lab_table, neuromorpho_name, SNAPSHOT_EXCLUDED

ROOT = Path(__file__).parent.parent
REFERENCE_DIR = ROOT / "data" / "reference"
SNAPSHOT_DIR = ROOT / "data" / "snapshot"
LISTING = SNAPSHOT_DIR / "archive_listing.json"

API = "https://neuromorpho.org/api"
ARCHIVE = "Yang_XW"
USER_AGENT = "Dendrometer/0.1 (neuron morphology toolkit; contact: calvin@calvinpatel.dev)"
PAGE_SIZE = 500
DELAY_SECONDS = 1.0


def list_archive(client: httpx.Client) -> list[dict]:
    """Every neuron record in the archive, fetched one page at a time."""
    neurons = []
    page = 0
    while True:
        response = client.get(
            f"{API}/neuron/select",
            params={"q": f"archive:{ARCHIVE}", "size": PAGE_SIZE, "page": page},
        )
        response.raise_for_status()
        body = response.json()
        neurons.extend(body["_embedded"]["neuronResources"])
        total_pages = body["page"]["totalPages"]
        print(f"page {page + 1} of {total_pages}: {len(neurons)} neurons so far")
        page += 1
        if page >= total_pages:
            return neurons
        time.sleep(DELAY_SECONDS)


def load_listing() -> list[dict]:
    """The archive listing, from disk if it was already fetched."""
    if LISTING.exists():
        print(f"using the saved listing at {LISTING.relative_to(ROOT)}")
        return json.loads(LISTING.read_text())
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60) as client:
        neurons = list_archive(client)
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    LISTING.write_text(json.dumps(neurons))
    return neurons


def main() -> int:
    in_archive = {neuron["neuron_name"] for neuron in load_listing()}

    lab = load_lab_table(REFERENCE_DIR)
    cohort_ids = set(cohort(lab)["file_path"])
    expected = [i for i in lab["file_path"] if i not in SNAPSHOT_EXCLUDED]
    missing = [i for i in expected if neuromorpho_name(i) not in in_archive]
    missing_in_cohort = [i for i in missing if i in cohort_ids]

    print(f"\narchive holds {len(in_archive)} neurons")
    print(f"left out on purpose: {len(SNAPSHOT_EXCLUDED)}")
    print(f"lab neurons found: {len(expected) - len(missing)} of {len(expected)}")
    print(f"missing: {len(missing)}, of which {len(missing_in_cohort)} are in the cohort")
    for lab_id in missing:
        print("  ", lab_id, "(cohort)" if lab_id in cohort_ids else "")

    return 1 if missing_in_cohort else 0


if __name__ == "__main__":
    sys.exit(main())