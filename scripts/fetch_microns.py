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

from caveclient import CAVEclient

DATASTACK = "minnie65_public"
RELEASES = (117, 1926)
SKELETON_VERSION = 4

# Nucleus 588983 at v1926 (SPEC_V2 §7): release, root id, number of points.
REFERENCE = (1926, 864691135572530981, 7445)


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


def main() -> int:
    print(environment_report())
    clients = {release: make_client(release) for release in RELEASES}
    for client in clients.values():
        print(f"v{client.version}: frozen {client.timestamp:%Y-%m-%d}")

    release, root_id, expected = REFERENCE
    points = len(fetch_skeleton(clients[release], root_id)["vertices"])
    print(
        f"skeleton version {SKELETON_VERSION}: reference cell has {points} points, expected {expected}"
    )
    return 0 if points == expected else 1


if __name__ == "__main__":
    sys.exit(main())