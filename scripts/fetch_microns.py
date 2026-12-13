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

import sys
from importlib.metadata import version
from pathlib import Path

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
    skeletons = pd.concat([cohort["root_id_v117"], cohort["root_id_v1926"]]).nunique()
    print(f"cohort.csv: {len(cohort)} cells, {skeletons} skeletons to fetch")
    return 0


if __name__ == "__main__":
    sys.exit(main())
