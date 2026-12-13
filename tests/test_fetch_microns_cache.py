"""The fetch script's cache and manifest, run in a temporary folder against a fake service.

`cache` points the script's DATA_DIR at pytest's tmp_path, so nothing here
touches data/microns or the network.
"""

import types

import numpy as np
import pandas as pd
import pytest

ROOT_A, ROOT_B, ROOT_C = 864691135572530981, 864691135337845734, 864691135686494647


def reply(points: int = 4, shift: float = 0.0) -> dict:
    """What the service returns for a chain of `points` points with the soma in the last row."""
    rows = np.arange(points)
    return {
        "vertices": np.column_stack([rows * 1000.0 + shift, rows * 0.0, rows * 0.0]),
        "edges": np.column_stack([rows[:-1], rows[1:]]) if points > 1 else np.array([]),
        "radius": rows * 0.5 + 1.0,
        "compartment": np.array([3] * (points - 1) + [1]),
        "root": points - 1,
        "meta": {"skeleton_version": 4},
        "lvl2_ids": rows,
        "mesh_to_skel_map": rows,
    }


def swc_of(sk: dict, extra_rows: int = 0) -> pd.DataFrame:
    """The same skeleton as the service's SWC table: one row per point, in µm."""
    points = len(sk["vertices"]) + extra_rows
    rows = np.arange(points)
    return pd.DataFrame(
        {
            "id": rows,
            "type": [1] + [3] * (points - 1),
            "x": rows * 1.0,
            "y": 0.0,
            "z": 0.0,
            "radius": 0.5,
            "parent": rows - 1,
        }
    )


class FakeSkeletonService:
    """Serves `replies[root_id]` as a dict or as an SWC table, and records each call.

    A root in `broken` raises when asked for as a dict.
    """

    def __init__(self, replies: dict, broken: tuple = (), swc_extra_rows: int = 0):
        self.replies = replies
        self.broken = broken
        self.swc_extra_rows = swc_extra_rows
        self.calls = []
        self.swc_calls = []

    def get_skeleton(self, root_id, output_format="dict", **kwargs):
        if output_format == "swc":
            self.swc_calls.append(root_id)
            return swc_of(self.replies[root_id], self.swc_extra_rows)
        self.calls.append(root_id)
        if root_id in self.broken:
            raise OSError(f"503 Server Error for root {root_id}")
        return self.replies[root_id]


@pytest.fixture
def cache(fetch_microns, tmp_path, monkeypatch):
    """The script with its data folder moved to tmp_path. Returns (script, folder)."""
    monkeypatch.setattr(fetch_microns, "DATA_DIR", tmp_path)
    return fetch_microns, tmp_path


def serve(
    script, monkeypatch, replies: dict, broken: tuple = (), swc_extra_rows: int = 0
) -> FakeSkeletonService:
    """Make every client the script builds talk to one fake skeleton service."""
    service = FakeSkeletonService(replies, broken, swc_extra_rows)
    monkeypatch.setattr(
        script, "make_client", lambda release: types.SimpleNamespace(skeleton=service)
    )
    return service


def test_skeleton_arrays_keeps_five_things_in_fixed_types(fetch_microns):
    arrays = fetch_microns.skeleton_arrays(reply(points=4))
    assert list(arrays) == ["vertices", "edges", "radius", "compartment", "root"]
    assert {name: (str(a.dtype), a.shape) for name, a in arrays.items()} == {
        "vertices": ("float64", (4, 3)),
        "edges": ("int64", (3, 2)),
        "radius": ("float64", (4,)),
        "compartment": ("int64", (4,)),
        "root": ("int64", ()),
    }


def test_skeleton_arrays_handles_a_one_point_skeleton(fetch_microns):
    # With no edges the service's array is empty, flat, and float64.
    arrays = fetch_microns.skeleton_arrays(reply(points=1))
    assert arrays["edges"].shape == (0, 2)
    assert arrays["edges"].dtype == "int64"
    assert arrays["vertices"].shape == (1, 3)


def test_skeleton_arrays_fills_a_radius_the_service_did_not_send(fetch_microns):
    # Seen at v117 for nucleus 368218: one point, and null where the radius list should be.
    sk = reply(points=1)
    sk["radius"] = np.array(None)
    arrays = fetch_microns.skeleton_arrays(sk)
    assert arrays["radius"].shape == (1,)
    assert np.isnan(arrays["radius"]).all()
    assert fetch_microns.checksum(arrays) == fetch_microns.checksum(
        fetch_microns.skeleton_arrays(sk)
    )


def test_skeleton_arrays_keeps_a_missing_value_inside_radius(fetch_microns):
    sk = reply(points=4)
    sk["radius"] = np.array([1.5, np.nan, 3.0, 4.0])
    arrays = fetch_microns.skeleton_arrays(sk)
    assert np.array_equal(arrays["radius"], sk["radius"], equal_nan=True)


