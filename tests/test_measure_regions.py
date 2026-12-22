"""Particles measured together equal those measured one region at a time."""

from __future__ import annotations

import numpy as np
import pytest

from processing import peak_detection as pd
from tests.test_split_shortcut import events, noisy

DETECTOR = pd.PeakDetection()


def same(a, b):
    """Whether two particles have the same values, of the same types."""
    if a is None or b is None:
        return a is b
    return a.keys() == b.keys() and all(
        type(a[k]) is type(b[k]) and a[k] == b[k] for k in a)


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("kind", [float, np.float32, np.float64])
@pytest.mark.parametrize("points", [1, 3])
def test_same_as_one_region_at_a_time(seed, dtype, kind, points):
    signal = noisy(seed).astype(dtype)
    time = np.arange(len(signal)) * 4.79e-5 + 20.0
    background, threshold = kind(1.0370001), kind(5.2300003)
    found = [r for level in (1.0370001, 0.2) for r in zip(*map(np.ndarray.tolist, events(signal, level)))]
    found += [(a, a) for a in range(0, 200, 7)] + [(10, 400), (0, len(signal) - 1)]
    for level in (background, threshold, (background + threshold) / 2.0):
        args = (background, threshold, level, points, "Any")
        together = DETECTOR._particles_from_regions(time, signal, found, *args)
        single = [DETECTOR._particle_from_region(time, signal, a, b, *args) for a, b in found]
        assert all(same(x, y) for x, y in zip(together, single, strict=True))
        assert sum(p is not None for p in together) > 20
        assert any(p is None for p in together)


def test_levels_that_change_and_no_regions():
    signal = noisy(1)
    time = np.arange(len(signal)) * 1e-4
    background = np.full(len(signal), 1.0)
    regions = list(zip(*map(np.ndarray.tolist, events(signal, 1.0))))
    args = (time, signal, regions)
    changing = DETECTOR._particles_from_regions(*args, background, background * 5, background, 1, "B")
    fixed = DETECTOR._particles_from_regions(*args, 1.0, 5.0, 1.0, 1, "B")
    assert [p and p["left_idx"] for p in changing] == [p and p["left_idx"] for p in fixed]
    assert DETECTOR._particles_from_regions(time, signal, [], 1.0, 5.0, 1.0, 1, "B") == []


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_sum_is_the_one_numpy_gives(dtype):
    rng = np.random.default_rng(0)
    for count in [*range(1, 300), 1000, 5000]:
        values = (rng.random(count) * 10 ** rng.uniform(-3, 5, count)).astype(dtype)
        assert pd._pairwise_sum(values, 0, count) == np.sum(values)
