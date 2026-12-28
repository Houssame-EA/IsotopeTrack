"""Which peaks of different isotopes belong to one particle, by the moment they arrive."""
from __future__ import annotations

import numpy as np
import pytest

from core.detection.coincidence import (
    SHORTEST_STEP,
    Peaks,
    Rule,
    centres,
    group,
    learn,
    step_of,
)
from core.detection.particles import particles_from_groups, particles_from_peaks

DWELL = 0.2044e-3
NAMES = ["107Ag", "197Au", "56Fe"]


def peaks_of(moments, width=8, counts=100.0):
    """Peaks of one sample.

    Args:
        moments (dict[int, Sequence[float]]): Centres in points, by isotope.
        width (float): Points of each peak.
        counts (float): Counts of each peak.
    """
    isotope = np.concatenate([np.full(len(at), i) for i, at in moments.items()])
    centre = np.concatenate([np.asarray(at, dtype=float) for at in moments.values()])
    first = np.floor(centre - width / 2).astype(int)
    return Peaks(isotope, first, first + width, np.full(len(centre), counts), centre)


def particles_and_strangers(real, alone, seed=0, late=-0.8, points=300_000):
    """Moments of silver and gold: some in one particle, others alone."""
    rng = np.random.default_rng(seed)
    both = rng.uniform(50, points, real)
    silver = np.concatenate((both, rng.uniform(50, points, alone)))
    gold = np.concatenate((both + rng.normal(late, 0.3, real), rng.uniform(50, points, alone)))
    return {0: silver, 1: gold}


def found_together(groups, real, first_gold):
    """How many of the real particles are together."""
    return int((groups[:real] == groups[first_gold:first_gold + real]).sum())


def test_the_centre_is_where_half_of_the_counts_have_arrived():
    signal = np.array([0, 0, 10.0, 30, 10, 0, 0, 7, 0, 5, 15])
    assert centres(signal, 0.0, [2, 7, 9], [4, 7, 10]) == pytest.approx([3, 7, 9.5 + 1 / 3])


def test_the_centre_leaves_out_the_background():
    signal = np.array([5.0, 5, 5, 25, 5, 5, 5, 5, 5])
    assert centres(signal, 5.0, [1], [8]) == pytest.approx([3])
    assert centres(signal, np.full(9, 5.0), [1], [8]) == pytest.approx([3])
    assert centres(signal, 30.0, [1], [8]) == pytest.approx([4.5])


def test_missing_points_have_no_counts():
    signal = np.array([np.nan, 4.0, np.nan, 4.0, np.nan])
    assert centres(signal, 0.0, [0], [4]) == pytest.approx([1.5], abs=0.51)
    assert len(centres(signal, 0.0, [], [])) == 0


def test_the_allowed_distance_and_the_usual_one_are_learned():
    rule = learn([peaks_of(particles_and_strangers(400, 500))], DWELL, NAMES)
    assert rule.offsets["197Au"] - rule.offsets["107Ag"] == pytest.approx(-0.8 * DWELL, rel=0.1)
    assert 0.5 * DWELL < rule.half_width < 2 * DWELL
    assert rule.pairs == 1 and not rule.apart


def test_real_particles_are_found_among_strangers():
    real, alone = 400, 500
    peaks = peaks_of(particles_and_strangers(real, alone))
    groups = group(peaks, learn([peaks], DWELL, NAMES), DWELL, NAMES)
    assert found_together(groups, real, real + alone) >= 0.97 * real
    assert len(groups) - len(set(groups.tolist())) <= 1.03 * real


@pytest.mark.parametrize("seed", range(5))
def test_a_mix_of_particles_with_one_element_is_left_alone(seed):
    peaks = peaks_of(particles_and_strangers(0, 3000, seed))
    assert learn([peaks], DWELL, NAMES) is None
    assert len(set(group(peaks, None, DWELL, NAMES).tolist())) == len(peaks)


def test_two_elements_that_meet_only_by_chance_stay_apart():
    moments = particles_and_strangers(600, 0)
    moments[2] = np.random.default_rng(5).uniform(50, 300_000, 6000)
    peaks = peaks_of(moments)
    rule = learn([peaks], DWELL, NAMES)
    assert rule.apart == {("107Ag", "56Fe"), ("197Au", "56Fe")}
    groups = group(peaks, rule, DWELL, NAMES)
    assert len(set(groups[peaks.isotope == 2]) & set(groups[peaks.isotope != 2])) == 0


