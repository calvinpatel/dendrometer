from dendrometer.reference import (
    SNAPSHOT_EXCLUDED,
    cohort,
    load_lab_table,
    neuromorpho_name,
)

def test_cohort_neurons_are_in_the_snapshot(reference_dir, snapshot_dir):
    in_cohort = cohort(load_lab_table(reference_dir))
    expected = in_cohort[~in_cohort["file_path"].isin(SNAPSHOT_EXCLUDED)]

    assert len(expected) == 1870
    assert expected["Type"].value_counts().to_dict() == {"D1": 1017, "D2": 853}
    assert expected["Striatal.Subregion"].value_counts().to_dict() == {"CPr": 279, "CPi": 951, "CPc": 640}

    for lab_id in expected["file_path"]:
        name = neuromorpho_name(lab_id)
        assert (snapshot_dir / "swc" / f"{name}.CNG.swc").exists()
        assert (snapshot_dir / "measurements" / f"{name}.json").exists()


def test_snapshot_holds_exactly_2465_swc_files(snapshot_dir):
    swc_files = list((snapshot_dir / "swc").glob("*.CNG.swc"))
    assert len(swc_files) == 2465
