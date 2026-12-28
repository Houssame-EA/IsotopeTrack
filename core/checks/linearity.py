"""Linearity: a point of a calibration that is not on the line of the others.

Each point is compared with the line through all the others. Every point counts
by how far it is from that line in percent, because the error of a standard
grows with its concentration. The point to point out is the one without which
the others fit best.

A calibration needs four standards besides the blank for that, because three
cannot tell which one of them is wrong. Only the highest one can be too low for a
known reason, when the detector counts too little; three are enough to see it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

LEAST_AWAY = 0.10
"""How far a point is from the line of the others, at least, as a part of the line."""

CLEARLY = 2.0
"""How much farther it is than the farthest one of the others from their own line, at least."""

LEAST_OTHERS = 3
"""Different amounts above zero that the others have, at least."""

SMALL = 0.05
"""Signals below this part of the usual one are compared with it, because their percentages say little."""


@dataclass(frozen=True)
class OffLine:
    """A point that is not on the line of the others.

    Attributes:
        number (int): Which point it is.
        deviation (float): −0.29 when it is 29 % below the line.
        deviations (tuple[float, ...]): How far each point is from the line.
        highest (bool): It has the largest amount of all, and is too low.
    """

    number: int
    deviation: float
    deviations: tuple
    highest: bool


def _away(x, y):
    """How far every point is from the line of the others.

    Args:
        x (np.ndarray): Amounts.
        y (np.ndarray): Signals.

    Returns:
        np.ndarray | None: A row for each point that is left out, with a
        column for each point; None when the signals do not go up.
    """
    blank = float(np.mean(y[x == 0])) if np.any(x == 0) else 0.0
    slope = float(np.median((y[x > 0] - blank) / x[x > 0]))
    if slope <= 0:
        return None
    usual = blank + slope * x
    least = SMALL * float(np.median(usual[x > 0]))
    weight = np.where(np.eye(len(x), dtype=bool), 0.0, 1.0 / np.maximum(usual, least) ** 2)
    total, mean_x, mean_y = weight.sum(axis=1), weight @ x, weight @ y
    mean_x, mean_y = mean_x / total, mean_y / total
    spread = weight @ x ** 2 / total - mean_x ** 2
    if spread.min() <= 0:
        return None
    slopes = (weight @ (x * y) / total - mean_x * mean_y) / spread
    lines = (mean_y - slopes * mean_x)[:, None] + slopes[:, None] * x
    return (y - lines) / np.maximum(lines, least)


def off_the_line(x, y, used):
    """The point to mark on the plot of a calibration.

    Args:
        x (Sequence[float]): Amount of every point.
        y (Sequence[float]): Its signal.
        used (Sequence[bool]): Whether it is used.

    Returns:
        set[int]: The number of the point that is not on the line of the other
        ones that are used; empty when all are.
    """
    numbers = np.flatnonzero(np.asarray(used, dtype=bool))
    found = find_off_line(np.asarray(x, dtype=float)[numbers], np.asarray(y, dtype=float)[numbers])
    return set() if found is None else {int(numbers[found.number])}


def find_off_line(x, y):
    """Look for a point that is not on the line of the others.

    Args:
        x (Sequence[float]): Amounts, such as concentrations. 0 is a blank.
        y (Sequence[float]): Signal of each.

    Returns:
        OffLine | None: The clearest one; None when all are on a line, or when
        there are too few to tell.
    """
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(np.unique(x[x > 0])) < LEAST_OTHERS or not np.all(np.isfinite(y)):
        return None
    away = _away(x, y)
    if away is None or np.abs(np.diagonal(away)).max() < LEAST_AWAY:
        return None
    best, best_rest = None, np.inf
    for number in np.flatnonzero(x > 0):
        rest = np.delete(np.arange(len(x)), number)
        highest = bool(x[number] > x[rest].max() and away[number, number] < 0)
        others = len(np.unique(x[rest][x[rest] > 0]))
        if others < LEAST_OTHERS and not (highest and others == LEAST_OTHERS - 1 and len(rest) >= LEAST_OTHERS):
            continue
        left = float(np.sum(away[number, rest] ** 2))
        if left < best_rest:
            best, best_rest = OffLine(int(number), float(away[number, number]), tuple(away[number].tolist()),
                                      highest), left
    if best is None or abs(best.deviation) < LEAST_AWAY:
        return None
    farthest = max(abs(one) for place, one in enumerate(best.deviations) if place != best.number)
    return best if abs(best.deviation) >= CLEARLY * farthest else None