def test_all_samples_teach_together():
    few = [peaks_of(particles_and_strangers(9, 20, seed)) for seed in range(12)]
    assert learn(few[:1], DWELL, NAMES) is None or learn(few[:1], DWELL, NAMES).pairs <= 1
    rule = learn(few, DWELL, NAMES)
    assert rule is not None
    assert sum(found_together(group(p, rule, DWELL, NAMES), 9, 29) for p in few) >= 0.9 * 9 * 12


@pytest.mark.parametrize("dwell", [0.05e-3, 0.8e-3, 2e-3, 10e-3])
def test_any_dwell_time(dwell):
    """In a particle of a millisecond the centres differ by less than a dwell when it is long."""
    rng = np.random.default_rng(1)
    scale = DWELL / dwell
    both = rng.uniform(50, 300_000 * scale, 300)
    moments = {0: both, 1: both + rng.normal(-0.8 * scale, max(0.3 * scale, 0.1), 300)}
    peaks = peaks_of(moments, width=max(round(8 * scale), 0))
    groups = group(peaks, learn([peaks], dwell, NAMES), dwell, NAMES)
    assert found_together(groups, 300, 300) >= 290
    assert step_of(dwell) == max(dwell, SHORTEST_STEP)


def test_a_particle_has_each_isotope_once():
    peaks = peaks_of({0: [100, 101.0], 1: [100.4]})
    groups = group(peaks, Rule(2 * DWELL, {}), DWELL, NAMES)
    assert groups[0] == groups[2] != groups[1]


def test_a_particle_is_not_longer_than_allowed():
    peaks = peaks_of({0: [100.0], 1: [101.5], 2: [103.4]})
    assert len(set(group(peaks, Rule(1.6 * DWELL, {}), DWELL, NAMES).tolist())) == 2


def test_the_pieces_of_a_weak_peak_come_back():
    """The strong peak covers both pieces of the weak one, and was not cut."""
    strong, one, other = (0, 100, 119, 5000.0, 107.0), (1, 101, 110, 60.0, 106.5), (1, 110, 116, 20.0, 113.0)
    peaks = Peaks(*(np.array(column) for column in zip(strong, one, other)))
    assert set(group(peaks, Rule(DWELL, {}), DWELL, NAMES).tolist()) == {0}
    cut = Peaks(*(np.array(column) for column in zip(
        (0, 100, 110, 5000.0, 106.0), (0, 110, 119, 4000.0, 113.5), one, other)))
    groups = group(cut, Rule(DWELL, {}), DWELL, NAMES)
    assert groups[0] == groups[2] != groups[1] == groups[3]


def test_a_rule_in_a_project():
    rule = learn([peaks_of(particles_and_strangers(400, 500))], DWELL, NAMES)
    saved = rule.to_project()
    assert Rule.from_project(saved) == rule
    assert all(type(value) is float for value in (saved["half_width"], *saved["offsets"].values()))


def test_a_sample_without_peaks():
    empty = Peaks(*(np.zeros(0, dtype=int),) * 3, *(np.zeros(0),) * 2)
    assert learn([empty], DWELL, NAMES) is None
    assert len(group(empty, Rule(DWELL, {}), DWELL, NAMES)) == 0
    assert len(particles_from_groups(np.zeros(0, dtype=int), *(np.zeros(0),) * 4, NAMES)) == 0


def test_the_table_of_the_particles():
    """As :func:`particles_from_peaks` gives it: by start, with the peaks of an isotope added up."""
    starts, ends = np.array([5.0, 1.0, 1.2, 1.4]), np.array([6.0, 2.0, 1.4, 2.2])
    isotope, counts = np.array([0, 1, 0, 0]), np.array([7.0, 1.0, 2.0, 3.0])
    table = particles_from_groups(np.array([0, 1, 1, 1]), starts, ends, isotope, counts, NAMES)
    same = particles_from_peaks(starts, ends, [NAMES[i] for i in isotope], counts, 10)
    assert table.to_dicts() == same.to_dicts()
    assert table.labels == same.labels
