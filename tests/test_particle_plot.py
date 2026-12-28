"""The plot of a particle shows its own points, also when another particle touches it."""
from __future__ import annotations

import numpy as np
import pytest

from app.signals import Trace
from core.model import Isotope

TIME = np.arange(20) * 0.2e-3


def trace(*peaks):
    """An isotope with peaks, each as its first point, its last one and its counts."""
    return Trace(Isotope.named("52Cr"), TIME, np.ones(20), [
        {"left_idx": first, "right_idx": last, "total_counts": counts} for first, last, counts in peaks], 0.0, 1.0)


def counts_of(trace, first, last, counts):
    """Counts of the peaks that belong to a particle from one point to another."""
    return [peak["total_counts"] for peak in trace.peaks_of(TIME[first], TIME[last], counts)]


def test_a_peak_that_only_touches_the_particle_is_not_its_own():
    """As in a run with Fe and Cr: the iron of the second particle begins where the chromium of the first one ends."""
    chromium, iron = trace((2, 8, 200.0), (9, 14, 120.0)), trace((3, 7, 710.0), (8, 14, 872.0))
    assert counts_of(chromium, 8, 14, 120.0) == [120.0] and counts_of(iron, 8, 14, 872.0) == [872.0]
    assert counts_of(chromium, 2, 8, 200.0) == [200.0] and counts_of(iron, 2, 8, 710.0) == [710.0]


@pytest.mark.parametrize(("counts", "wanted"), ((50.0, [50.0]), (110.0, [80.0, 30.0]), (160.0, [80.0, 30.0, 50.0])))
def test_the_counts_tell_which_peaks_inside_are_its_own(counts, wanted):
    assert counts_of(trace((3, 5, 80.0), (6, 6, 30.0), (9, 11, 50.0)), 2, 14, counts) == wanted


def test_no_peak_and_rejected_peaks():
    one = trace((3, 5, 80.0))
    one.peaks.append(None)
    assert counts_of(one, 2, 8, 80.0) == [80.0] and counts_of(one, 10, 14, 80.0) == []
