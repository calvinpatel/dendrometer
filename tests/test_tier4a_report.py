"""The Tier 4a comparison itself, on small made-up inputs. Runs in CI."""

import openpyxl
import pytest

from dendrometer.analysis import compare
from dendrometer.reference import load_published_statistics, same_to_three_figures, tier4a_report


@pytest.mark.parametrize("ours, published", [
    (1.0349372847212165e-06, 1.03e-06),   # the paper writes small numbers to three figures
    (93.10179286041, 93.10179286),        # and larger ones to ten
    (0.9996, 1),                          # a p-value that rounds up to 1
    (1.0, 1),                             # an adjusted p-value capped at 1
])
def test_numbers_that_agree_to_three_figures(ours, published):
    assert same_to_three_figures(ours, published)


@pytest.mark.parametrize("ours, published", [
    (1.04e-06, 1.03e-06),
    (93.2, 93.1),
    (0.0517, 0.052),    # agrees to two figures, not three
    (1.03e-07, 1.03e-06),
])
def test_numbers_that_differ_in_the_first_three_figures(ours, published):
    assert not same_to_three_figures(ours, published)


def results_and_published():
    """One group, two features, with the published values written to three figures."""
    results = {"overall": [compare("length", [1, 2, 3], [3, 4, 5]), compare("stems", [5, 6, 5], [6, 6, 8])]}
    published = {
        "overall": {
            c.feature: {
                "f_statistic": float(f"{c.f_statistic:.3g}"),
                "p_value": float(f"{c.p_value:.3g}"),
                "p_adjusted": float(f"{c.p_adjusted:.3g}"),
            }
            for c in results["overall"]
        }
    }
    return results, published


def test_report_passes_when_every_value_agrees():
    report = tier4a_report(*results_and_published())
    assert report == {"values": 6, "passed": True, "mismatches": []}


def test_report_lists_each_value_that_differs():
    results, published = results_and_published()
    published["overall"]["stems"]["p_value"] = 0.5
    report = tier4a_report(results, published)
    assert report["values"] == 6
    assert report["passed"] is False
    assert report["mismatches"] == [{
        "group": "overall", "feature": "stems", "value": "p_value",
        "ours": results["overall"][1].p_value, "published": 0.5,
    }]


def test_report_does_not_pass_with_nothing_to_check():
    assert tier4a_report({}, {})["passed"] is False


def test_a_published_feature_we_did_not_compute_raises():
    results, published = results_and_published()
    published["overall"]["width"] = {"f_statistic": 1.0}
    with pytest.raises(KeyError):
        tier4a_report(results, published)


def test_the_workbook_is_read_into_groups_features_and_fields(tmp_path):
    # A two-feature copy of the layout of the paper's sheet.
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Fig.3f"
    sheet.append([
        "Morphometric",
        "statistic for Type", "p for Type", "p.adjusted for Type",
        "statistic for Type_in_CPr_m", "p for Type_in_CPr_m", "p.adjusted for Type_in_CPr_m",
    ])
    sheet.append(["Length", 20.1, 7.89e-06, 0.000245, 1.5, 0.22, 1])
    sheet.append(["N_stems", 14.6, 0.000136, 0.00423, 0.3, 0.58, 1])
    workbook.save(tmp_path / "41593_2025_2085_MOESM4_ESM.xlsx")

    published = load_published_statistics(tmp_path)

    assert set(published) == {"overall", "CPr_m"}
    assert set(published["overall"]) == {"Length", "N_stems"}
    assert published["overall"]["Length"] == {"f_statistic": 20.1, "p_value": 7.89e-06, "p_adjusted": 0.000245}
    assert published["CPr_m"]["N_stems"] == {"f_statistic": 0.3, "p_value": 0.58, "p_adjusted": 1.0}