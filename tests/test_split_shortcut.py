"""Skipping the split search for single-peak events never changes the result."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.signal import find_peaks

from processing import peak_detection as pd


def events(signal, level):
    """Runs of points above *level*, as first and last indices."""
    edges = np.diff(np.r_[0, (signal > level).astype(int), 0])
    return np.flatnonzero(edges == 1), np.flatnonzero(edges == -1) - 1


def noisy(seed, count=6000):
    """A noisy signal with flat tops, as counts are whole numbers half of the time."""
    rng = np.random.default_rng(seed)
    lam = np.convolve((rng.random(count) < 0.02) * rng.lognormal(3, 1, count), [1, 3, 4, 2, 1], "same")
    signal = rng.poisson(lam + 1.0).astype(float)
    return signal if seed % 2 else signal + rng.random(count)


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("changing", [False, True])
def test_only_events_that_cannot_split_are_skipped(seed, changing):
    signal = noisy(seed)
    threshold = 5.0 + np.sin(np.arange(len(signal)) / 40) if changing else 5.0
    starts, ends = events(signal, 1.5)
    chosen = pd.events_to_split(signal, starts, ends, threshold)
    assert 0 < chosen.sum() < len(chosen)
    for a, b, look in zip(starts, ends, chosen):
        height = float(np.mean(threshold[a:b + 1])) if changing else threshold
        several = len(find_peaks(signal[a:b + 1], height=height, distance=2)[0]) > 1
        if changing:
            assert look or not several
        else:
            assert look == several


def test_flat_tops_edges_and_empty_input():
    signal = np.array([0, 9, 9, 3, 8, 8, 8, 0, 9, 3, 9, 0, 5, 9, 0, 9], dtype=float)
    chosen = pd.events_to_split(signal, [0, 8, 11, 0], [7, 10, 15, 15], 4.0)
    assert chosen.tolist() == [True, False, False, True]
    assert pd.events_to_split(signal, [], [], 4.0).tolist() == []


@pytest.mark.parametrize("method", [pd.AUTO_WATERSHED, "1D Watershed"])
def test_particles_are_the_same_as_when_every_event_is_searched(method, monkeypatch):
    detector = pd.PeakDetection()
    signal = noisy(3)
    time = np.arange(len(signal)) * 5e-5
    fast = detector.find_particles_safe(time, signal, 1.0, 5.0, split_method=method)
    monkeypatch.setattr(pd, "events_to_split", lambda s, a, b, t: np.ones(len(a), bool))
    assert fast == detector.find_particles_safe(time, signal, 1.0, 5.0, split_method=method)
    assert any("cut_counts" in p for p in fast)


def test_shared_counts_match_trying_one_shape_at_a_time():
    """Every candidate shape has exactly the values it had when made on its own."""
    fine, cdfs = pd._auto_arrival_cdfs()
    edges = np.arange(9) * 47.9
    positions = np.arange(50.0, 250.0, 9.58)
    widths = np.array(pd._AUTO_WIDTHS)
    idx = np.searchsorted(fine, (edges - positions[:, None, None]) / widths[:, None])
    together = np.concatenate([(c[idx[..., 1:]] - c[idx[..., :-1]]).reshape(-1, 8) for c in cdfs])
    single = []
    for c in cdfs:
        for t0 in positions:
            for w in pd._AUTO_WIDTHS:
                i = np.clip(np.searchsorted(fine, (edges - t0) / w), 0, len(fine))
                single.append(c[i[1:]] - c[i[:-1]])
    assert np.array_equal(together, single)
