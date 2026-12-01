import json
from dataclasses import asdict

import numpy as np
import pandas as pd
import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from scipy import stats

from dendrometer.analysis import bonferroni, compare, one_way_anova, percent_change, compare_groups

# Whole numbers keep the arithmetic exact, so a mismatch means a wrong formula and not rounding.
groups = st.lists(st.integers(-50, 50), min_size=2, max_size=30)


def has_scatter(a: list[int], b: list[int]) -> bool:
    """False when every value equals its group's mean, which leaves F with nothing to divide by."""
    return len(set(a)) > 1 or len(set(b)) > 1


def test_worked_example():
    # Means 2 and 4, grand mean 3.
    # between = 3·(2-3)² + 3·(4-3)² = 6, over 1 degree of freedom  -> 6
    # within  = (1+0+1) + (1+0+1)   = 4, over 4 degrees of freedom -> 1
    f, p = one_way_anova([1, 2, 3], [3, 4, 5])
    assert f == pytest.approx(6.0)
    assert p == pytest.approx(0.070484, rel=1e-4)


def test_more_scatter_gives_a_smaller_f():
    # Same two means as the worked example, values spread twice as wide.
    f, _ = one_way_anova([0, 2, 4], [2, 4, 6])
    assert f == pytest.approx(1.5)


def test_identical_means_give_f_zero_and_p_one():
    f, p = one_way_anova([1, 2, 3], [0, 2, 4])
    assert f == pytest.approx(0.0)
    assert p == pytest.approx(1.0)


def test_tiny_p_values_are_not_rounded_to_zero():
    a = np.arange(50)
    f, p = one_way_anova(a, a + 100)
    assert 0 < p < 1e-40


@pytest.mark.parametrize("a, b", [([], [1, 2, 3]), ([1, 2, 3], []), ([1], [2])])
def test_too_few_values_raise(a, b):
    with pytest.raises(ValueError):
        one_way_anova(a, b)


@given(groups, groups)
def test_agrees_with_scipy(a, b):
    assume(has_scatter(a, b))
    # SciPy gets the between-groups sum by subtraction, so for equal means it can
    # return an F a hair below zero and a p of nan. Equal means are tested above.
    assume(sum(a) * len(b) != sum(b) * len(a))
    f, p = one_way_anova(a, b)
    expected = stats.f_oneway(a, b)
    assert f == pytest.approx(expected.statistic, rel=1e-9, abs=1e-12)
    assert p == pytest.approx(expected.pvalue, rel=1e-9, abs=1e-12)


@given(groups, groups)
def test_group_order_does_not_matter(a, b):
    assume(has_scatter(a, b))
    assert one_way_anova(a, b) == pytest.approx(one_way_anova(b, a))


@given(groups, groups, st.integers(1, 1000), st.integers(-1000, 1000))
def test_units_do_not_matter(a, b, scale, shift):
    # Measuring in different units (multiply) or from a different zero (add) changes neither F nor p.
    assume(has_scatter(a, b))
    a, b = np.array(a), np.array(b)
    assert one_way_anova(a * scale + shift, b * scale + shift) == pytest.approx(one_way_anova(a, b))


def test_bonferroni_multiplies_by_the_number_of_tests():
    assert bonferroni(0.001, 10) == pytest.approx(0.01)


def test_bonferroni_uses_31_features_by_default():
    assert bonferroni(0.001) == pytest.approx(0.031)


def test_bonferroni_stops_at_one():
    assert bonferroni(0.5) == 1.0


def test_percent_change_is_measured_from_d1():
    # D1 mean 10, D2 mean 9: D2 is 10% lower.
    assert percent_change([8, 12], [9, 9]) == pytest.approx(-10.0)
    # Swapped, 10 is 11.1% higher than 9. The two directions are not mirror images.
    assert percent_change([9, 9], [8, 12]) == pytest.approx(100 / 9)


def test_compare_reports_every_number():
    # The worked example: F = 6, p = 0.0705. D2's mean of 4 is twice D1's mean of 2.
    result = compare("Length", [1, 2, 3], [3, 4, 5])
    assert result.feature == "Length"
    assert (result.n_d1, result.n_d2) == (3, 3)
    assert result.percent_change == pytest.approx(100.0)
    assert result.f_statistic == pytest.approx(6.0)
    assert result.p_value == pytest.approx(0.070484, rel=1e-4)
    assert result.p_adjusted == 1.0
    assert result.significant is False


