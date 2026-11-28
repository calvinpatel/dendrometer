"""Fetch the Dendrometer snapshot from NeuroMorpho.Org (SPEC §3.2).

For every lab neuron the snapshot holds, this downloads the standardized SWC
file and NeuroMorpho's measurements of it. Files already on disk are skipped,
so an interrupted run can simply be started again.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

from dendrometer.reference import (
    SNAPSHOT_EXCLUDED,
    cohort,
    load_lab_table,
    neuromorpho_name,
)

ROOT = Path(__file__).parent.parent
REFERENCE_DIR = ROOT / "data" / "reference"
SNAPSHOT_DIR = ROOT / "data" / "snapshot"
LISTING = SNAPSHOT_DIR / "archive_listing.json"
SWC_DIR = SNAPSHOT_DIR / "swc"
MEASUREMENTS_DIR = SNAPSHOT_DIR / "measurements"

API = "https://neuromorpho.org/api"
FILES = "https://neuromorpho.org/dableFiles/yang_xw/CNG%20version"
ARCHIVE = "Yang_XW"
USER_AGENT = "Dendrometer/0.1 (neuron morphology toolkit; contact: calvin@calvinpatel.dev)"
PAGE_SIZE = 500
DELAY_SECONDS = 1.0
MAX_TRIES = 3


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


def check_archive() -> tuple[list[str], bool]:
    """The NeuroMorpho names to fetch, and whether a cohort neuron is missing."""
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

    names = [neuromorpho_name(i) for i in expected if i not in missing]
    return names, bool(missing_in_cohort)


def get(client: httpx.Client, url: str) -> bytes:
    """One request, after a pause. Retries a failure, and stops the run if NeuroMorpho refuses us."""
    for attempt in range(1, MAX_TRIES + 1):
        time.sleep(DELAY_SECONDS)
        try:
            response = client.get(url)
        except httpx.TransportError as error:
            problem = repr(error)
        else:
            if response.status_code in (403, 429):
                sys.exit(
                    f"NeuroMorpho refused the request (HTTP {response.status_code}). "
                    "Stopping. Wait a while before running this again."
                )
            if response.status_code == 200:
                return response.content
            problem = f"HTTP {response.status_code}"
        print(f"  attempt {attempt} of {MAX_TRIES} failed for {url}: {problem}")
        time.sleep(10 * attempt)
    raise RuntimeError(f"gave up on {url}: {problem}")


def looks_like_swc(content: bytes) -> bool:
    """True if the first data row has the seven SWC columns."""
    for line in content.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return len(line.split()) == 7
    return False


def save(path: Path, content: bytes) -> None:
    """Write the file whole or not at all, so an interrupted run leaves no half files."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(content)
    part.replace(path)


def fetch_neuron(client: httpx.Client, name: str) -> None:
    """Download one neuron's SWC file and measurements, skipping what is already on disk."""
    swc = SWC_DIR / f"{name}.CNG.swc"
    if not swc.exists():
        content = get(client, f"{FILES}/{name}.CNG.swc")
        if not looks_like_swc(content):
            raise RuntimeError(f"{name}: the download is not an SWC file")
        save(swc, content)

    measurements = MEASUREMENTS_DIR / f"{name}.json"
    if not measurements.exists():
        content = get(client, f"{API}/morphometry/name/{name}")
        if "length" not in json.loads(content):
            raise RuntimeError(f"{name}: the measurements have no length field")
        save(measurements, content)


def fetch_snapshot(names: list[str]) -> list[str]:
    """Download what is missing for each neuron. Returns the names that failed."""
    SWC_DIR.mkdir(parents=True, exist_ok=True)
    MEASUREMENTS_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60) as client:
        for number, name in enumerate(names, start=1):
            try:
                fetch_neuron(client, name)
            except (RuntimeError, ValueError) as error:
                print(f"  {error}")
                failed.append(name)
            if number % 50 == 0 or number == len(names):
                print(f"{number} of {len(names)} neurons done")
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch the Dendrometer snapshot.")
    parser.add_argument("--limit", type=int, help="fetch only the first N neurons, for a trial run")
    args = parser.parse_args()

    names, cohort_neuron_missing = check_archive()
    if cohort_neuron_missing:
        print("\na cohort neuron is missing from NeuroMorpho; nothing was fetched")
        return 1

    names = names[: args.limit]
    print(f"\nfetching {len(names)} neurons into {SNAPSHOT_DIR.relative_to(ROOT)}")
    failed = fetch_snapshot(names)

    print(f"\nfailed: {len(failed)}")
    for name in failed:
        print("  ", name)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())