def test_skeleton_arrays_wants_one_radius_and_compartment_per_point(fetch_microns):
    sk = reply(points=4)
    sk["compartment"] = sk["compartment"][:3]
    with pytest.raises(ValueError, match="compartment has 3 values for 4 points"):
        fetch_microns.skeleton_arrays(sk)


def test_skeleton_arrays_refuses_a_value_that_would_change(fetch_microns):
    sk = reply(points=4)
    sk["edges"] = sk["edges"] + 0.5
    with pytest.raises(ValueError, match="edges does not fit int64"):
        fetch_microns.skeleton_arrays(sk)


def test_checksum_follows_the_values_not_the_file(cache):
    script, folder = cache
    arrays = script.skeleton_arrays(reply(points=50))
    script.save_skeleton(arrays, folder / "first.npz")
    script.save_skeleton(arrays, folder / "second.npz")
    first, second = (
        script.load_skeleton(folder / "first.npz"),
        script.load_skeleton(folder / "second.npz"),
    )
    assert script.checksum(first) == script.checksum(second) == script.checksum(arrays)
    for name in arrays:
        assert np.array_equal(first[name], arrays[name])
        assert first[name].dtype == arrays[name].dtype

    moved = script.skeleton_arrays(reply(points=50, shift=1.0))
    assert script.checksum(moved) != script.checksum(arrays)


def test_a_missing_radius_survives_the_file(cache):
    script, folder = cache
    sk = reply(points=1)
    sk["radius"] = np.array(None)
    arrays = script.skeleton_arrays(sk)
    script.save_skeleton(arrays, folder / "one_point.npz")
    saved = script.load_skeleton(folder / "one_point.npz")
    assert np.isnan(saved["radius"]).all()
    assert script.checksum(saved) == script.checksum(arrays)


def test_fetch_one_saves_the_skeleton(cache, monkeypatch):
    script, folder = cache
    serve(script, monkeypatch, {ROOT_A: reply()})
    assert script.fetch_one(ROOT_A, None) is None
    assert sorted(p.name for p in (folder / "skeletons").iterdir()) == [f"{ROOT_A}.npz"]


def test_fetch_one_reports_a_failure_instead_of_raising(cache, monkeypatch):
    script, folder = cache
    serve(script, monkeypatch, {}, broken=(ROOT_A,))
    assert (
        script.fetch_one(ROOT_A, None) == f"OSError: 503 Server Error for root {ROOT_A}"
    )
    assert not (folder / "skeletons").exists()


def test_fetch_one_does_not_save_a_skeleton_that_differs_from_the_manifest(
    cache, monkeypatch
):
    script, _ = cache
    serve(script, monkeypatch, {ROOT_A: reply(shift=1.0)})
    recorded = script.checksum(script.skeleton_arrays(reply()))
    assert (
        script.fetch_one(ROOT_A, recorded)
        == "fetched skeleton differs from the manifest's checksum"
    )
    assert not script.skeleton_path(ROOT_A).exists()


def test_fetch_missing_fetches_only_what_is_missing(cache, monkeypatch):
    script, _ = cache
    service = serve(
        script, monkeypatch, {ROOT_A: reply(), ROOT_B: reply(5)}, broken=(ROOT_C,)
    )
    script.save_skeleton(script.skeleton_arrays(reply()), script.skeleton_path(ROOT_A))

    failures = script.fetch_missing([ROOT_A, ROOT_B, ROOT_C], manifest={})

    assert sorted(service.calls) == sorted([ROOT_B, ROOT_C])
    assert failures == {ROOT_C: f"OSError: 503 Server Error for root {ROOT_C}"}
    assert script.skeleton_path(ROOT_B).exists()


def test_tier5_roots_are_evenly_spaced_by_nucleus_id(fetch_microns):
    nuclei = list(range(100, 139))  # 39 cells, so every second one is picked
    shuffled = nuclei[20:] + nuclei[:20]
    cohort = pd.DataFrame(
        {"nucleus_id": shuffled, "root_id_v1926": [1000 + n for n in shuffled]}
    )
    assert fetch_microns.tier5_roots(cohort) == [1000 + n for n in range(100, 139, 2)]


def cache_skeleton(script, root_id: int, points: int) -> None:
    script.save_skeleton(
        script.skeleton_arrays(reply(points=points)), script.skeleton_path(root_id)
    )


def test_fetch_one_swc_saves_the_service_table(cache, monkeypatch):
    script, _ = cache
    serve(script, monkeypatch, {ROOT_A: reply(points=4)})
    cache_skeleton(script, ROOT_A, points=4)

    assert script.fetch_one_swc(ROOT_A, None) is None

    saved = pd.read_csv(script.service_swc_path(ROOT_A))
    assert saved.equals(swc_of(reply(points=4)))


def test_fetch_one_swc_refuses_a_table_of_another_size(cache, monkeypatch):
    script, folder = cache
    serve(script, monkeypatch, {ROOT_A: reply(points=4)}, swc_extra_rows=1)
    cache_skeleton(script, ROOT_A, points=4)

    error = script.fetch_one_swc(ROOT_A, None)

    assert error == "service SWC has 5 points, the cached skeleton has 4"
    assert not (folder / "service_swc").exists()


