"""The end of the linear range of an isotope, found in the sample itself."""
from __future__ import annotations

import numpy as np
import pytest

from core.checks.linear_range import (
    STILL_COUNTED,
    counted,
    find_linear_range,
    isotopes_to_compare,
    sharpness_at,
    usable_isotopes,
)

MASSES = (62.930, 64.928)


def a_run(end, largest=3000.0, ratio=0.45, background=(2.0, 1.0), particles=3000, seed=0):
    """Signals of an isotope that the detector counts up to *end*, and of a rarer one.

    Args:
        end (float): The most counts of a point; infinity for a perfect detector.
        largest (float): Highest point of the largest particle, in real counts.
        ratio (float): Counts of the rarer isotope over the other one.
        background (tuple[float, float]): Counts of both between the particles.
        particles (int): How many there are.
        seed (int): Start of the random numbers.
    """
    rng = np.random.default_rng(seed)
    real = np.zeros(particles * 30)
    heights = 30 * (largest / 30) ** (rng.random(particles) ** 2.0)
    for step, part in enumerate((0.2, 0.7, 1.0, 0.6, 0.15)):
        real[10 + step::30] = heights * part
    see = lambda values: values if np.isinf(end) else counted(values, end)
    return [rng.poisson(see(real * part) + level).astype(np.float32)
            for part, level in zip((1.0, ratio), background)]


def limit_of(run):
    return find_linear_range(run[0], run[1:], MASSES[0], [MASSES[1]])


@pytest.mark.parametrize("end", (500.0, 1200.0))
@pytest.mark.parametrize("seed", range(3))
def test_the_limit_is_where_five_percent_are_lost(end, seed):
    found = limit_of(a_run(end, seed=seed))
    real = np.linspace(1, 3 * end, 5000)
    right = counted(real, end)[np.argmax(counted(real, end) < STILL_COUNTED * real)]
    assert found.limit == pytest.approx(right + 2.0, rel=0.06), "with the background of 2 counts"
    assert found.error < 0.05 and found.particles > 50
    assert len(found.expected) == len(found.measured)


def test_long_points_lose_counts_earlier():
    """A point of 2 ms holds a whole particle; the curve of short points gave limits that were 1.5 to 1.9 times too high."""
    rng, end = np.random.default_rng(1), 3000.0
    real = np.zeros(90_000)
    real[10::30] = 30 * (12_000 / 30) ** (rng.random(3000) ** 2.0)
    run = [rng.poisson(counted(real * part, end, sharpness_at(2.0)) + 2.0).astype(np.float32) for part in (1.0, 0.45)]
    grid = np.linspace(1, end, 5000)
    seen = counted(grid, end, sharpness_at(2.0))
    right = seen[np.argmax(seen < STILL_COUNTED * grid)] + 2.0
    long, short = (find_linear_range(run[0], run[1:], MASSES[0], [MASSES[1]], dwell=dwell) for dwell in (2.0, 0.2))
    assert long.limit == pytest.approx(right, rel=0.06)
    assert short is None or short.limit > 1.3 * right


def test_the_curve_depends_on_the_dwell_time_only():
    assert sharpness_at() == sharpness_at(0.05) == sharpness_at(0.2044) == 3.5
    assert 2.2 < sharpness_at(0.5) < 2.5 and sharpness_at(2.0) == 2.2


@pytest.mark.parametrize("seed", range(8))
def test_a_perfect_detector_has_no_limit(seed):
    assert limit_of(a_run(np.inf, seed=seed)) is None


@pytest.mark.parametrize("seed", range(8))
def test_small_particles_do_not_show_a_limit(seed):
    assert limit_of(a_run(2000.0, largest=600.0, seed=seed)) is None


def test_several_rarer_isotopes_and_a_high_background():
    first, second = a_run(700.0, ratio=0.4, background=(40.0, 10.0)), a_run(700.0, ratio=0.2, seed=0)
    found = find_linear_range(first[0], [first[1], second[1]], 55.935, [53.940, 56.935])
    assert found.limit - 40 == pytest.approx(limit_of(a_run(700.0)).limit - 2, rel=0.08)


def test_time_that_is_left_out_does_not_count():
    run = a_run(500.0)
    alone = limit_of(run)
    for signal in run:
        signal[:30_000] = np.nan
    found = limit_of(run)
    assert found.particles < alone.particles and found.limit == pytest.approx(alone.limit, rel=0.08)
    assert limit_of([np.full(1000, np.nan), np.full(1000, np.nan)]) is None


def test_nothing_to_compare_with():
    own, _ = a_run(500.0)
    assert find_linear_range(own, [], 196.967, []) is None
    assert find_linear_range(np.zeros(0), [np.zeros(0)], *MASSES[:1], [MASSES[1]]) is None
    assert find_linear_range(np.zeros(500), [np.zeros(500)], MASSES[0], [MASSES[1]]) is None


def test_isotopes_that_share_their_mass_are_not_used():
    table = {
        "Fe": [(54, 53.94, 0.0585), (56, 55.93, 0.9175), (57, 56.94, 0.0212), (58, 57.93, 0.0028)],
        "Ni": [(58, 57.94, 0.6808), (60, 59.93, 0.2622), (61, 60.93, 0.0114)],
        "Cr": [(52, 51.94, 0.8379), (54, 53.94, 0.0237)],
        "Ag": [(107, 106.91, 0.5184), (109, 108.90, 0.4816)],
        "Au": [(197, 196.97, 1.0)],
    }
    usable = usable_isotopes(table)
    whole = lambda symbol: [round(one[0]) for one in usable[symbol]]
    assert whole("Fe") == [56, 54, 57], "58 is mostly nickel"
    assert whole("Cr") == [52], "54 is mostly iron"
    masses, natural = isotopes_to_compare(usable["Ni"])
    assert [round(mass) for mass in masses] == [60, 61], "much iron would bring 58Fe"
    assert natural == pytest.approx(0.0114 / 0.2622)
    for symbol in ("Ag", "Au"):
        assert isotopes_to_compare(usable[symbol]) == ([], 0.0)
    assert isotopes_to_compare([]) == ([], 0.0)


def test_a_ratio_that_is_not_natural_is_another_element():
    own, rarer = a_run(500.0, ratio=0.45)
    look = lambda natural: find_linear_range(own, [rarer], MASSES[0], [MASSES[1]], natural)
    assert look(0.45).limit == look(0.35).limit == look(None).limit
    assert look(1.2) is None and look(0.15) is None


def test_the_limit_of_another_isotope_of_the_element():
    found = limit_of(a_run(500.0))
    assert found.limit_at(MASSES[0]) == found.limit < found.limit_at(MASSES[1]) < 1.02 * found.limit
