"""D1 vs. D2 statistics (SPEC §5, Tier 4). Pure: no reads, no writes."""

import numpy as np
from numpy.typing import ArrayLike
from scipy import stats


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