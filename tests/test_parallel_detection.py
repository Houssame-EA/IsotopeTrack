"""Samples detected at the same time give the results of detecting them in turn."""

from __future__ import annotations

import copy
import threading
import time as clock

import numpy as np
import pytest

from processing import peak_detection as pd
from tests.test_split_shortcut import noisy

MASSES = {55.9349: "Fe", 47.9479: "Ti", 196.9666: "Au"}
PARAMS = {"method": "Automatic", "split_method": pd.AUTO_WATERSHED, "integration_method": "Background",
          "min_continuous": 1, "sigma": 0.55, "alpha": 1e-6, "valley_ratio": 0.5, "include": True}


class Window:
    """What detection reads from the main window; only one thread may use it."""

    def __init__(self, samples=12):
        self.owner = threading.get_ident()
        self.names = [f"S{i}" for i in range(samples)]
        self.data_by_sample = {
            s: {m: noisy(10 * i + j, 3000 + 500 * (i % 4)).astype(np.float32)
                for j, m in enumerate(MASSES)} for i, s in enumerate(self.names)}
        self.time_array_by_sample = {
            s: np.arange(len(d[55.9349])) * 5e-5 for s, d in self.data_by_sample.items()}
        self.sample_parameters = {
            s: {f"{e}-{m:.4f}": dict(PARAMS) for m, e in MASSES.items()} for s in self.names}
        self.sample_parameters["S1"]["Ti-47.9479"]["include"] = False
        self.changes = {s: [(e, m, f"{e}-{m:.4f}", "changed") for m, e in MASSES.items()]
                        for s in self.names}

    def find_closest_isotope(self, mass, data):
        assert threading.get_ident() == self.owner
        return min(data, key=lambda m: abs(m - mass))

    def get_formatted_label(self, key):
        assert threading.get_ident() == self.owner
        return key


def detect(window):
    return dict(pd.PeakDetection()._detect_samples(window, window.changes))


def test_same_results_in_the_same_order():
    window = Window()
    together = detect(window)
    detector = pd.PeakDetection()
    single = {s: detector.process_sample_incremental(window, s, c) for s, c in window.changes.items()}
    assert list(together) == window.names
    assert repr(together) == repr(single)
    assert sum(len(p) for r in together.values() for p in r["detected_peaks_updates"].values()) > 500
    assert together["S1"]["threshold_updates"]["Ti-47.9479"]["method_used"] == "Excluded"


def test_a_failing_sample_does_not_stop_the_others():
    window = Window()
    expected = detect(window)
    del window.time_array_by_sample["S3"]
    window.time_array_by_sample["S5"] = None
    result = detect(window)
    assert result["S3"] is None and list(result) == window.names
    for s in window.names:
        if s not in ("S3", "S5"):
            assert repr(result[s]) == repr(expected[s])


def test_several_samples_run_at_once(monkeypatch):
    monkeypatch.setattr(pd.os, "cpu_count", lambda: 5)
    running, most, lock = [0], [0], threading.Lock()

    def slow(self, plan):
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        clock.sleep(0.05)
        with lock:
            running[0] -= 1
        return plan["sample_name"]

    monkeypatch.setattr(pd.PeakDetection, "_find_in_sample", slow)
    assert detect(Window()) == {f"S{i}": f"S{i}" for i in range(12)}
    assert 2 <= most[0] <= 4


@pytest.mark.parametrize("stop_after", [1, 4])
def test_stopping_early_leaves_no_thread_behind(stop_after):
    before = threading.active_count()
    window = Window()
    results = pd.PeakDetection()._detect_samples(window, window.changes)
    for _ in range(stop_after):
        next(results)
    results.close()
    assert threading.active_count() == before


def test_the_signals_are_not_changed():
    window = Window(4)
    before = copy.deepcopy(window.data_by_sample)
    detect(window)
    for s, channels in before.items():
        for m, signal in channels.items():
            assert np.array_equal(window.data_by_sample[s][m], signal)
