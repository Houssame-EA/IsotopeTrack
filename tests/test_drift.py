"""Drift of the background: finding it, and letting the detection follow it."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from app import drift as app_drift
from core.checks.drift import (
    MOMENT_WINDOW_S,
    SLOW_WINDOW_S,
    Levels,
    background_levels,
    find_drift,
    find_moments,
    points_in_piece,
)

STEP = 0.002
NAMES = ("23Na", "27Al", "48Ti", "56Fe", "197Au")
MEANS = (320.0, 40.0, 6.0, 12.0, 0.05)


def signals(seconds=60, dip=None, slope=0.0, isotopes=NAMES, particles=False, seed=1):
    """Random signals with a background, that goes down in a moment or all the time.

    Args:
        seconds (float): Length of the run.
        dip (tuple[float, float, float] | None): Start, end and the part that is left.
        slope (float): Change from the start to the end, −0.4 for 40 % less.
        isotopes (tuple[str, ...]): The isotopes.
        particles (bool): A peak of three points every 100 points.
        seed (int): Start of the random numbers.
    """
    rng, points = np.random.default_rng(seed), int(seconds / STEP)
    time = np.arange(points) * STEP
    shape = 1 + slope * time / seconds
    if dip:
        shape = np.where((time >= dip[0]) & (time < dip[1]), dip[2], shape)
    table = {}
    for name, mean in zip(NAMES, MEANS):
        if name in isotopes:
            table[name] = rng.poisson(mean * shape).astype(float)
            if particles:
                for point in range(3):
                    table[name][50 + point::100] += 200
    return time, table


def found(time, table):
    points = points_in_piece(STEP)
    rows = np.stack([background_levels(signal, points) for signal in table.values()])
    return find_drift(Levels(tuple(table), rows, points * STEP, float(time[0])))


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("particles", (False, True))
def test_a_steady_background_is_no_drift(seed, particles):
    assert found(*signals(seed=seed, particles=particles)) == []


@pytest.mark.parametrize("particles", (False, True))
def test_a_moment_with_less_background_is_found(particles):
    drift, = found(*signals(dip=(30.0, 32.0, 0.65), particles=particles))
    assert not drift.slow and drift.window_s == MOMENT_WINDOW_S
    assert drift.start == pytest.approx(30.0, abs=0.3) and drift.end == pytest.approx(32.0, abs=0.3)
    changes = dict(drift.changes)
    assert changes["23Na"] == pytest.approx(-0.35, abs=0.04)
    assert "197Au" not in changes, "its background is too low to matter"
    assert set(drift.curves) == set(changes)
    assert drift.view[0] < drift.start and drift.view[1] > drift.end


def test_a_slow_change_is_found():
    drift, = found(*signals(slope=-0.5))
    assert drift.slow and drift.window_s == SLOW_WINDOW_S
    assert dict(drift.changes)["23Na"] < -0.3


def test_one_isotope_alone_is_not_enough_among_several():
    time, table = signals()
    _, other = signals(dip=(30.0, 32.0, 0.5))
    table["23Na"] = other["23Na"]
    assert found(time, table) == []


def test_a_single_measured_isotope_is_looked_at_too():
    assert len(found(*signals(dip=(30.0, 32.0, 0.6), isotopes=("23Na",)))) == 1
    assert found(*signals(isotopes=("23Na",))) == []


def test_short_or_empty_signals_are_no_problem():
    assert found(*signals(seconds=1)) == []
    levels = background_levels(np.full(1000, np.nan), 100)
    assert np.isnan(levels).all()
    assert find_drift(Levels(("23Na",), levels[None], 0.2)) == []


def a_window(time, table, exclusions=None):
    """What the search needs of a main window, with one sample."""
    isotopes = [SimpleNamespace(name=name) for name in table]
    return SimpleNamespace(
        data_by_sample={"A": table}, time_array_by_sample={"A": time},
        sample_parameters={"A": {name: {"include": True} for name in table}},
        _exclusion_regions_by_sample=exclusions or {}, isotopes=isotopes, current_sample="A")


@pytest.fixture
def search(monkeypatch):
    """A search in windows of :func:`a_window`."""
    monkeypatch.setattr(app_drift.detection, "included", lambda window, sample: window.isotopes)
    looker = app_drift.DriftSearch()
    return lambda window: [(sample, drift) for sample, drifts in filter(None, looker.run(app_drift.SampleSignals(window)))
                           for drift in drifts]


def test_the_search_goes_through_a_project(search):
    window = a_window(*signals(dip=(30.0, 32.0, 0.65)))
    (sample, drift), = search(window)
    assert sample == "A" and drift.start == pytest.approx(30.0, abs=0.3)
    assert search(window) == [(sample, drift)]
    _, steady = signals(seed=2)
    window.data_by_sample["A"] = {**steady, "23Na": window.data_by_sample["A"]["23Na"]}
    assert search(window) == [], "other data are looked at again, also when only some are new"


def test_the_open_sample_comes_first(monkeypatch):
    time, table = signals(seconds=10)
    window = a_window(time, table)
    window.data_by_sample = dict.fromkeys("ABC", table)
    window.time_array_by_sample = dict.fromkeys("ABC", time)
    window.current_sample = "C"
    monkeypatch.setattr(app_drift.detection, "included", lambda window, sample: window.isotopes)
    order = []
    for done in filter(None, app_drift.DriftSearch().run(app_drift.SampleSignals(window))):
        order.append(done[0])
        window.current_sample = "B"
    assert order == ["C", "B", "A"]


def test_time_that_the_user_leaves_out_does_not_count(search):
    time, table = signals(dip=(30.0, 32.0, 0.65))
    regions = [{"bounds": (29.5, 32.5), "scope": "sample", "element_key": None}]
    window = a_window(time, table)
    assert len(search(window)) == 1
    window._exclusion_regions_by_sample = {"A": regions}
    assert search(window) == []


def test_an_isotope_with_a_short_window_follows_already(search):
    window = a_window(*signals(dip=(30.0, 32.0, 0.65)))
    (_, drift), = search(window)
    assert {"23Na", "27Al"} <= set(app_drift.not_followed(window, "A", drift))
    window.sample_parameters["A"]["23Na"].update(use_window_size=True, window_size=500)
    window.sample_parameters["A"]["27Al"].update(use_window_size=True, window_size=5000)
    names = app_drift.not_followed(window, "A", drift)
    assert "23Na" not in names and "27Al" in names, "5,000 points are too slow for a moment"
    window.isotopes.pop(0)
    assert "23Na" not in dict(app_drift.measured(window, "A", drift)), "it is not measured any more"


def test_a_moving_window_can_be_taken_back(search, monkeypatch):
    window = a_window(*signals(dip=(30.0, 32.0, 0.65)))
    (_, drift), = search(window)
    settings = window.sample_parameters["A"]
    monkeypatch.setattr(app_drift.detection, "change_settings",
                        lambda window, sample, name, values: settings[name].update(values))
    settings["27Al"].update(use_window_size=True, window_size=5000)
    before = app_drift.follow(window, "A", drift)
    assert app_drift.not_followed(window, "A", drift) == []
    assert settings["23Na"]["window_size"] == settings["27Al"]["window_size"] == 500
    app_drift.stop_following(window, "A", drift, before)
    assert not settings["23Na"]["use_window_size"]
    assert settings["27Al"]["use_window_size"] and settings["27Al"]["window_size"] == 5000
    app_drift.follow(window, "A", drift)
    app_drift.stop_following(window, "A", drift, {})
    assert not settings["27Al"]["use_window_size"], "nothing is known from before, so it is off"


@pytest.mark.parametrize("level", [2.0, 4.0])
@pytest.mark.parametrize("trend", [0.0, 1.0])
def test_one_isotope_alone_does_not_jump_by_a_count(level, trend):
    """The median of a few counts goes from one whole number to the next."""
    points = 40_000
    for seed in range(10):
        signal = np.random.default_rng(seed).poisson(level * (1 + trend * np.arange(points) / points))
        found = background_levels(signal.astype(np.float32), 250)
        assert not find_moments(Levels(("197Au",), found[None], 0.25))
    signal[20_000:22_000] //= 3
    (moment,) = find_moments(Levels(("197Au",), background_levels(signal.astype(np.float32), 250)[None], 0.25))
    assert moment.start == pytest.approx(20, abs=0.5)
