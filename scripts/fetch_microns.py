# /// script
# requires-python = ">=3.14"
# dependencies = ["caveclient==8.3.0", "cloud-volume==12.16.2"]
# ///
"""Build the MICrONS cohort table and skeleton cache (SPEC_V2 §3.3).

Run it with:   uv run scripts/fetch_microns.py
Not with:      uv run python scripts/fetch_microns.py

The first form reads the header above and runs in the script's own
environment, locked by scripts/fetch_microns.py.lock. The second uses the
project's environment, which has no caveclient.

This is the only file in the repo that imports caveclient, and it imports
nothing from dendrometer. cloud-volume is never imported here: caveclient
needs it to fetch a skeleton and does not install it itself.
"""

import csv
import hashlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from caveclient import CAVEclient

DATASTACK = "minnie65_public"
RELEASES = (117, 1926)
SKELETON_VERSION = 4

# Nucleus 588983 at v1926 (SPEC_V2 §7): release, root id, number of points.
REFERENCE = (1926, 864691135572530981, 7445)

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "microns"
PROOFREADING = "proofreading_status_and_strategy"
NUCLEUS = "nucleus_detection_v0"
SOURCE_TABLES = ((PROOFREADING, 1926), (NUCLEUS, 117), (NUCLEUS, 1926))

# What the cache keeps of a skeleton: each array's type and shape. `root` is added as one int64.
SKELETON_ARRAYS = {
    "vertices": ("float64", (-1, 3)),
    "edges": ("int64", (-1, 2)),
    "radius": ("float64", (-1,)),
    "compartment": ("int64", (-1,)),
}
WORKERS = 4
TIER5_CELLS = 20
MANIFEST_COLUMNS = ["path", "skeleton_version", "fetched", "sha256"]

# The count at each step of SPEC_V2 §3.2.
EXPECTED_COUNTS = {
    "proofread": 2345,
    "one_nucleus_v1926": 2261,
    "with_v117_root": 2261,
    "changed_id": 2193,
    "same_id": 68,
    "cohort": 2167,
    "cohort_changed_id": 2099,
    "cohort_same_id": 68,
}


def environment_report() -> str:
    """One line naming the interpreter and the packages this run used."""
    python = sys.version.split()[0]
    names = ("caveclient", "cloud-volume", "pandas", "numpy")
    packages = ", ".join(f"{name} {version(name)}" for name in names)
    return f"python {python}, {packages}"


def make_client(release: int) -> CAVEclient:
    """A client pinned to one public release. Unpinned, it uses the newest."""
    return CAVEclient(DATASTACK, version=release)


def fetch_skeleton(client: CAVEclient, root_id: int) -> dict:
    """One skeleton as the service's dict, at the pinned skeleton version."""
    sk = client.skeleton.get_skeleton(
        root_id, skeleton_version=SKELETON_VERSION, output_format="dict"
    )
    served = sk["meta"]["skeleton_version"]
    if served != SKELETON_VERSION:
        raise ValueError(
            f"root {root_id}: asked for skeleton version {SKELETON_VERSION}, got {served}"
        )
    return sk


def fetch_service_swc(client: CAVEclient, root_id: int) -> pd.DataFrame:
    """The service's own SWC of a skeleton, at the pinned skeleton version: one row per point, in µm."""
    return client.skeleton.get_skeleton(
        root_id, skeleton_version=SKELETON_VERSION, output_format="swc"
    )


def table_path(table: str, release: int) -> Path:
    return DATA_DIR / "tables" / f"{table}_v{release}.csv"