def test_fetch_one_swc_does_not_save_a_table_that_differs_from_the_manifest(
    cache, monkeypatch
):
    script, folder = cache
    serve(script, monkeypatch, {ROOT_A: reply(points=4)})
    cache_skeleton(script, ROOT_A, points=4)

    error = script.fetch_one_swc(ROOT_A, "0" * 64)

    assert error == "fetched service SWC differs from the manifest's checksum"
    assert list((folder / "service_swc").iterdir()) == []  # no file, and no .part


def test_sync_manifest_marks_what_came_from_the_skeleton_service(cache):
    script, _ = cache
    swc = script.service_swc_path(ROOT_A)
    script.write_csv(swc_of(reply()), swc)

    manifest, failures = script.sync_manifest([swc], {})

    assert failures == {}
    row = manifest[f"service_swc/{ROOT_A}.csv"]
    assert row["skeleton_version"] == "4"
    assert row["sha256"] == script.file_checksum(swc)


def test_sync_manifest_adds_a_row_for_each_new_file(cache):
    script, folder = cache
    arrays = script.skeleton_arrays(reply())
    script.save_skeleton(arrays, script.skeleton_path(ROOT_A))
    table = folder / "tables" / "some_table_v117.csv"
    script.write_csv(pd.DataFrame({"id": [1, 2]}), table)

    manifest, failures = script.sync_manifest(
        [table, script.skeleton_path(ROOT_A), script.skeleton_path(ROOT_B)], {}
    )

    assert failures == {}
    assert sorted(manifest) == [f"skeletons/{ROOT_A}.npz", "tables/some_table_v117.csv"]
    skeleton = manifest[f"skeletons/{ROOT_A}.npz"]
    assert skeleton["skeleton_version"] == "4"
    assert skeleton["sha256"] == script.checksum(arrays)
    assert manifest["tables/some_table_v117.csv"]["skeleton_version"] == ""
    assert manifest["tables/some_table_v117.csv"]["sha256"] == script.file_checksum(
        table
    )


def test_sync_manifest_flags_a_file_that_changed(cache):
    script, _ = cache
    path = script.skeleton_path(ROOT_A)
    script.save_skeleton(script.skeleton_arrays(reply()), path)
    manifest, _ = script.sync_manifest([path], {})

    script.save_skeleton(script.skeleton_arrays(reply(shift=1.0)), path)
    again, failures = script.sync_manifest([path], manifest)

    assert failures == {
        f"skeletons/{ROOT_A}.npz": "cached file differs from the manifest's checksum"
    }
    assert again == manifest  # the recorded checksum is kept, not overwritten


def test_make_cache_twice_fetches_once_and_leaves_the_manifest_alone(
    cache, monkeypatch, capsys
):
    script, folder = cache
    monkeypatch.setattr(script, "SOURCE_TABLES", ())
    service = serve(
        script, monkeypatch, {ROOT_A: reply(), ROOT_B: reply(5), ROOT_C: reply(1)}
    )
    cohort = pd.DataFrame(
        {
            "nucleus_id": [1, 2],
            "root_id_v117": [ROOT_B, ROOT_C],
            "root_id_v1926": [ROOT_A, ROOT_C],
        }
    )

    assert script.make_cache(cohort) == 0
    first = (folder / "manifest.csv").read_bytes()
    assert script.make_cache(cohort) == 0

    assert sorted(service.calls) == sorted(
        [ROOT_A, ROOT_B, ROOT_C]
    )  # the second run fetched nothing
    assert service.swc_calls == [
        ROOT_A,
        ROOT_C,
    ]  # the two cells' v1926 roots, once each
    assert (folder / "manifest.csv").read_bytes() == first
    assert (folder / "failures.csv").read_text().strip() == "path,reason"
    out = capsys.readouterr().out
    assert "cells with both skeletons: 2 of 2 (100.00%)" in out
    assert "service SWCs for Tier 5: 2 of 2" in out


def test_make_cache_lists_failures_and_carries_on(cache, monkeypatch, capsys):
    script, folder = cache
    monkeypatch.setattr(script, "SOURCE_TABLES", ())
    serve(script, monkeypatch, {ROOT_A: reply(), ROOT_C: reply(1)}, broken=(ROOT_B,))
    cohort = pd.DataFrame(
        {
            "nucleus_id": [1, 2],
            "root_id_v117": [ROOT_B, ROOT_C],
            "root_id_v1926": [ROOT_A, ROOT_C],
        }
    )

    assert script.make_cache(cohort) == 1

    assert (folder / "failures.csv").read_text().splitlines() == [
        "path,reason",
        f"skeletons/{ROOT_B}.npz,OSError: 503 Server Error for root {ROOT_B}",
    ]
    assert "cells with both skeletons: 1 of 2 (50.00%)" in capsys.readouterr().out
    assert (
        script.skeleton_path(ROOT_A).exists() and script.skeleton_path(ROOT_C).exists()
    )
