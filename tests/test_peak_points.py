"""The points that a plot marks as belonging to a peak are those the detection used."""
from __future__ import annotations

import numpy as np
import pytest

from core.detection.points import highest_points, integrated_points, peaks_in
from processing.peak_detection import INTEGRATION_METHODS, PeakDetection


def one_by_one(signal, peaks, background, threshold):
    """The same points, looked up peak after peak."""
    summed, highest = [], []
    for peak in peaks:
        start, end = peak["left_idx"], min(peak["right_idx"] + 1, len(signal))
        low, high = (np.broadcast_to(level, signal.shape)[start:end]
                     for level in (background, threshold))
        level = {"Threshold": high, "Midpoint": (low + high) / 2}.get(
            peak.get("integration_method"), low)
        summed += np.arange(start, end)[signal[start:end] > level].tolist()
        highest.append(start + int(np.argmax(signal[start:end])))
    return summed, highest


@pytest.mark.parametrize("per_point", [False, True])
def test_the_points_of_many_peaks(per_point):
    """All peaks at once give what one after the other gives, with every integration method."""
    rng = np.random.default_rng(4)
    for size in (1, 7, 300):
        signal = rng.poisson(3, size).astype(np.float32)
        shape = size if per_point else ()
        background, threshold = rng.uniform(0, 3, shape), rng.uniform(3, 6, shape)
        peaks = [None, *({"left_idx": int(start), "right_idx": int(start + rng.integers(0, 9)),
                          "integration_method": str(rng.choice(INTEGRATION_METHODS))}
                         for start in rng.integers(0, size + 5, 60))]
        inside = peaks_in(signal, peaks)
        assert 0 < len(inside) and all(peak["left_idx"] < size for peak in inside)
        summed, highest = one_by_one(signal, inside, background, threshold)
        assert integrated_points(signal, inside, background, threshold).tolist() == summed
        assert highest_points(signal, inside).tolist() == highest


def test_a_signal_without_peaks_has_no_points():
    """Also when nothing was detected at all."""
    signal = np.zeros(5)
    for peaks in (None, [], [None]):
        assert peaks_in(signal, peaks) == []
    assert len(integrated_points(signal, [], 1.0, 2.0)) == len(highest_points(signal, [])) == 0


def test_a_blanked_point_is_not_the_highest():
    """The instrument blanks a point by leaving out its value."""
    signal = np.array([1.0, np.nan, 5.0, 2.0])
    assert highest_points(signal, [{"left_idx": 0, "right_idx": 3}]).tolist() == [2]


@pytest.mark.parametrize("method", INTEGRATION_METHODS)
def test_the_marked_points_add_up_to_the_counts(method):
    """The counts above the level, summed over the marked points, are those of the particle."""
    rng = np.random.default_rng(8)
    signal = rng.poisson(2.0, 5000).astype(float)
    for shift, counts in enumerate((40, 90, 60)):
        signal[100 + shift::250] += counts
    time = np.arange(len(signal)) * 1e-4
    particles = PeakDetection().find_particles(
        time, signal, 2.0, 15.0, min_continuous_points=1, integration_method=method,
        split_method="No Splitting")
    assert len(particles) == 20
    for particle in particles:
        level = {"Threshold": 15.0, "Midpoint": 8.5}.get(method, 2.0)
        summed = integrated_points(signal, [particle], 2.0, 15.0)
        assert np.sum(signal[summed] - level) == pytest.approx(particle["total_counts"])
        assert signal[highest_points(signal, [particle])] == [particle["max_height"]]
