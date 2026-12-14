"""The MICrONS cache as the fetch left it (SPEC_V2 §3.3).

manifest.csv, failures.csv and cohort.csv are committed, so their tests run in
CI. The skeleton files are not, so the tests that open them run on Cal's
machine and skip elsewhere.
"""

import csv
import hashlib
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

MICRONS_DIR = Path(__file__).parent.parent / "data" / "microns"
SKELETONS_DIR = MICRONS_DIR / "skeletons"
FIXTURE_SKELETONS = MICRONS_DIR.parent / "fixtures" / "microns" / "skeletons"
FIXTURE_NUCLEI = {269247, 269485, 324332, 517898, 588839, 588983}  # the six cells of SPEC_V2 §7's table
TABLES = (
    "tables/nucleus_detection_v0_v117.csv",
    "tables/nucleus_detection_v0_v1926.csv",
    "tables/proofreading_status_and_strategy_v1926.csv",
)
REFERENCE_ROOT = "864691135572530981"  # nucleus 588983 at v1926 (SPEC_V2 §7, Tier 5)

# The 20 cells Tier 5 checks against the service's own SWC: every 114th of the
# 2,167 cohort cells, sorted by nucleus id.
TIER5_NUCLEI = [
    63612, 255156, 256762, 260552, 262787, 265037, 269695, 291316, 294418, 296540,
    298897, 301121, 304979, 307113, 309483, 333396, 363826, 452379, 553492, 619464,
]  # fmt: skip


def read_rows(name: str) -> list[dict[str, str]]:
    path = MICRONS_DIR / name
    if not path.exists():
        pytest.skip(f"data/microns/{name} not built yet")
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def manifest() -> dict[str, dict[str, str]]:
    return {row["path"]: row for row in read_rows("manifest.csv")}


@pytest.fixture(scope="module")
def failed() -> set[str]:
    return {row["path"] for row in read_rows("failures.csv")}


@pytest.fixture(scope="module")
def cohort() -> list[dict[str, str]]:
    return read_rows("cohort.csv")


@pytest.fixture(scope="module")
def skeletons_dir() -> Path:
    if not SKELETONS_DIR.is_dir():
        pytest.skip("MICrONS skeletons not present (expected in CI)")
    return SKELETONS_DIR


def arrays_checksum(path: Path) -> str:
    """The manifest's checksum of a skeleton, worked out here and not by the fetch script."""
    digest = hashlib.sha256()
    with np.load(path) as saved:
        for name in ("vertices", "edges", "radius", "compartment", "root"):
            digest.update(np.ascontiguousarray(saved[name]).tobytes())
    return digest.hexdigest()


def test_manifest_rows_are_well_formed(manifest):
    rows = read_rows("manifest.csv")
    assert [row["path"] for row in rows] == sorted(
        manifest
    )  # sorted, and no path twice
    for row in rows:
        assert re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["fetched"])
    kinds = Counter(row["path"].split("/")[0] for row in rows)
    assert set(kinds) <= {"tables", "skeletons", "service_swc"}
    for row in rows:
        from_tables = row["path"].startswith("tables/")
        assert row["skeleton_version"] == ("" if from_tables else "4")


def test_manifest_lists_the_three_source_tables(manifest):
    for table in TABLES:
        assert table in manifest
        assert manifest[table]["skeleton_version"] == ""


def test_every_cohort_skeleton_is_cached_or_listed_as_failed(manifest, failed, cohort):
    needed = {
        f"skeletons/{cell[column]}.npz"
        for cell in cohort
        for column in ("root_id_v117", "root_id_v1926")
    }
    assert len(needed) == 4266
    assert needed - set(manifest) - failed == set()


def test_at_least_99_percent_of_cells_have_both_skeletons(manifest, failed, cohort):
    def cached(root_id: str) -> bool:
        path = f"skeletons/{root_id}.npz"
        return path in manifest and path not in failed

    both = sum(
        cached(cell["root_id_v117"]) and cached(cell["root_id_v1926"])
        for cell in cohort
    )
    assert both / len(cohort) >= 0.99


