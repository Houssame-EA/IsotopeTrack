"""Spikes of the background: finding them, and following them without touching the rest of the run."""
from __future__ import annotations

import numpy as np
import pytest

from app import detection
from app import spikes as app_spikes
from app.drift import SampleSignals
from core.checks.spikes import Moment, find_spikes, points_in_piece, time_between
from core.detection.settings import default_settings, settings_hash
from processing.peak_detection import PeakDetection
from save_export.export_utils import _window_cell
from tools.parameters_table import COL_WINDOW, _display
from ui.warnings.spikes import SpikeKind, regular

STEP = 0.002
POINTS = points_in_piece(STEP)
SPIKES = ((6.1, 6.4), (30.0, 30.2), (54.0, 54.3))


def run(level=187.0, more=0.4, seconds=60.0, spikes=SPIKES, particles=0, seed=1, step=STEP):
    """A signal with a steady background that is higher in some moments, and particles of three points."""
    random, time = np.random.default_rng(seed), np.arange(int(seconds / step)) * step
    shape = np.ones(len(time))
    for start, end in spikes:
        shape[(time >= start) & (time < end)] += more
    signal = random.poisson(level * shape).astype(float)
    places = np.sort(random.choice(len(time) // 10 - 1, particles, replace=False)) * 10
    for point, part in enumerate((0.25, 0.5, 0.25)):
        signal[places + point] += random.poisson(4 * level * part + 200, particles)
    return time, signal, places


def detected(time, signal, spike_window=0, **settings):
    engine, settings = PeakDetection(), {**default_settings(), **settings, "spike_window": spike_window}
    levels = engine.calculate_thresholds_batch_safe({"28Si": signal}, {"28Si": settings})["28Si"]
    peaks = engine.find_in_signals(time, {"28Si": (signal, settings, levels)})["28Si"]
    return {(peak["left_idx"], peak["right_idx"], peak["total_counts"]) for peak in peaks}, levels


def in_spikes(peaks, spikes=SPIKES, beside=0.25):
    return {peak for peak in peaks if any(start - beside <= peak[0] * STEP < end + beside for start, end in spikes)}


@pytest.mark.parametrize("level", (0.4, 1.5, 2.5, 3.0, 4.5, 25.0, 187.0, 2800.0))
@pytest.mark.parametrize("particles", (0, 300))
@pytest.mark.parametrize("slope", (0.0, 0.5))
def test_a_background_that_is_steady_or_changes_slowly_has_no_spike(level, particles, slope):
    """Also not one of 2.5 counts, whose median is 2 in one piece and 3 in the next."""
    for seed in range(5):
        time, signal, _ = run(level, spikes=(), particles=particles, seed=seed)
        signal += np.random.default_rng(seed).poisson(level * slope * time / time[-1])
        assert find_spikes(signal, POINTS) == []


@pytest.mark.parametrize("level, more", ((187.0, 0.4), (187.0, -0.4), (30.0, 0.6), (30.0, -0.5), (1.0, 4.0)))
def test_each_spike_is_found_where_it_is(level, more):
    found = find_spikes(run(level, more, particles=200)[1], POINTS)
    assert len(found) == len(SPIKES)
    for spike, (start, end) in zip(found, SPIKES):
        assert spike.first * STEP == pytest.approx(start, abs=0.12) and (spike.last + 1) * STEP == pytest.approx(end, abs=0.12)
        assert spike.change == pytest.approx(more, rel=0.35)


def test_what_is_not_a_spike():
    assert find_spikes(run(spikes=((20.0, 28.0),))[1], POINTS) == [], "this long it is a drift"
    assert find_spikes(run(0.1, 4.0)[1], POINTS) == [], "too low to matter"
    assert find_spikes(np.full(5000, np.nan), POINTS) == [] and find_spikes(np.ones(100), POINTS) == []


def test_a_long_change_that_is_less_clear_is_found_too():
    """It is only a few counts, but it goes on for two seconds."""
    signal = run(5.0, 0.35, spikes=((30.0, 32.0),))[1]
    spike, = find_spikes(signal, POINTS)
    assert (spike.first * STEP, spike.last * STEP) == pytest.approx((30.0, 32.0), abs=0.5)


def test_a_piece_is_shorter_than_the_usual_window_at_any_dwell_time():
    assert [points_in_piece(step) for step in (0.002, 0.000204, 0.00001, 0.01)] == [50, 490, 2500, 40]
    assert max(points_in_piece(10.0 ** -power) for power in range(2, 7)) < default_settings()["window_size"]


def test_spikes_that_come_again_and_again():
    assert time_between([6.1, 92.0, 175.7, 256.4]) == pytest.approx(83.4, abs=0.1)
    assert time_between([6.1, 20.0, 175.7]) is None and time_between([6.1, 92.0]) is None
    found = [(Moment(start, start + 0.3, (), {}, (0, 1)), [("28Si", change)])
             for start, change in ((6.1, 0.4), (50.0, -0.3), (92.0, 0.3), (175.7, 0.3))]
    assert "every 85 s" in regular(found, "28Si", True) and regular(found, "28Si", False) == ""
    assert regular(found, "29Si", True) == "" and regular(found[:3], "28Si", True) == ""


@pytest.mark.parametrize("settings", (
    {}, {"method": "Gaussian"}, {"method": "Compound Poisson LogNormal"}, {"method": "Manual", "manual_threshold": 260.0},
    {"method": "Gaussian", "use_window_size": True, "window_size": 5000}))
def test_the_points_of_a_spike_are_no_particles_any_more(settings):
    time, signal, _ = run()
    before, _ = detected(time, signal, **settings)
    after, _ = detected(time, signal, POINTS, **settings)
    assert len(in_spikes(before)) >= 3 and len(in_spikes(after)) == 0


@pytest.mark.parametrize("window", ({}, {"use_window_size": True, "window_size": 5000}))
def test_the_rest_of_the_run_stays_as_it_was(window):
    time, signal, _ = run(particles=400)
    before, usual = detected(time, signal, method="Gaussian", **window)
    after, levels = detected(time, signal, POINTS, method="Gaussian", **window)
    assert before - in_spikes(before) == after - in_spikes(after)
    assert levels["LOD_counts"] == usual["LOD_counts"]
    away = np.ones(len(time), dtype=bool)
    for start, end in SPIKES:
        away &= (time < start - 0.35) | (time > end + 0.35)
    assert np.array_equal(levels["threshold"][away], np.broadcast_to(usual["threshold"], len(time))[away])
    assert (levels["threshold"] >= usual["threshold"]).all() and (levels["background"] >= usual["background"]).all()


def test_particles_in_a_spike_are_still_found_with_their_own_counts():
    time, signal, _ = run()
    places = np.array([int(start / STEP) + 40 for start, _ in SPIKES])
    for point, height in enumerate((300, 900, 300)):
        signal[places + point] += height
    peaks, _ = detected(time, signal, POINTS)
    counts = [counts for left, right, counts in peaks for place in places if left <= place + 1 <= right]
    assert len(counts) == len(places) and counts == pytest.approx([1500] * 3, rel=0.12)


def test_small_particles_are_found_where_the_background_is_lower():
    """They are below the threshold of the run, and would have too few counts."""
    time, signal, _ = run(more=-0.4, spikes=((30.0, 33.0),))
    places = np.arange(int(30.2 / STEP), int(32.8 / STEP), 100)
    for point, height in enumerate((60, 120, 60)):
        signal[places + point] += height
    before, usual = detected(time, signal, method="Gaussian")
    after, levels = detected(time, signal, POINTS, method="Gaussian")
    hit = lambda peaks: [counts for left, right, counts in peaks for place in places if left <= place + 1 <= right]
    assert len(hit(before)) < 0.1 * len(places) and len(hit(after)) > 0.9 * len(places)
    assert np.mean(hit(after)) == pytest.approx(240, rel=0.2)
    assert {peak for peak in after if not 14_800 < peak[0] < 16_700} == {peak for peak in before if not 14_800 < peak[0] < 16_700}
    assert (levels["threshold"] <= usual["threshold"]).all() and (levels["background"] <= usual["background"]).all()


def test_a_background_that_comes_back_slowly_is_followed_until_it_is_back():
    time, signal, _ = run(spikes=())
    signal = np.random.default_rng(2).poisson(187 * (1 - 0.35 * np.exp(-(time - 30) / 1.0) * (time >= 30))).astype(float)
    spike, = find_spikes(signal, POINTS)
    assert spike.last * STEP < 31.6 and spike.away[1] * STEP > 32.0, "it is counted as a spike only while it is clear"
    _, usual = detected(time, signal, method="Gaussian")
    _, levels = detected(time, signal, POINTS, method="Gaussian")
    steps = np.abs(np.diff(levels["threshold"]))[int(31 / STEP):]
    assert steps.max() < 0.05 * usual["threshold"]


def test_waves_of_the_background_do_not_stop_it():
    """Particles then end above the background. That stays so outside of the spikes, and is the same in them."""
    time, signal, _ = run(2700.0, 0.0, particles=200)
    waves = np.repeat(np.random.default_rng(5).normal(0, 120, len(time) // 25 + 1), 25)[:len(time)]
    raised = signal + waves + 900 * ((time >= 30.0) & (time < 30.5))
    flat, _ = detected(time, signal + waves, method="Gaussian")
    followed, levels = detected(time, raised, POINTS, method="Gaussian")
    away = lambda peaks: {peak[:2] for peak in peaks if not 29.6 < peak[0] * STEP < 30.9}
    assert "outside_spikes" in levels and len(away(flat) ^ away(followed)) < 0.05 * len(away(flat))
    assert len([peak for peak in followed if 30.0 < peak[0] * STEP < 30.5]) < 8


def test_a_low_background_is_followed_too():
    time, signal, _ = run(1.0, 14.0)
    before, _ = detected(time, signal)
    after, levels = detected(time, signal, POINTS)
    middle = levels["background"][int(6.2 / STEP):int(6.3 / STEP)]
    assert len(in_spikes(before)) > 5 * max(len(in_spikes(after)), 1) and middle.mean() == pytest.approx(15.0, rel=0.15)


def test_only_a_window_that_is_on_changes_the_hash():
    settings = default_settings()
    assert settings_hash({**settings, "spike_window": 0}, []) == settings_hash(settings, [])
    assert settings_hash({**settings, "spike_window": 50}, []) != settings_hash(settings, [])


def test_the_setting_is_shown_and_exported():
    settings = {**default_settings(), "spike_window": 50}
    assert _display(settings, COL_WINDOW) == "☐ spikes 50" and _window_cell(settings) == "50 (only in spikes)"
    assert _window_cell(default_settings()) == "N/A" and _window_cell({"use_window_size": True, "window_size": 800}) == "800"


@pytest.fixture
def spiked(project_window):
    """The project with spikes in one isotope of the open sample, and what the app says about them."""
    window = project_window
    sample = window.current_sample
    time = window.time_array_by_sample[sample]
    step = (time[-1] - time[0]) / (len(time) - 1)
    first = next(iter(window.data_by_sample[sample]))
    window.data_by_sample[sample][first] = run(seconds=len(time) * step + step, spikes=(), step=step)[1][:len(time)]
    detection.detect(window, detection.waiting(window))
    window.warnings.spikes.found = {sample: [
        Moment(start, start + 0.3, ((first, change),), {first: (10.0, 14.0, 10.0)}, (start - 1.5, start + 1.8))
        for start, change in ((1.0, 0.2), (2.0, 0.4), (3.0, 0.3))]}
    window.warnings.refresh()
    return window, sample, first


def test_the_warning_has_its_own_button_and_sets_only_the_short_window(spiked):
    window, sample, name = spiked
    kind = window.warnings.spikes
    assert isinstance(kind, SpikeKind) and window.warnings.board.buttons[kind].text() == "Spiked signal  3"
    one, two, three = kind.messages()
    assert (one.value, two.value, three.value) == ("+20 %", "+40 %", "+30 %") and two.fact == "at 2.0 s, for 0.3 s"
    assert "It comes every 1 s" in two.advice and not two.solved
    before = dict(window.sample_parameters[sample][name])
    two.act(None)
    settings = window.sample_parameters[sample][name]
    points = points_in_piece(SampleSignals(window).clock(sample)[1])
    assert {**settings, "alpha": 0} == {**before, "alpha": 0, "spike_window": points} and points < before["window_size"]
    assert name in [isotope.name for isotope in detection.waiting(window)[sample]]
    messages = kind.messages()
    assert all(message.solved and message.action == "Remove window" for message in messages), "one click is for all of them"
    messages[0].act(None)
    assert not window.sample_parameters[sample][name]["spike_window"]
    assert sample not in detection.waiting(window), "as before, so nothing has to be detected again"


def test_the_search_finds_the_spikes_of_one_isotope_alone(monkeypatch):
    from tests.test_drift import a_window
    time, signal, _ = run()
    table = {"28Si": signal, "29Si": run(10.0, spikes=(), seed=3)[1], "56Fe": run(2800.0, spikes=(), seed=4)[1]}
    monkeypatch.setattr(app_spikes.detection, "included", lambda window, sample: window.isotopes)
    search, source = app_spikes.SpikeSearch(), SampleSignals(a_window(time, table))
    (sample, moments), = filter(None, search.run(source))
    assert sample == "A" and [dict(moment.changes).keys() for moment in moments] == [{"28Si"}] * 3
    for moment, (start, end) in zip(moments, SPIKES):
        assert (moment.start, moment.end) == pytest.approx((start, end), abs=0.12)
        assert moment.view[0] < moment.start < moment.view[1] and max(moment.curves["28Si"]) > 230
    assert list(filter(None, search.run(source))) == [(sample, moments)], "remembered while the data are the same"


def test_spikes_of_several_isotopes_at_the_same_time_are_one_moment(monkeypatch):
    from tests.test_drift import a_window, signals
    time, table = signals(dip=(30.0, 32.0, 0.65), particles=True)
    monkeypatch.setattr(app_spikes.detection, "included", lambda window, sample: window.isotopes)
    window = a_window(time, table)
    (_, (moment,)), = filter(None, app_spikes.SpikeSearch().run(SampleSignals(window)))
    changes = dict(moment.changes)
    assert (moment.start, moment.end) == pytest.approx((30.0, 32.0), abs=0.15)
    assert set(changes) == {"23Na", "27Al", "48Ti", "56Fe"} == set(moment.curves), "197Au is too low to matter"
    assert changes["23Na"] == pytest.approx(-0.35, abs=0.04)
    window.isotopes = window.isotopes[1:]
    (_, isotopes), = app_spikes.measured(window, "A", [moment])
    assert "23Na" not in dict(isotopes), "it is not measured any more"