def test_compare_marks_a_clear_difference_significant():
    d1 = np.arange(50)
    d2 = np.arange(40) + 100
    result = compare("Length", d1, d2)
    assert (result.n_d1, result.n_d2) == (50, 40)
    assert result.p_adjusted == pytest.approx(result.p_value * 31)
    assert result.significant is True


def test_significance_uses_the_adjusted_p_value():
    # p = 0.0255: below 0.05 on its own, above it once multiplied by 31.
    d1 = [1, 2, 3, 4] * 3
    d2 = [2, 3, 4, 5] * 3 + [6]
    assert compare("x", d1, d2, n_tests=1).significant is True
    assert compare("x", d1, d2).significant is False


def test_comparison_converts_to_json():
    # NumPy's own number and bool types would make json.dumps raise.
    result = compare("Length", np.array([1, 2, 3]), np.array([3, 4, 5]))
    assert json.loads(json.dumps(asdict(result)))["significant"] is False


@given(groups, groups)
def test_adjusted_p_is_never_below_p_or_above_one(a, b):
    assume(has_scatter(a, b))
    assume(sum(a) != 0)
    result = compare("x", a, b)
    assert result.p_value <= result.p_adjusted <= 1.0
    assert result.significant == (result.p_adjusted < 0.05)


def toy_table() -> pd.DataFrame:
    """Twelve neurons: two subregions, three communities, two of each type in every community."""
    return pd.DataFrame({
        "Type": ["D1", "D1", "D2", "D2"] * 3,
        "Striatal.Subregion": ["CPr"] * 8 + ["CPi"] * 4,
        "Striatal.Community": ["CPr_m"] * 4 + ["CPr_l"] * 4 + ["CPi_dm"] * 4,
        "length": [10, 20, 30, 30,   40, 44, 20, 22,   10, 12, 4, 7],
        "stems":  [5, 6, 5, 7,       4, 6, 6, 8,       5, 7, 6, 9],
    })


def test_groups_are_the_whole_table_then_each_subregion_and_community():
    result = compare_groups(toy_table(), ["length"])
    assert set(result) == {"overall", "CPr", "CPi", "CPr_m", "CPr_l", "CPi_dm"}


def test_every_group_has_one_comparison_per_feature_in_order():
    result = compare_groups(toy_table(), ["stems", "length"])
    for comparisons in result.values():
        assert [c.feature for c in comparisons] == ["stems", "length"]


def test_each_group_uses_only_its_own_neurons():
    result = compare_groups(toy_table(), ["length"])
    sizes = {name: (comparisons[0].n_d1, comparisons[0].n_d2) for name, comparisons in result.items()}
    assert sizes == {"overall": (6, 6), "CPr": (4, 4), "CPi": (2, 2), "CPr_m": (2, 2), "CPr_l": (2, 2), "CPi_dm": (2, 2)}
    # CPr_m: D1 mean 15, D2 mean 30.  CPi_dm: D1 mean 11, D2 mean 5.5.
    assert result["CPr_m"][0].percent_change == pytest.approx(100.0)
    assert result["CPi_dm"][0].percent_change == pytest.approx(-50.0)
    # CPi has one community, so the two groups hold the same neurons.
    assert result["CPi"][0] == result["CPi_dm"][0]


def test_a_group_matches_comparing_its_values_directly():
    result = compare_groups(toy_table(), ["length"])
    direct = compare("length", [40, 44], [20, 22])
    assert result["CPr_l"][0].f_statistic == pytest.approx(direct.f_statistic)
    assert result["CPr_l"][0].p_value == pytest.approx(direct.p_value)


def test_the_bonferroni_factor_is_passed_down():
    alone = compare_groups(toy_table(), ["length"], n_tests=1)["CPr_l"][0]
    assert alone.p_adjusted == alone.p_value
    adjusted = compare_groups(toy_table(), ["length"])["CPr_l"][0]
    assert adjusted.p_adjusted == pytest.approx(min(alone.p_value * 31, 1.0))


def test_a_group_with_one_type_missing_raises():
    table = toy_table()
    only_d1_in_cpi = table[(table["Striatal.Subregion"] != "CPi") | (table["Type"] == "D1")]
    with pytest.raises(ValueError):
        compare_groups(only_d1_in_cpi, ["length"])