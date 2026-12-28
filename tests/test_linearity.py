"""Finding the point of a calibration that is not on the line of the others."""
import numpy as np
import pytest

from core.checks.linearity import find_off_line

GOLD = [0, 2, 5, 10, 20], [0.009, 7.13, 13.07, 33.19, 81.78]
"""Real standards, in ppb and counts."""


def test_the_standard_that_is_off_in_a_real_calibration():
    found = find_off_line(*GOLD)
    assert found.number == 2 and found.deviation == pytest.approx(-0.285, abs=0.01) and not found.highest
    assert len(found.deviations) == 5 and max(map(abs, np.delete(found.deviations, 2))) < 0.12


def test_nothing_more_is_left_out_when_three_are_left():
    x, y = (np.delete(values, 2) for values in GOLD)
    assert find_off_line(x, y) is None


@pytest.mark.parametrize("x", [[0, 1, 5, 10, 50], [0, 1, 10, 100], [1, 2, 5, 10, 20], [0, 0.1, 1, 1, 10, 10, 100]])
def test_a_line_with_and_without_a_background(x):
    x = np.array(x, dtype=float)
    for slope, blank in ((3.0, 0.0), (400.0, 90.0)):
        noise = 1 + 0.02 * np.cos(7 * np.arange(len(x)))
        assert find_off_line(x, (blank + slope * x) * noise) is None


@pytest.mark.parametrize("number, factor", [(1, 1.3), (2, 0.7), (3, 1.25), (4, 0.8), (4, 1.3)])
def test_every_point_can_be_the_one(number, factor):
    x = np.array([0, 1, 5, 10, 20, 50], dtype=float)
    y = 2.0 + 30 * x
    y[number] *= factor
    found = find_off_line(x, y)
    assert found.number == number and found.deviation == pytest.approx(factor - 1, abs=0.03) and not found.highest


def test_the_highest_one_that_is_counted_too_little():
    """Three amounts are enough for it, because the detector is a reason; not when it is too high."""
    x = np.array([0, 1, 10, 100], dtype=float)
    low, high = 5 * x, 5 * x
    low[-1] *= 0.7
    high[-1] *= 1.3
    found = find_off_line(x, low)
    assert found.number == 3 and found.highest and found.deviation == pytest.approx(-0.3, abs=0.01)
    assert find_off_line(x, high) is None
    assert find_off_line(x[1:], low[1:]) is None


def test_what_cannot_be_judged():
    assert find_off_line([], []) is None
    assert find_off_line([0, 5, 5, 5], [0, 1, 2, 3]) is None
    assert find_off_line([0, 1, 2, 5, 10], [9, 8, 7, 6, 5]) is None
    assert find_off_line([0, 1, 2, 5, 10], [0, 1, 2, np.nan, 10]) is None
