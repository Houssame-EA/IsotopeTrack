"""Where a particle ends when the background goes up and down."""
from __future__ import annotations

import numpy as np
import pytest

from core.detection.background import dwell_of, ends_of
from core.detection.points import integrated_points
from processing.peak_detection import PeakDetection

DWELL, POINTS = 0.002, 60_000
COUNTS = 60.0


def run(level, dwell=DWELL, points=POINTS, seed=0):
    """A signal with 300 particles of 60 counts, each in one or two points.

    Args:
        level (callable): The background in counts at a time in seconds.
    """
    rng, time = np.random.default_rng(seed), np.arange(points) * dwell
    signal = rng.poisson(level(time) * np.ones(points)).astype(np.float32)
    places = np.arange(1, 301) * (points // 302)
    signal[places] += rng.poisson(COUNTS, 300)
    return time, signal, places


def detected(time, signal, **settings):
    engine = PeakDetection()
    settings = {"method": "Automatic", "min_continuous": 1, **settings}
    levels = engine.calculate_thresholds_batch_safe({"27Al": signal}, {"27Al": settings})["27Al"]
    return engine.find_in_signals(time, {"27Al": (signal, settings, levels)})["27Al"], levels


@pytest.mark.parametrize("level", [
    lambda t: 7.5 + 5 * np.sin(t / 3), lambda t: 4 + 8 * t / t[-1], lambda t: 6 + 8 * (np.sin(7 * t) > 0.8)],
    ids=["waves", "rising", "short rises"])
def test_the_background_and_the_threshold_stay_flat_and_particles_get_fewer_counts_of_the_waves(level):
    time, signal, _ = run(level)
    peaks, levels = detected(time, signal)
    assert np.ndim(levels["background"]) == np.ndim(levels["threshold"]) == 0
    before = PeakDetection().find_particles_safe(time, signal, levels["background"], levels["threshold"])
    error, old = (np.mean([peak["total_counts"] for peak in found]) / COUNTS - 1 for found in (peaks, before))
    assert old > 0.1 and abs(error) < 0.7 * old


@pytest.mark.parametrize("counts, dwell, points", [(7.5, 0.002, 60_000), (0.2, 5e-5, 1_000_000), (300.0, 0.002, 60_000)])
def test_a_steady_background_changes_nothing(counts, dwell, points):
    for seed in range(3):
        time, signal, _ = run(lambda t: counts, dwell, points, seed)
        peaks, levels = detected(time, signal)
        assert peaks == PeakDetection().find_particles_safe(
            time, signal, levels["background"], levels["threshold"], min_continuous_points=1)


def test_what_was_not_measured_is_left_out():
    time, signal, _ = run(lambda t: 7.5 + 5 * np.sin(t / 3))
    signal[1000:1500] = np.nan
    ends = ends_of(signal, 7.5, 35.0, DWELL)
    assert np.isfinite(ends).all() and set(np.unique(ends)) == {7.5, 35.0}


@pytest.mark.parametrize("signal", [np.zeros(0), np.full(50, 100.0), np.full(5000, 100.0), np.full(5000, np.nan),
                                    np.zeros(5000)])
def test_signals_without_enough_background_end_at_it(signal):
    assert ends_of(signal, 10.0, 50.0, DWELL) is None


def test_with_a_window_the_background_and_the_threshold_move_together():
    time, signal, _ = run(lambda t: 7.5 + 5 * np.sin(t / 3))
    peaks, levels = detected(time, signal, use_window_size=True, window_size=500)
    background, threshold = levels["background"], levels["threshold"]
    assert np.ptp(background) > 7 and np.corrcoef(background, threshold)[0, 1] > 0.99
    assert np.mean([peak["total_counts"] for peak in peaks]) == pytest.approx(COUNTS, rel=0.1)


def test_the_plot_shows_the_same_background_and_points(project_window):
    from app import detection
    from app.signals import trace_of
    window = project_window
    sample = window.current_sample
    time, signal, _ = run(lambda t: 7.5 + 5 * np.sin(t / 3))
    window.time_array_by_sample[sample] = time
    window.data_by_sample[sample]["56Fe"] = signal
    iron = window.isotope_named("56Fe")
    detection.detect(window, {sample: [iron]})
    trace = trace_of(window, sample, iron)
    assert np.ndim(trace.background) == np.ndim(trace.threshold) == 0
    points = integrated_points(trace.signal, trace.peaks, trace.background, trace.threshold)
    counts = (trace.signal - trace.background)[points].sum()
    assert counts == pytest.approx(sum(float(peak["total_counts"]) for peak in trace.peaks), rel=0.02)


def test_transport_rate_uses_it_too():
    from calibration_methods.te_detection import detect_sample
    from core.detection.settings import default_settings
    time, signal, _ = run(lambda t: 7.5 + 5 * np.sin(t / 3))
    found = detect_sample(PeakDetection(), signal, time, {**default_settings(), "method": "Automatic"})
    assert np.ndim(found["lambda_bkgd"]) == 0
    assert [peak["total_counts"] for peak in found["particles"]] == pytest.approx(
        [peak["total_counts"] for peak in detected(time, signal)[0]])


def test_the_dwell_time():
    assert dwell_of(np.arange(10) * 0.5) == 0.5 and dwell_of(None) == dwell_of(np.zeros(1)) == 0.0


def waving(size=6000.0, level=2700.0, waves=120.0, noise=95.0, points=60_000, seed=3):
    """A high background with waves of about 20 points, like 56Fe, and narrow particles of the same size."""
    random = np.random.default_rng(seed)
    slow = np.convolve(random.standard_normal(points), np.ones(20), "same")
    signal = level + waves * slow / slow.std() + noise * random.standard_normal(points)
    tops = np.arange(200, points - 200, 150)
    for beside, share in enumerate((0.1, 0.45, 0.3, 0.1, 0.05)):
        signal[tops - 1 + beside] += size * share
    return np.arange(points) * 0.002, signal.astype(np.float32), tops


def counts_at(peaks, tops):
    """The counts of the peak at each of some points; the points without one are left out."""
    starts = np.array([peak["left_idx"] for peak in peaks])
    own = [peaks[place] for place in np.searchsorted(starts, tops, "right") - 1]
    return np.array([peak["total_counts"] for peak, top in zip(own, tops) if peak["right_idx"] >= top])


def found_in(time, signal, threshold=3600.0, **more):
    """The peaks of a signal with a background of 2700."""
    ends = ends_of(signal, 2700.0, threshold, dwell_of(time))
    return [peak for peak in PeakDetection().find_particles_safe(time, signal, 2700.0, threshold,
                                                                 **{"ends": ends, **more}) if peak]


def test_a_particle_on_a_wave_does_not_get_the_counts_of_the_wave():
    time, signal, tops = waving()
    with_waves, own = (counts_at(found_in(time, signal, **more), tops).mean() / 6000 - 1 for more in ({"ends": None}, {}))
    assert with_waves > 0.08 and abs(own) < 0.04


def test_noise_alone_is_no_wave():
    time, signal, _ = waving(waves=0.0)
    assert ends_of(signal, 2700.0, 3600.0, 0.002) is None


@pytest.mark.parametrize("background", [0.0, 4.0])
def test_a_low_background_has_no_waves_that_matter(background):
    _, signal, _ = waving()
    assert ends_of(signal - 2700 + background, background, 900.0, 0.002) is None


def test_wide_particles_keep_their_tails():
    """A tail that is close to the peak belongs to it, also where it is as low as the waves."""
    time, signal, _ = waving(size=0.0)
    time = time / 20
    tail = 4000 * np.exp(-np.arange(12) / 3.0)
    tops = np.arange(300, len(signal) - 300, 300)
    for beside, counts in enumerate(tail):
        signal[tops + beside] += counts
    assert abs(counts_at(found_in(time, signal), tops).mean() / tail.sum() - 1) < 0.06


@pytest.mark.parametrize("method", ["Midpoint", "Threshold"])
def test_the_other_methods_stay_as_they_are(method):
    time, signal, _ = waving()
    peaks = [found_in(time, signal, integration_method=method, **more) for more in ({}, {"ends": None})]
    assert peaks[0] == peaks[1]


def test_waves_around_a_background_that_follows_a_window():
    time, signal, tops = waving()
    level, threshold = np.full(len(signal), 2700.0), np.full(len(signal), 3600.0)
    ends = ends_of(signal, level, threshold, 0.002)
    peaks = PeakDetection().find_particles_safe(time, signal, level, threshold, ends=ends)
    assert abs(counts_at([peak for peak in peaks if peak], tops).mean() / 6000 - 1) < 0.05
