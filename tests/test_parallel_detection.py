"""Samples detected at the same time give the results of detecting them in turn."""

from __future__ import annotations

import copy
import threading
import time as clock
import types

import numpy as np
import pytest

from app import detection
from core.detection.settings import default_settings
from core.model import isotopes_of
from core.model.sample import install_legacy_attributes
from processing import peak_detection as pd
from tests.test_split_shortcut import noisy

MASSES = {"Fe": [55.9349], "Ti": [47.9479], "Au": [196.9666]}


@install_legacy_attributes
class Window:
    """What detection uses of the main window; only one thread may use it."""

    def __init__(self, samples=12):
        self.owner = threading.get_ident()
        self.selected_isotopes = MASSES
        self.isotopes = isotopes_of(MASSES)
        self.peak_detector = pd.PeakDetection()
        self.saturation_filter = types.SimpleNamespace(enabled=False, forget_events=lambda: None)
        self.overlap_threshold_percentage = 75.0
        self.coincidence_method = "overlap"
        self.coincidence_rules = {}
        self._global_sigma = 0.55
        self.calibration = types.SimpleNamespace(counts_per_fg=lambda isotope: None)
        self.mass_fraction_service = types.SimpleNamespace(
            get_mass_fraction=lambda *_: 1.0, get_molecular_weight=lambda *_: 56.0, get_element_density=lambda *_: 7.9)
        self.periodic_table_info = types.SimpleNamespace(
            get_mass_by_element=lambda _: 56.0, get_density_by_element=lambda _: 7.9)
        for i in range(samples):
            name, points = f"S{i}", 3000 + 500 * (i % 4)
            self.data_by_sample[name] = {
                isotope.name: noisy(10 * i + j, points).astype(np.float32)
                for j, isotope in enumerate(self.isotopes)}
            self.time_array_by_sample[name] = np.arange(points) * 5e-5
            self.sample_parameters[name] = {
                isotope.name: {**default_settings(), "split_method": pd.AUTO_WATERSHED}
                for isotope in self.isotopes}
            self.needs_initial_detection.add(name)
        self.sample_parameters["S1"]["48Ti"]["include"] = False

    def __getattribute__(self, name):
        found = object.__getattribute__(self, name)
        assert name == "owner" or threading.get_ident() == self.owner
        return found


def found(window, samples=None):
    """Peaks, thresholds and particles of the samples, as text."""
    return {name: (repr(window.sample_detected_peaks.get(name)),
                   repr(window.element_thresholds.get(name)),
                   repr(window.sample_particle_data[name].to_dicts())
                   if name in window.sample_particle_data else None)
            for name in samples or window.samples.names()}


def detect(window, jobs=None, **options):
    return detection.detect(window, jobs or detection.waiting(window), **options)


def test_the_same_as_one_after_the_other():
    together, one_by_one = Window(), Window()
    changed, _ = detect(together)
    for sample, isotopes in detection.waiting(one_by_one).items():
        detect(one_by_one, {sample: isotopes})
    assert changed == together.samples.names() and found(together) == found(one_by_one)
    assert sum(len(peaks) for mine in together.sample_detected_peaks.values()
               for peaks in mine.values()) > 500
    assert together.sample_detected_peaks["S1"]["48Ti"] == []
    assert together.element_thresholds["S1"]["48Ti"]["method_used"] == "Excluded"
    assert detection.waiting(together) == {}


def test_a_failing_sample_does_not_stop_the_others(caplog):
    window, expected = Window(), Window()
    detect(expected)
    del window.time_array_by_sample["S3"]
    window.time_array_by_sample["S5"] = None
    done = []
    detect(window, progress=done.append)
    others = [name for name in window.samples.names() if name not in ("S3", "S5")]
    assert found(window, others) == found(expected, others)
    assert "S3" not in window.sample_detected_peaks and "S5" not in window.sample_detected_peaks
    assert list(detection.waiting(window)) == ["S3", "S5"]
    assert done[-1] == 36 and done == sorted(done)
    assert {"S3", "S5"} <= {word for record in caplog.records for word in record.getMessage().split()}


def test_a_sample_that_lost_its_time_axis_keeps_its_particles():
    window = Window(2)
    detect(window)
    before = found(window)
    del window.time_array_by_sample["S1"]
    detection.mark(window, "S1", ["56Fe"])
    detect(window)
    assert found(window) == before and list(detection.waiting(window)) == ["S1"]


def test_a_failing_isotope_keeps_its_earlier_peaks_and_waits(monkeypatch):
    window = Window(2)
    detect(window)
    before = found(window)
    peaks = window.sample_detected_peaks["S0"]["56Fe"]
    detection.mark(window, "S0", ["56Fe", "197Au"])
    whole = pd.PeakDetection.find_particles_safe

    def fails_for_iron(self, time, signal, *args, **options):
        if signal is iron:
            raise ValueError("no")
        return whole(self, time, signal, *args, **options)

    iron = window.data_by_sample["S0"]["56Fe"]
    monkeypatch.setattr(pd.PeakDetection, "find_particles_safe", fails_for_iron)
    detect(window)
    assert window.sample_detected_peaks["S0"]["56Fe"] is peaks and found(window) == before
    assert {sample: [isotope.name for isotope in isotopes]
            for sample, isotopes in detection.waiting(window).items()} == {"S0": ["56Fe"]}


def test_several_samples_run_at_once(monkeypatch):
    monkeypatch.setattr(detection.os, "cpu_count", lambda: 5)
    running, most, lock = [0], [0], threading.Lock()

    def slow(self, time, searches):
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        clock.sleep(0.05)
        with lock:
            running[0] -= 1
        return {name: [] for name in searches}

    monkeypatch.setattr(pd.PeakDetection, "find_in_signals", slow)
    window = Window()
    detect(window)
    assert detection.waiting(window) == {} and 2 <= most[0] <= 4


def test_the_window_can_be_drawn_during_a_long_search(monkeypatch):
    monkeypatch.setattr(pd.PeakDetection, "find_in_signals",
                        lambda self, time, searches: clock.sleep(0.4) or {})
    window, calls = Window(2), []
    detect(window, {"S0": window.isotopes}, progress=lambda done: calls.append(clock.monotonic()))
    assert len(calls) >= 5 and max(np.diff(calls)) < 0.3


@pytest.mark.parametrize("stop_after", [1, 4])
def test_stopping_early_leaves_no_thread_behind(stop_after):
    before = threading.active_count()

    def stop(done):
        if done >= 3 * stop_after:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        detect(Window(), progress=stop)
    assert threading.active_count() == before


def test_the_signals_are_not_changed():
    window = Window(4)
    window._exclusion_regions_by_sample["S0"] = [
        {"bounds": (0.02, 0.05), "scope": "sample", "element_key": None}]
    before = copy.deepcopy(window.data_by_sample)
    detect(window)
    for sample, signals in before.items():
        for isotope, signal in signals.items():
            assert np.array_equal(window.data_by_sample[sample][isotope], signal)
