"""What the parts of the check of a figure share: its answers, and how numbers are compared."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from results.ai.check_values import flat

SAME, PART, DIFFERENT, UNKNOWN = "same", "part", "different", "unknown"
"""The answers: all is right, a part could be checked and is right, something is not, and nothing could be checked."""

NOTHING = "nothing"
"""The answer for a histogram without bars, of a sample that has no such particles."""

CLOSE = 6e-3
"""How far a number on a bar may be from ours, as a share of it: models round what they show."""

ON_EDGE = 1e-9
LOGS = {'': lambda v: v, 'log10': np.log10, 'ln': np.log}

STATISTIC_WORDS = (('median', r'median'), ('geometric mean', r'geo'), ('mean', r'\bmean\b|average'))

FILTERED = "This is right only if you asked to leave some out."


@dataclass
class Found:
    """What was found for one series, or for all that has names in a plot.

    Attributes:
        state (str): One of the answers.
        words (str): What is not the same, or what the numbers are.
        particles (int): How many particles or values were compared.
        column (tuple): Quantity and isotope.
        group (str | None): The sample, run or group.
        outside (int): Particles that the axis leaves out.
        draw (list[tuple]): What the figure of the app shows: kind, marks, two arrays, column, group and logarithm.
        note (str): More to tell when all is the same.
        made (tuple | None): For numbers with names: the statistic, how the runs were put together, and the cells.
    """

    state: str
    words: str = ''
    particles: int = 0
    column: tuple = ()
    group: str | None = None
    outside: int = 0
    draw: list = field(default_factory=list)
    note: str = ''
    made: tuple | None = None


def count(number, what="particle"):
    """A number with its noun."""
    return f"{number:,} {what}{'' if number == 1 else 's'}"


def with_isotope(column):
    """The end of a sentence about particles: which isotope they have."""
    return f" with {column[1]}" if column and column[1] and column[0] != 'expr' else ''


def log_of(logs, text, shown, own):
    """Whether a figure shows logarithms: only when it says so, or shows values below 0."""
    if len(logs) == 1 or (shown.min() >= 0 and 'log' not in text.lower() and 'ln' not in text.lower()):
        return ''
    return min(logs[1:], key=lambda one: abs(float(np.median(LOGS[one](own))) - float(np.median(shown))))


def statistic_in(text):
    """Which of :data:`STATISTICS` a text names."""
    return next((name for name, look in STATISTIC_WORDS if re.search(look, flat(text), re.IGNORECASE)), None)


def binned(places, edges):
    """How many values each bin has, with the last edge in the last bin, as numpy and matplotlib count."""
    edges = np.array(edges, dtype=float)
    room = ON_EDGE * (edges[-1] - edges[0])
    edges[0], edges[-1] = edges[0] - room, edges[-1] + room
    return np.histogram(places, bins=edges)[0].astype(float)


def same_bars(places, edges, heights):
    """Whether bars hold these values.

    Returns:
        float | numpy.ndarray | None: What one particle is worth on the figure: 1, or less when it shows shares or
        a density. None when the bars are not the same.
    """
    own = binned(places, edges)
    if not own.any():
        return None
    near = 0
    if np.abs(own - heights).sum() <= 8:
        gap = np.minimum.reduce([np.abs(places - edge) for edge in edges]) if len(edges) * len(places) <= 20_000_000 else np.ones(1)
        near = int((gap <= ON_EDGE * max(1.0, float(np.abs(edges).max()))).sum())
    if np.abs(own - heights).sum() <= 2 * near + 1e-6:
        return 1.0
    if own.sum() < 20 or ((own > 0) != (heights > 0)).any():
        return None
    for scale in (np.ones(len(own)), 1.0 / np.diff(edges)):
        part = heights[own > 0] / (own * scale)[own > 0]
        if np.ptp(part) <= 1e-6 * part.max() and part.max() <= max(1.0, 100.0 / own.sum()) + 1e-9 or (np.ptp(part) <= 1e-6 * part.max() and scale[0] != 1.0):
            return scale * float(part.mean())
    return None


def same_values(own, shown):
    """Whether two sorted lists are the same."""
    return len(own) == len(shown) and len(own) > 0 and bool(np.allclose(own, shown, rtol=1e-9, atol=1e-12))


def same_heights(own, shown, exact):
    """Whether bars show these numbers; counts must be equal, others may be rounded."""
    if not np.isfinite(own).all():
        return False
    if exact:
        return bool(np.allclose(own, shown, rtol=0, atol=1e-6))
    if len(own) == 1:
        return bool(own[0] != 0 and abs(own[0] - shown[0]) <= 1e-9 * abs(own[0]))
    return bool(own.any()) and bool((np.abs(own - shown) <= CLOSE * np.maximum(np.abs(own), np.abs(shown))).all())


def sorted_pairs(x, y):
    """Points as rows, in an order that does not depend on how they were drawn."""
    order = np.lexsort((y, x))
    return np.column_stack((x[order], y[order]))


def are_in(some, every):
    """Whether all of some values are in a sorted list, but for rounding."""
    place = np.clip(np.searchsorted(every, some), 1, len(every) - 1) if len(every) > 1 else np.zeros(len(some), dtype=int)
    near = np.minimum(np.abs(every[place] - some), np.abs(every[place - 1] - some))
    return bool((near <= 1e-9 * np.maximum(1e-3, np.abs(some))).all())
