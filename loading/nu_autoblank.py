"""What the autoblanker of a Nu Vitesse closed, and when.

The autoblanker protects the detector. When too many ions of a mass arrive, it
closes a window of masses around it, and opens it again after a fixed number of
acquisitions, ``NumUntripAcquisitions`` in the method. The ``.autob`` files of a
run have both as events. The edges of the windows are times of flight; the mass
calibration of the blanker makes m/z of them.
"""
from __future__ import annotations

from itertools import groupby
from typing import NamedTuple

import numpy as np

TICK_NS = 1.25
"""Nanoseconds of one count of an edge in an ``.autob`` file."""

CLOSES, OPENS = 0, 1
"""The types of an event."""


class Closed(NamedTuple):
    """A window of masses that was closed for a while.

    Attributes:
        cycle (int): Cycle of the run.
        first (int): First point of the cycle that was not measured completely.
        end (int): The point after the last one.
        low (float): Lowest m/z of the window.
        high (float): Highest m/z.
    """

    cycle: int
    first: int
    end: int
    low: float
    high: float


def edges_to_windows(edges_ns, start_coef, end_coef):
    """Blanked m/z windows from a list of blanker edge times.

    The first edge of a window follows ``BlMassCalEndCoef`` and the second one
    ``BlMassCalStartCoef``. This gives the ``SkipMassRanges`` of a method back.

    Args:
        edges_ns (array-like): Edge times in ns, in on/off pairs.
        start_coef (tuple[float, float]): ``BlMassCalStartCoef``.
        end_coef (tuple[float, float]): ``BlMassCalEndCoef``.

    Returns:
        list[tuple[float, float]]: Sorted (low, high) m/z windows.
    """
    e = np.asarray(edges_ns, dtype=float)
    out = []
    for i in range(0, len(e) - 1, 2):
        lo = (end_coef[0] + end_coef[1] * e[i]) ** 2
        hi = (start_coef[0] + start_coef[1] * e[i + 1]) ** 2
        if hi > lo:
            out.append((float(lo), float(hi)))
    return sorted(out)


def subtract_windows(windows, remove):
    """Parts of ``windows`` not covered by any window in ``remove``.

    Args:
        windows (list[tuple[float, float]]): Windows to trim.
        remove (list[tuple[float, float]]): Windows to cut out.

    Returns:
        list[tuple[float, float]]: Remaining pieces, sorted.
    """
    pieces = list(windows)
    for rlo, rhi in remove:
        nxt = []
        for lo, hi in pieces:
            if rhi <= lo or rlo >= hi:
                nxt.append((lo, hi))
                continue
            if lo < rlo:
                nxt.append((lo, rlo))
            if rhi < hi:
                nxt.append((rhi, hi))
        pieces = nxt
    return sorted(p for p in pieces if p[1] - p[0] > 1e-6)


def closed_windows(events, accumulations, start_coef, end_coef, lengths):
    """The windows that were closed during a run.

    A window stays closed until the next event that opens, or until the end of
    its cycle. A point is one of them when it was closed for a part of its
    acquisitions only.

    Args:
        events (list[np.ndarray]): Events of the ``.autob`` files, in order.
        accumulations (int): Acquisitions of one point.
        start_coef (tuple[float, float]): ``BlMassCalStartCoef``.
        end_coef (tuple[float, float]): ``BlMassCalEndCoef``.
        lengths (dict[int, int]): Points of each cycle.

    Returns:
        list[Closed]: In the order of the run. No mass is in two of them at the
        same time. The windows that the method blanks are among them while
        another one is closed.
    """
    found = []
    for cycle, mine in groupby(events, key=lambda event: int(event["cyc_number"][0])):
        waiting = []
        for event in mine:
            acquisition = int(event["acq_number"][0])
            if event["type"][0] == CLOSES:
                edges = event["edges"][0][:int(event["num_edges"][0])] * TICK_NS
                first = max(0, (acquisition - 1) // accumulations)
                closed = [window for _, *window in waiting]
                waiting += [(first, *window) for window in subtract_windows(
                    edges_to_windows(edges, start_coef, end_coef), closed)]
            elif event["type"][0] == OPENS:
                end = (acquisition - 2) // accumulations + 1
                found += [Closed(cycle, first, end, *window) for first, *window in waiting]
                waiting = []
        found += [Closed(cycle, first, lengths.get(cycle, first), *window) for first, *window in waiting]
    return [closed for closed in found if closed.end > closed.first]
