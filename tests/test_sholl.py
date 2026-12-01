from pathlib import Path

import numpy as np
import pytest

from dendrometer.metrics import compute_metrics
from dendrometer.sholl import sholl_profile
from dendrometer.swc import load_swc, parse_swc

FIXTURES = sorted((Path(__file__).parents[1] / "data" / "fixtures").rglob("*.swc"))


def profile_of(text: str, step_um: float = 10.0):
    morphology, _ = parse_swc(text, "synthetic")
    return sholl_profile(morphology, step_um)


def assert_profile(profile, radii, crossings):
    np.testing.assert_allclose(profile.radii, radii)
    np.testing.assert_array_equal(profile.crossings, crossings)


STRAIGHT_STEM = """\
1 1  0 0 0 5 -1
2 3  5 0 0 1  1
3 3 15 0 0 1  2
4 3 25 0 0 1  3
5 3 35 0 0 1  4
"""

# Same stem, but with its points sitting exactly on the 10, 20 and 30 µm spheres.
STEM_ON_THE_SPHERES = """\
1 1  0 0 0 5 -1
2 3 10 0 0 1  1
3 3 20 0 0 1  2
4 3 30 0 0 1  3
"""

# Four straight stems of 35 µm, with a three-point soma.
STAR = """\
1 1   0   0 0 5 -1
2 1   0   5 0 5  1
3 1   0  -5 0 5  1
4 3  35   0 0 1  1
5 3 -35   0 0 1  1
6 3   0  35 0 1  1
7 3   0 -35 0 1  1
"""

# One stem that forks at 15 µm, between the 10 and 20 µm spheres.
FORK = """\
1 1  0   0 0 5 -1
2 3 15   0 0 1  1
3 3 35  10 0 1  2
4 3 35 -10 0 1  2
"""

# A stem that runs out to 25 µm and then doubles back to 5 µm.
HAIRPIN = """\
1 1  0 0 0 5 -1
2 3 25 0 0 1  1
3 3  5 1 0 1  2
"""


def test_straight_stem_crosses_each_sphere_once():
    assert_profile(profile_of(STRAIGHT_STEM), [10, 20, 30], [1, 1, 1])


def test_point_exactly_on_a_sphere_counts_once():
    assert_profile(profile_of(STEM_ON_THE_SPHERES), [10, 20, 30], [1, 1, 1])


def test_star_gives_one_crossing_per_stem_and_ignores_soma_points():
    assert_profile(profile_of(STAR), [10, 20, 30], [4, 4, 4])
    assert_profile(profile_of(STAR, step_um=5), [5, 10, 15, 20, 25, 30, 35], [4] * 7)


def test_fork_doubles_the_count_beyond_it():
    assert_profile(profile_of(FORK), [10, 20, 30], [1, 2, 2])


def test_a_dendrite_that_turns_back_is_counted_both_ways():
    assert_profile(profile_of(HAIRPIN), [10, 20], [2, 2])


def test_step_is_recorded_and_sets_the_radii():
    profile = profile_of(STRAIGHT_STEM, step_um=7)
    assert profile.step_um == 7
    assert_profile(profile, [7, 14, 21, 28, 35], [1, 1, 1, 1, 1])


def test_neuron_smaller_than_one_step_has_an_empty_profile():
    profile = profile_of(STRAIGHT_STEM, step_um=50)
    assert len(profile.radii) == 0
    assert len(profile.crossings) == 0


@pytest.mark.parametrize("step_um", [0, -10])
def test_step_must_be_positive(step_um):
    with pytest.raises(ValueError):
        profile_of(STRAIGHT_STEM, step_um=step_um)


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_fixture_profile_reaches_the_farthest_point(path):
    morphology = load_swc(path).morphology
    profile = sholl_profile(morphology)
    farthest = compute_metrics(morphology).max_euclidean_distance
    assert len(profile.radii) == int(farthest // 10)
    assert (profile.crossings >= 1).all()