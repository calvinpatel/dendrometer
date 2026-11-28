from dendrometer.reference import (
    load_lab_table,
    load_reconstruction_links,
    parse_neuron_id,
)


def test_lab_table_joins_to_workbook(reference_dir):
    lab = load_lab_table(reference_dir)
    links = load_reconstruction_links(reference_dir)

    lab_keys = {parse_neuron_id(i) for i in lab["file_path"]}
    workbook_keys = [parse_neuron_id(i) for i in links["Reconstruction ID"]]

    assert len(workbook_keys) == 2534
    assert len(set(workbook_keys)) == 2534
    assert lab_keys <= set(workbook_keys)
    assert len(set(workbook_keys) - lab_keys) == 68