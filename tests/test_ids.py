import pytest

from dendrometer.reference import (
    NeuronKey,
    parse_neuron_id,
    load_lab_table,
    neuromorpho_name,
)

KEY = NeuronKey(index=154, brain="TME07-1", section="01B", x=3898, y=10758, z=110)


@pytest.mark.parametrize("text", [
    "154_TME07-1_30x_Str_01B_xyz-3898-10758-110",       # lab table
    "154_07-1_30x_01B_xyz-3898-10758-110",              # NeuroMorpho name
    "154_TME07-1_30x_Str_01B_x3898_y10758_z110.swc",    # BIL file
    "154_07-1_30x_01B_xyz-3898-10758-110.CNG.swc",      # NeuroMorpho file
    "https://example.org/some/folder/154_TME07-1_30x_Str_01B_x3898_y10758_z110.swc",
])
def test_every_form_gives_the_same_key(text):
    assert parse_neuron_id(text) == KEY


@pytest.mark.parametrize("text", [
    "",
    "not a neuron",
    "154_TME07-1_30x_Str_01B",
    "154_TME07-1_30x_Str_01B_xyz-3898-10758",
])
def test_malformed_id_raises(text):
    with pytest.raises(ValueError):
        parse_neuron_id(text)


def test_every_lab_id_parses_to_a_unique_key(reference_dir):
    lab = load_lab_table(reference_dir)
    keys = [parse_neuron_id(file_path) for file_path in lab["file_path"]]
    assert len(set(keys)) == 2466


def test_parsed_brain_matches_brain_column(reference_dir):
    lab = load_lab_table(reference_dir)
    for file_path, brain in zip(lab["file_path"], lab["Brain"]):
        assert parse_neuron_id(file_path).brain == brain


def test_fetch_list_names_parse_to_the_same_key(fetch_list):
    for row in fetch_list.itertuples():
        key = parse_neuron_id(row.neuron_id)
        assert parse_neuron_id(row.neuromorpho_name) == key
        assert parse_neuron_id(row.bil_filename) == key



def test_neuromorpho_name_returns_lab_id_as_neuromorpho_format():
    neuron_154 = neuromorpho_name("154_TME07-1_30x_Str_01B_xyz-3898-10758-110")
    assert neuron_154 == "154_07-1_30x_01B_xyz-3898-10758-110"