def test_cached_skeletons_match_the_manifest(manifest, skeletons_dir):
    paths = sorted(path for path in manifest if path.startswith("skeletons/"))
    sample = paths[:: max(1, len(paths) // 100)]  # about 100, evenly spaced
    for path in sample:
        assert arrays_checksum(MICRONS_DIR / path) == manifest[path]["sha256"], path


def test_reference_skeleton_is_what_the_spec_says(skeletons_dir):
    with np.load(skeletons_dir / f"{REFERENCE_ROOT}.npz") as saved:
        vertices, edges = saved["vertices"], saved["edges"]
        compartment, root = saved["compartment"], int(saved["root"])
    assert vertices.shape == (7445, 3)
    assert edges.shape == (7444, 2)
    assert root == 7444
    assert Counter(compartment.tolist()) == {1: 1, 2: 3962, 3: 3482}
    lengths = np.linalg.norm(vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1)
    assert lengths.sum() / 1000 == pytest.approx(14846.251, abs=0.001)


def tier5_cells(cohort: list[dict[str, str]]) -> list[dict[str, str]]:
    ordered = sorted(cohort, key=lambda cell: int(cell["nucleus_id"]))
    return [ordered[i * (len(ordered) - 1) // 19] for i in range(20)]


def test_tier5_cells_are_the_twenty_recorded_here(cohort):
    assert [int(cell["nucleus_id"]) for cell in tier5_cells(cohort)] == TIER5_NUCLEI


def test_manifest_lists_the_tier5_service_swcs(manifest, cohort):
    for cell in tier5_cells(cohort):
        assert f"service_swc/{cell['root_id_v1926']}.csv" in manifest


def test_service_swcs_agree_with_the_cached_skeletons(cohort, skeletons_dir):
    for cell in tier5_cells(cohort):
        root_id = cell["root_id_v1926"]
        swc = read_rows(f"service_swc/{root_id}.csv")
        row_of = {row["id"]: i for i, row in enumerate(swc)}
        xyz = np.array([[float(row[axis]) for axis in "xyz"] for row in swc])
        child = [i for i, row in enumerate(swc) if row["parent"] != "-1"]
        parent = [row_of[swc[i]["parent"]] for i in child]
        swc_um = np.linalg.norm(xyz[child] - xyz[parent], axis=1).sum()

        with np.load(skeletons_dir / f"{root_id}.npz") as saved:
            vertices, edges = saved["vertices"], saved["edges"]
            compartment = saved["compartment"]
        ends = vertices[edges[:, 0]] - vertices[edges[:, 1]]
        cache_um = np.linalg.norm(ends, axis=1).sum() / 1000

        assert len(swc) == len(vertices), root_id
        types = Counter(int(row["type"]) for row in swc)
        assert types == Counter(compartment.tolist()), root_id
        assert swc_um == pytest.approx(cache_um, rel=1e-9), root_id


def test_fixtures_are_both_skeletons_of_the_six_reference_cells(cohort):
    wanted = {
        f"{cell[column]}.npz"
        for cell in cohort
        if int(cell["nucleus_id"]) in FIXTURE_NUCLEI
        for column in ("root_id_v117", "root_id_v1926")
    }
    assert len(wanted) == 12
    assert {path.name for path in FIXTURE_SKELETONS.glob("*.npz")} == wanted


def test_fixture_skeletons_are_unchanged_copies_of_the_cache(manifest):
    # The manifest holds each cached skeleton's checksum, so a fixture can be checked without the cache.
    for path in sorted(FIXTURE_SKELETONS.glob("*.npz")):
        assert arrays_checksum(path) == manifest[f"skeletons/{path.name}"]["sha256"], path.name