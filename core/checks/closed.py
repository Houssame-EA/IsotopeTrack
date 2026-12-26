"""Times in which an isotope was not measured, because the autoblanker had closed its mass.

The points of a signal are no numbers (NaN) then, see
:mod:`loading.nu_autoblank`. Neither a background nor a mean can be worked out
from such a signal, until the closed times are left out.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

MOST_RANGES = 40
"""Ranges that are left out at most. With more closed times, those with the
shortest time between them are left out together."""

BESIDE_S = 1e-3
"""Seconds that are left out before and after a closed time, because a particle
that is cut by it has only a part of its counts."""

PIECES = 160
"""Points of the curve that shows a signal in a small drawing."""


@dataclass(frozen=True)
class Closed:
    """The closed times that some isotopes of a run have in common.

    Attributes:
        names (tuple[str, ...]): The isotopes.
        spans (np.ndarray): Time of the first and of the last closed point of
            each time, in seconds.
        share (float): Part of the run that is closed.
        run (tuple[float, float]): Time of the first and of the last point.
        step (float): Time from one point to the next.
        curves (dict[str, np.ndarray]): Highest counts of each isotope in
            pieces of the run, NaN where all of a piece is closed.
    """

    names: tuple
    spans: np.ndarray
    share: float
    run: tuple
    step: float
    curves: dict = field(repr=False)

    def ranges(self):
        """What has to be left out.

        Returns:
            list[tuple[float, float]]: Start and end of each range, in seconds.
        """
        beside = max(BESIDE_S, 1.5 * self.step)
        starts, ends = self.spans[:, 0] - beside, self.spans[:, 1] + beside
        between = starts[1:] - ends[:-1]
        apart = np.flatnonzero(between > 0)
        if len(apart) >= MOST_RANGES:
            apart = np.sort(np.argsort(between)[-(MOST_RANGES - 1):])
        first, last = self.run
        return [(float(max(start, first)), float(min(end, last))) for start, end in
                zip(starts[np.append(0, apart + 1)], ends[np.append(apart, len(ends) - 1)])]

    def is_left_out(self, regions):
        """Whether every closed time is inside a region.

        Args:
            regions (list[dict]): The regions that count for an isotope, see
                :mod:`core.detection.exclusions`.
        """
        if not regions:
            return False
        start, end = np.sort([region["bounds"] for region in regions], axis=1).T
        return bool(((start <= self.spans[:, :1]) & (end >= self.spans[:, 1:])).any(axis=1).all())


def closed_points(signal):
    """The points of a signal that were not measured.

    Args:
        signal (np.ndarray): Counts of each point.

    Returns:
        np.ndarray: First point of each closed time, and the one after its last.
    """
    closed = np.isnan(signal)
    if not closed.any():
        return np.empty((0, 2), dtype=int)
    return np.flatnonzero(np.diff(closed, prepend=False, append=False)).reshape(-1, 2)


def _curve(signal):
    """The highest counts in pieces of a signal."""
    size = max(len(signal) // PIECES, 1)
    whole = len(signal) // size * size
    return np.fmax.reduce(np.asarray(signal[:whole], dtype=float).reshape(-1, size), axis=1)


def closed_together(signals, begin, step):
    """The closed times of a run, with the isotopes that have the same ones together.

    Args:
        signals (Iterable[tuple[str, np.ndarray]]): Name and counts of each
            isotope.
        begin (float): Time of the first point, in seconds.
        step (float): Time from one point to the next.

    Yields:
        list[Closed] | None: None after each isotope, and at the end what was
        found, the longest closed time first.
    """
    groups = {}
    for name, signal in signals:
        points = closed_points(signal)
        if len(points):
            _, _, curves = groups.setdefault(points.tobytes(), (points, len(signal), {}))
            curves[name] = _curve(signal)
        yield None
    yield sorted((Closed(
        names=tuple(curves), spans=begin + step * (points - (0, 1)),
        share=float((points[:, 1] - points[:, 0]).sum() / length),
        run=(begin, begin + step * (length - 1)), step=step, curves=curves,
    ) for points, length, curves in groups.values()), key=lambda closed: -closed.share)
