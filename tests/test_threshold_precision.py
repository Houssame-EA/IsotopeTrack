"""CPLN thresholds do not depend on the precision the background comes in."""

import numpy as np
import pytest

from processing import peak_detection as pd

METHODS = [pd.CompoundPoissonLognormaltable, pd.CompoundPoissonLognormal,
           pd.CompoundPoissonLognormalOptimized]


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("background", [0.0123, 0.697, 1.7643, 12.5, 60.0])
@pytest.mark.parametrize("alpha", [1e-3, 1e-6, 1e-8])
def test_same_threshold_for_float32_and_float64(method, background, alpha):
    single = np.float32(background)
    assert method().get_threshold(single, alpha, 0.546) == method().get_threshold(
        float(single), alpha, 0.546)


@pytest.mark.parametrize("alpha", [1e-5, 1e-6, 1e-7])
def test_threshold_rises_smoothly_with_the_background(alpha):
    """Close backgrounds of a float32 signal used to give jumps of up to 1 %."""
    table = pd.CompoundPoissonLognormaltable()
    backgrounds = np.linspace(1.70, 1.80, 200, dtype=np.float32)
    steps = np.diff([table.get_threshold(b, alpha, 0.546) for b in backgrounds])
    assert steps.min() > 0 and steps.max() < 0.005


def test_signal_precision_does_not_move_the_threshold():
    signal = np.random.default_rng(0).poisson(1.76, 50_000) + 0.25
    found = [pd.PeakDetection().calculate_iterative_threshold(
        signal.astype(kind), "CPLN table", alpha=1e-6)["threshold"] for kind in (np.float32, np.float64)]
    assert found[0] == pytest.approx(found[1], rel=1e-5)