def write_csv(df: pd.DataFrame, path: Path) -> None:
    """Write under a temporary name, then rename, so a crash leaves no half file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    df.to_csv(partial, index=False)
    partial.replace(path)


def fetch_table(client: CAVEclient, table: str, path: Path) -> None:
    """Download one whole table and save it as CSV. A table already saved is kept."""
    if path.exists():
        return
    df = client.materialize.query_table(table, split_positions=True)
    on_server = client.materialize.get_annotation_count(table)
    if len(df) != on_server:
        raise ValueError(f"{table}: got {len(df)} rows, the server holds {on_server}")
    write_csv(df, path)


def read_table(path: Path) -> pd.DataFrame:
    """A saved table, with its ids as exact 64-bit integers."""
    return pd.read_csv(path, dtype={"id": "int64", "pt_root_id": "int64"})


def nuclei_per_root(nucleus: pd.DataFrame) -> pd.Series:
    """Root id -> how many nuclei sit under it. Root id 0 is no object, so it is left out."""
    roots = nucleus.loc[nucleus["pt_root_id"] != 0, "pt_root_id"]
    return roots.value_counts()


def build_cohort(
    proofreading: pd.DataFrame, nucleus_new: pd.DataFrame, nucleus_old: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, int]]:
    """The cohort of SPEC_V2 §3.2 from the three whole tables, and the count at each step.

    Every lookup is an inner merge. A lookup that leaves gaps would turn the
    id column into floats, and a float cannot hold an 18-digit root id.
    """
    counts = {"proofread": len(proofreading)}

    # Step 2: the v1926 root holds exactly one nucleus, and that nucleus names the cell.
    per_new = nuclei_per_root(nucleus_new)
    named = nucleus_new[nucleus_new["pt_root_id"].isin(per_new.index[per_new == 1])]
    named = named[["id", "pt_root_id"]].rename(columns={"id": "nucleus_id"})
    cells = proofreading.merge(named, on="pt_root_id", how="inner")
    cells = cells.rename(columns={"pt_root_id": "root_id_v1926"})
    counts["one_nucleus_v1926"] = len(cells)

    # Step 3: the same nucleus's root at v117.
    old = nucleus_old[["id", "pt_root_id"]]
    old = old.rename(columns={"id": "nucleus_id", "pt_root_id": "root_id_v117"})
    cells = cells.merge(old, on="nucleus_id", how="inner")
    cells = cells[cells["root_id_v117"] != 0]
    same = cells["root_id_v117"] == cells["root_id_v1926"]
    counts["with_v117_root"] = len(cells)
    counts["changed_id"] = int((~same).sum())
    counts["same_id"] = int(same.sum())

    # Step 4: the v117 root also holds exactly one nucleus.
    per_old = nuclei_per_root(nucleus_old)
    cohort = cells[cells["root_id_v117"].isin(per_old.index[per_old == 1])]
    same = cohort["root_id_v117"] == cohort["root_id_v1926"]
    counts["cohort"] = len(cohort)
    counts["cohort_changed_id"] = int((~same).sum())
    counts["cohort_same_id"] = int(same.sum())

    columns = [
        "nucleus_id",
        "root_id_v117",
        "root_id_v1926",
        "strategy_dendrite",
        "strategy_axon",
    ]
    cohort = cohort[columns].sort_values("nucleus_id").reset_index(drop=True)
    return cohort, counts


def check_service(clients: dict[int, CAVEclient]) -> None:
    """Both releases answer, and the reference cell still has the points it had."""
    for client in clients.values():
        print(f"v{client.version}: frozen {client.timestamp:%Y-%m-%d}")
    release, root_id, expected = REFERENCE
    points = len(fetch_skeleton(clients[release], root_id)["vertices"])
    print(
        f"skeleton version {SKELETON_VERSION}: reference cell has {points} points, expected {expected}"
    )
    if points != expected:
        sys.exit("the reference cell changed; stopping before anything is fetched")


def skeleton_arrays(sk: dict) -> dict[str, np.ndarray]:
    """The five things the cache keeps of a reply, each in a fixed type and shape.

    The service sends no radius at all for some one-point skeletons. The cache
    then holds NaN for each point; no metric uses radius.
    """
    points = len(sk["vertices"])
    arrays = {}
    for name, (dtype, shape) in SKELETON_ARRAYS.items():
        served = np.asarray(sk[name])
        if name == "radius" and served.shape == () and served.item() is None:
            served = np.full(points, np.nan)
        arrays[name] = served.astype(dtype).reshape(shape)
        if not np.array_equal(
            arrays[name].reshape(served.shape), served, equal_nan=True
        ):
            raise ValueError(f"{name} does not fit {dtype} without loss")
    for name in ("radius", "compartment"):
        if len(arrays[name]) != points:
            raise ValueError(
                f"{name} has {len(arrays[name])} values for {points} points"
            )
    arrays["root"] = np.asarray(sk["root"], dtype="int64")
    return arrays


def checksum(arrays: dict[str, np.ndarray]) -> str:
    """SHA-256 of the arrays' own bytes, in a fixed order. The file's bytes are not used."""
    digest = hashlib.sha256()
    for name in (*SKELETON_ARRAYS, "root"):
        digest.update(np.ascontiguousarray(arrays[name]).tobytes())
    return digest.hexdigest()


def file_checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def skeleton_path(root_id: int) -> Path:
    return DATA_DIR / "skeletons" / f"{root_id}.npz"


def service_swc_path(root_id: int) -> Path:
    return DATA_DIR / "service_swc" / f"{root_id}.csv"


def tier5_roots(cohort: pd.DataFrame) -> list[int]:
    """The v1926 roots of the cells Tier 5 checks: 20, evenly spaced through the cohort by nucleus id."""
    ordered = cohort.sort_values("nucleus_id")
    rows = [i * (len(ordered) - 1) // (TIER5_CELLS - 1) for i in range(TIER5_CELLS)]
    return list(dict.fromkeys(ordered["root_id_v1926"].iloc[rows].tolist()))


def save_skeleton(arrays: dict[str, np.ndarray], path: Path) -> None:
    """Write under a temporary name, then rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    with partial.open("wb") as f:
        np.savez_compressed(f, **arrays)
    partial.replace(path)


