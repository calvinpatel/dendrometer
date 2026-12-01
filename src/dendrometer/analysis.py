"""D1 vs. D2 statistics (SPEC §5, Tier 4). Pure: no reads, no writes."""

from collections.abc import Sequence

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike
from scipy import stats

from dendrometer.schema import Comparison

N_FEATURES = 31  # the paper tests 31 features, so every p-value is multiplied by 31 (SPEC D7)
ALPHA = 0.05     # an adjusted p-value below this counts as significant

TYPE_COLUMN = "Type"  # "D1" or "D2"
GROUP_COLUMNS = ("Striatal.Subregion", "Striatal.Community")
OVERALL = "overall"


def one_way_anova(a: ArrayLike, b: ArrayLike) -> tuple[float, float]:
    """One-way ANOVA of two groups of values. Returns (F statistic, p-value).

    F compares how far apart the two group means are with how much the values
    scatter inside each group. The p-value is the chance of an F at least this
    large if the two groups really had the same mean.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    n = a.size + b.size
    if a.size == 0 or b.size == 0 or n < 3:
        raise ValueError(f"need two non-empty groups and at least 3 values, got {a.size} and {b.size}")

    # 1. Between groups: how far each group's mean sits from the mean of everything,
    #    counted once per value in that group.
    grand_mean = np.concatenate([a, b]).mean()
    between = a.size * (a.mean() - grand_mean) ** 2 + b.size * (b.mean() - grand_mean) ** 2

    # 2. Within groups: how far each value sits from its own group's mean.
    within = ((a - a.mean()) ** 2).sum() + ((b - b.mean()) ** 2).sum()

    # 3. Turn each sum into an average by dividing by its degrees of freedom:
    #    (number of groups - 1) between, (number of values - number of groups) within.
    df_between = 1
    df_within = n - 2
    f = (between / df_between) / (within / df_within)

    # 4. p is the area of the F distribution to the right of f. `sf` computes that
    #    tail directly, so a p-value like 1e-40 survives; `1 - cdf` would round it to 0.
    p = stats.f.sf(f, df_between, df_within)
    return float(f), float(p)


def bonferroni(p: float, n_tests: int = N_FEATURES) -> float:
    """A p-value adjusted for running `n_tests` tests: multiplied by that number, capped at 1."""
    return min(p * n_tests, 1.0)


def percent_change(d1: ArrayLike, d2: ArrayLike) -> float:
    """How much higher (+) or lower (−) the D2 mean is than the D1 mean, in percent of the D1 mean."""
    mean_d1 = float(np.mean(d1))
    mean_d2 = float(np.mean(d2))
    return (mean_d2 - mean_d1) / mean_d1 * 100


def compare(feature: str, d1: ArrayLike, d2: ArrayLike, n_tests: int = N_FEATURES) -> Comparison:
    """Compare one feature between D1 and D2 neurons."""
    f, p = one_way_anova(d1, d2)
    p_adjusted = bonferroni(p, n_tests)
    return Comparison(
        feature=feature,
        n_d1=len(d1),
        n_d2=len(d2),
        percent_change=percent_change(d1, d2),
        f_statistic=f,
        p_value=p,
        p_adjusted=p_adjusted,
        significant=p_adjusted < ALPHA,
    )


def compare_features(table: pd.DataFrame, features: Sequence[str], n_tests: int = N_FEATURES) -> list[Comparison]:
    """Compare each feature between the D1 and D2 rows of a table, in the order given."""
    d1 = table[table[TYPE_COLUMN] == "D1"]
    d2 = table[table[TYPE_COLUMN] == "D2"]
    return [compare(feature, d1[feature], d2[feature], n_tests) for feature in features]


def compare_groups(
    table: pd.DataFrame, features: Sequence[str], n_tests: int = N_FEATURES
) -> dict[str, list[Comparison]]:
    """Compare D1 with D2 over the whole table, then inside each subregion and each community.

    Returns {group name: one Comparison per feature}. The whole table is "overall";
    the other groups are named by their subregion or community, e.g. "CPr" or "CPr_m".
    """
    slices = {OVERALL: table}
    for column in GROUP_COLUMNS:
        for name, rows in table.groupby(column):
            slices[name] = rows
    return {name: compare_features(rows, features, n_tests) for name, rows in slices.items()}