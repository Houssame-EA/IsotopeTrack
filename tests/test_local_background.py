"""The background that follows the signal, for particles on a background that goes up and down."""
from __future__ import annotations

import numpy as np
import pytest

from core.detection.background import dwell_of, local_background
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
def test_particles_have_only_their_own_counts(level):
    time, signal, places = run(level)
    peaks, levels = detected(time, signal)
    assert levels["local_background"] and np.ndim(levels["background"]) == 0
    counts = {int(np.round(peak["peak_time"] / DWELL)): peak["total_counts"] for peak in peaks}
    mine = np.array([counts[place] for place in places if place in counts])
    assert len(mine) > 270 and mine.mean() == pytest.approx(COUNTS, rel=0.12)
    lengths = np.array([peak["right_idx"] - peak["left_idx"] + 1 for peak in peaks])
    assert np.percentile(lengths, 99) < 20
    engine = PeakDetection()
    before = engine.find_particles_safe(time, signal, levels["background"], levels["threshold"])
    assert np.mean([peak["total_counts"] for peak in before]) > 1.12 * mine.mean()


@pytest.mark.parametrize("counts, dwell, points", [(7.5, 0.002, 60_000), (0.2, 5e-5, 1_000_000), (300.0, 0.002, 60_000)])
def test_a_steady_background_changes_nothing(counts, dwell, points):
    for seed in range(3):
        time, signal, _ = run(lambda t: counts, dwell, points, seed)
        peaks, levels = detected(time, signal)
        assert levels["local_background"] is False
        assert peaks == PeakDetection().find_particles_safe(
            time, signal, levels["background"], levels["threshold"], min_continuous_points=1)


def test_only_the_part_that_differs_gets_another_level():
    time, signal, _ = run(lambda t: np.where((t > 40) & (t < 60), 14.0, 7.0))
    level = local_background(signal, 7.0, 45.0, DWELL)
    assert level[(time > 45) & (time < 55)].mean() == pytest.approx(14 + 7 - signal[signal < 45].mean(), abs=0.4)
    assert np.ptp(level[time < 30]) < 1.0
    assert (level >= 0).all()


def test_what_was_not_measured_is_left_out():
    time, signal, _ = run(lambda t: 7.5 + 5 * np.sin(t / 3))
    signal[1000:1500] = np.nan
    level = local_background(signal, 7.5, 35.0, DWELL)
    assert np.isfinite(level).all() and np.ptp(level) > 7


@pytest.mark.parametrize("signal", [np.zeros(0), np.full(50, 100.0), np.full(5000, 100.0), np.full(5000, np.nan),
                                    np.zeros(5000)])
def test_signals_without_enough_background_keep_their_own(signal):
    assert local_background(signal, 1.0, 5.0, DWELL) == 1.0


def test_a_window_that_the_user_chose_is_kept():
    time, signal, _ = run(lambda t: 7.5 + 5 * np.sin(t / 3))
    _, levels = detected(time, signal, use_window_size=True, window_size=500)
    assert np.ndim(levels["background"]) == 1 and "local_background" not in levels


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
    assert np.ptp(trace.background) > 7 and np.ndim(window.element_thresholds[sample]["56Fe"]["background"]) == 0
    points = integrated_points(trace.signal, trace.peaks, trace.background, trace.threshold)
    counts = (trace.signal - trace.background)[points].sum()
    assert counts == pytest.approx(sum(float(peak["total_counts"]) for peak in trace.peaks), rel=0.02)


def test_transport_rate_uses_it_too():
    from calibration_methods.te_detection import detect_sample
    from core.detection.settings import default_settings
    time, signal, _ = run(lambda t: 7.5 + 5 * np.sin(t / 3))
    found = detect_sample(PeakDetection(), signal, time, {**default_settings(), "method": "Automatic"})
    assert np.ptp(found["lambda_bkgd"]) > 7
    assert np.median([peak["total_counts"] for peak in found["particles"]]) == pytest.approx(COUNTS, rel=0.1)


def test_the_dwell_time():
    assert dwell_of(np.arange(10) * 0.5) == 0.5 and dwell_of(None) == dwell_of(np.zeros(1)) == 0.0
