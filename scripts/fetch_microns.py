# /// script
# requires-python = ">=3.14"
# dependencies = ["caveclient==8.3.0"]
# ///
"""Build the MICrONS cohort table and skeleton cache (SPEC_V2 §3.3).

Run it with:   uv run scripts/fetch_microns.py
Not with:      uv run python scripts/fetch_microns.py

The first form reads the header above and runs in the script's own
environment, locked by scripts/fetch_microns.py.lock. The second uses the
project's environment, which has no caveclient.

This is the only file in the repo that imports caveclient, and it imports
nothing from dendrometer.
"""

import sys
from importlib.metadata import version

from caveclient import CAVEclient

DATASTACK = "minnie65_public"
RELEASES = (117, 1926)


def environment_report() -> str:
    """One line naming the interpreter and the packages this run used."""
    python = sys.version.split()[0]
    packages = ", ".join(
        f"{name} {version(name)}" for name in ("caveclient", "pandas", "numpy")
    )
    return f"python {python}, {packages}"


def make_client(release: int) -> CAVEclient:
    """A client pinned to one public release. Unpinned, it uses the newest."""
    return CAVEclient(DATASTACK, version=release)


def main() -> int:
    print(environment_report())
    for release in RELEASES:
        client = make_client(release)
        print(f"v{client.version}: frozen {client.timestamp:%Y-%m-%d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())