def load_skeleton(path: Path) -> dict[str, np.ndarray]:
    with np.load(path) as saved:
        return {name: saved[name] for name in saved.files}


def manifest_key(path: Path) -> str:
    """A cache file's name in the manifest: its path under data/microns, with forward slashes."""
    return path.relative_to(DATA_DIR).as_posix()


def read_manifest() -> dict[str, dict[str, str]]:
    """manifest.csv as {path: row}. Empty before the first fetch."""
    path = DATA_DIR / "manifest.csv"
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {row["path"]: row for row in csv.DictReader(f)}


def write_rows(rows: list[dict], columns: list[str], path: Path) -> None:
    """Write rows as CSV under a temporary name, then rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    with partial.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    partial.replace(path)


_thread = threading.local()


def thread_client() -> CAVEclient:
    """One client per download thread. A root id names one state of a cell, so any release serves it."""
    if not hasattr(_thread, "client"):
        _thread.client = make_client(RELEASES[-1])
    return _thread.client


def fetch_one(root_id: int, expected_sha: str | None) -> str | None:
    """Fetch one skeleton into the cache. Returns None, or the reason it failed.

    Nothing is raised: one bad skeleton never stops the run. A skeleton whose
    checksum differs from the manifest's is not saved.
    """
    try:
        arrays = skeleton_arrays(fetch_skeleton(thread_client(), root_id))
        if expected_sha is not None and checksum(arrays) != expected_sha:
            return "fetched skeleton differs from the manifest's checksum"
        save_skeleton(arrays, skeleton_path(root_id))
    except Exception as e:  # noqa: BLE001 - every failure is recorded, none is raised
        return f"{type(e).__name__}: {e}"
    return None


def fetch_one_swc(root_id: int, expected_sha: str | None) -> str | None:
    """Fetch one service SWC into the cache. Returns None, or the reason it failed.

    The SWC must have as many points as the cached skeleton of the same root,
    and must match the manifest's checksum if the manifest has one.
    """
    path = service_swc_path(root_id)
    partial = path.with_name(path.name + ".part")
    try:
        swc = fetch_service_swc(thread_client(), root_id)
        points = len(load_skeleton(skeleton_path(root_id))["vertices"])
        if len(swc) != points:
            return (
                f"service SWC has {len(swc)} points, the cached skeleton has {points}"
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        swc.to_csv(partial, index=False)
        if expected_sha is not None and file_checksum(partial) != expected_sha:
            partial.unlink()
            return "fetched service SWC differs from the manifest's checksum"
        partial.replace(path)
    except Exception as e:  # noqa: BLE001 - every failure is recorded, none is raised
        return f"{type(e).__name__}: {e}"
    return None


def fetch_missing_swcs(
    root_ids: list[int], manifest: dict[str, dict[str, str]]
) -> dict[int, str]:
    """Fetch every Tier 5 service SWC not yet in the cache, one at a time. Returns failures."""
    missing = [root for root in root_ids if not service_swc_path(root).exists()]
    print(
        f"service SWCs: {len(root_ids) - len(missing)} already cached, {len(missing)} to fetch"
    )
    failures = {}
    for root in missing:
        expected = manifest.get(manifest_key(service_swc_path(root)), {}).get("sha256")
        error = fetch_one_swc(root, expected)
        if error is not None:
            failures[root] = error
    return failures


def fetch_missing(
    root_ids: list[int], manifest: dict[str, dict[str, str]]
) -> dict[int, str]:
    """Fetch every skeleton not yet in the cache, WORKERS at a time. Returns {root id: reason} for failures."""
    missing = [root for root in root_ids if not skeleton_path(root).exists()]
    print(
        f"skeletons: {len(root_ids) - len(missing)} already cached, {len(missing)} to fetch"
    )
    expected = [
        manifest.get(manifest_key(skeleton_path(root)), {}).get("sha256")
        for root in missing
    ]
    failures = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for done, (root, error) in enumerate(
            zip(missing, pool.map(fetch_one, missing, expected)), 1
        ):
            if error is not None:
                failures[root] = error
            if done % 200 == 0 or done == len(missing):
                print(f"  {done} / {len(missing)} done, {len(failures)} failed")
    return failures


def sync_manifest(
    paths: list[Path], manifest: dict[str, dict[str, str]]
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """Check every cached file against the manifest, and add a row for each new one.

    Returns the manifest and {path: reason} for files that differ from their row.
    A skeleton's checksum is of its arrays; a CSV's is of the file's bytes.
    """
    manifest = dict(manifest)
    failures = {}
    for path in paths:
        if not path.exists():
            continue
        key = manifest_key(path)
        from_skeleton_service = key.split("/")[0] != "tables"
        is_arrays = path.suffix == ".npz"
        sha = checksum(load_skeleton(path)) if is_arrays else file_checksum(path)
        if key not in manifest:
            saved = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
            manifest[key] = {
                "path": key,
                "skeleton_version": str(SKELETON_VERSION)
                if from_skeleton_service
                else "",
                "fetched": saved.date().isoformat(),
                "sha256": sha,
            }
        elif manifest[key]["sha256"] != sha:
            failures[key] = "cached file differs from the manifest's checksum"
    return manifest, failures


def make_cache(cohort: pd.DataFrame) -> int:
    """Fetch what is missing, check the cache against the manifest, write the manifest and the failures."""
    root_ids = sorted(set(cohort["root_id_v117"]) | set(cohort["root_id_v1926"]))
    swc_roots = tier5_roots(cohort)
    before = read_manifest()
    fetch_failures = fetch_missing(root_ids, before)
    swc_failures = fetch_missing_swcs(swc_roots, before)

    tables = [table_path(table, release) for table, release in SOURCE_TABLES]
    skeletons = [skeleton_path(root) for root in root_ids]
    swcs = [service_swc_path(root) for root in swc_roots]
    manifest, cache_failures = sync_manifest(tables + skeletons + swcs, before)
    write_rows(
        [manifest[key] for key in sorted(manifest)],
        MANIFEST_COLUMNS,
        DATA_DIR / "manifest.csv",
    )

    failures = {
        manifest_key(skeleton_path(r)): why for r, why in fetch_failures.items()
    }
    failures |= {
        manifest_key(service_swc_path(r)): why for r, why in swc_failures.items()
    }
    failures |= cache_failures
    rows = [{"path": key, "reason": failures[key]} for key in sorted(failures)]
    write_rows(rows, ["path", "reason"], DATA_DIR / "failures.csv")

    cached = {root for root in root_ids if skeleton_path(root).exists()}
    both = (
        cohort["root_id_v117"].isin(cached) & cohort["root_id_v1926"].isin(cached)
    ).sum()
    print(
        f"cache: {len(cached)} of {len(root_ids)} skeletons; manifest.csv has {len(manifest)} rows"
    )
    print(
        f"cells with both skeletons: {both} of {len(cohort)} ({both / len(cohort):.2%})"
    )
    print(
        f"service SWCs for Tier 5: {sum(path.exists() for path in swcs)} of {len(swcs)}"
    )
    for key, why in sorted(failures.items()):
        print(f"  FAILED {key}: {why}")
    return len(failures)


def make_cohort(clients: dict[int, CAVEclient]) -> pd.DataFrame:
    """Save the three source tables, build the cohort from the saved files, write cohort.csv."""
    for table, release in SOURCE_TABLES:
        fetch_table(clients[release], table, table_path(table, release))
    cohort, counts = build_cohort(
        read_table(table_path(PROOFREADING, 1926)),
        read_table(table_path(NUCLEUS, 1926)),
        read_table(table_path(NUCLEUS, 117)),
    )
    for step, count in counts.items():
        print(f"  {step:<18} {count:>5}   expected {EXPECTED_COUNTS[step]}")
    if counts != EXPECTED_COUNTS:
        sys.exit("cohort counts differ from SPEC_V2 §3.2; cohort.csv not written")
    write_csv(cohort, DATA_DIR / "cohort.csv")
    return cohort


def main() -> int:
    print(environment_report())
    clients = {release: make_client(release) for release in RELEASES}
    check_service(clients)
    cohort = make_cohort(clients)
    print(f"cohort.csv: {len(cohort)} cells")
    failed = make_cache(cohort)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
