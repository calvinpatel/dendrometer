import pandas as pd

from dendrometer.reference import CP_SUBREGIONS, cohort, load_lab_table


def test_cohort(reference_dir):
    lab = load_lab_table(reference_dir)
    assert len(lab) == 2466
    assert len(cohort(lab)) == 1871


def test_cp_filter(reference_dir):
    lab = load_lab_table(reference_dir)
    cp = lab["Striatal.Subregion"].isin(CP_SUBREGIONS)
    assert len(lab[cp]) == 2248


def test_type_counts(reference_dir):
    c = cohort(load_lab_table(reference_dir))
    counts = c["Type"].value_counts().to_dict()
    assert counts == {"D1": 1017, "D2": 854}


def test_striatal_subregion_counts(reference_dir):
    c = cohort(load_lab_table(reference_dir))
    counts = c["Striatal.Subregion"].value_counts().to_dict()
    assert counts == {"CPr": 279, "CPi": 951, "CPc": 641}


def test_exact_standardized_z(reference_dir):
    c = cohort(load_lab_table(reference_dir))
    assert (c["standardized_z"] == 0.3).sum() == 4


def test_file_path_equal_neuron_id(reference_dir):
    c = cohort(load_lab_table(reference_dir))
    fetch_list = pd.read_csv(reference_dir / "fetch_list.csv")
    expected = set(fetch_list.loc[fetch_list["in_cohort"], "neuron_id"])
    assert set(c["file_path"]) == expected

