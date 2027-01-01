"""Drift: the background goes slowly up or down from the start to the end of a run.

The detection works with one background for the whole run, unless the user turns
on its window. Where the real background is higher, a peak takes in many points
of background and its particle looks too big; where it is lower, small particles
are missed.

It is looked for in the level of the background in short pieces of the run, see
:func:`background_levels`. Particles do not move that level. A change that lasts
only for a moment is a spike, see :mod:`core.checks.spikes`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

PIECE_S = 0.25
"""Length of a piece, in seconds."""

LEAST_POINTS = 40
"""Points that a piece has at least; it is longer in a run with slow points."""

HIGH_LEVEL = 3.0
"""Counts from which the median of a piece is its level. Below, it is the mean
of the points that cannot be particles, because the median of a few counts
jumps from one whole number to the next."""

SAMPLE_POINTS = 20_000
"""Points, spread over the run, that tell roughly how high the background is."""

MEDIAN_POINTS = 250
"""Points of a piece that are enough for its median."""

PARTS = 20
"""Parts in which a run is followed for a slow change."""

CHANGE = 0.20
"""Change from the first to the last quarter of the run that counts, at least."""

ORDER = 0.80
"""How steadily the parts go up or down, as a correlation of their ranks with time."""

CERTAINTY = 6.0
"""The change in multiples of its standard error, at least."""

LEAST_LEVEL = 1.0
"""Counts below which a background is too low to matter for a particle."""

WINDOW_S = 10.0
"""Seconds over which the background has to be averaged to follow the drift."""


@dataclass(frozen=True)
class Levels:
    """The background of the isotopes of a run, piece by piece.

    Attributes:
        names (tuple[str, ...]): The isotopes, one for each row.
        values (np.ndarray): Counts, one column for each piece; NaN where the
            isotope was not measured or the user leaves the time out.
        step (float): Length of a piece, in seconds.
        begin (float): Time of the start of the first piece.
    """

    names: tuple
    values: np.ndarray
    step: float
    begin: float = 0.0


@dataclass(frozen=True)
class Drift:
    """A background that goes up or down over the whole run.

    Attributes:
        changes (tuple[tuple[str, float], ...]): The isotopes with how much
            they change, −0.34 for 34 % less; the clearest one first.
        curves (dict[str, tuple[float, ...]]): Level of each isotope over the run.
        view (tuple[float, float]): Start and end of the run, in seconds.
    """

    changes: tuple
    curves: dict
    view: tuple


def points_in_piece(step):
    """How many points of a signal make a piece.

    Args:
        step (float): Time from one point to the next, in seconds.
    """
    return max(int(round(PIECE_S / step)), LEAST_POINTS)


def _general_level(sample):
    """Roughly the background of a signal, from some of its points.

    Args:
        sample (np.ndarray): Counts, without NaN.

    Returns:
        tuple[float, float]: The level, and the highest counts that still
        belong to a background as low as that.
    """
    level, limit = float(np.median(sample)), np.inf
    if level >= HIGH_LEVEL:
        return level, limit
    for _ in range(8):
        before, limit = limit, level + 3.29 * np.sqrt(level) + 2.71
        if limit == before:
            break
        level = float(sample[sample <= limit].mean())
    return level, limit


def _between(table, middle):
    """The median of whole numbers, as if each of them were spread evenly around itself.

    Otherwise a level of 2.5 counts is 2 in one piece and 3 in the next, which looks like a change.

    Args:
        table (np.ndarray): Whole counts, one row for each piece; NaN for those to leave out.
        middle (np.ndarray): Median of each row.

    Returns:
        np.ndarray: A finer median of each row.
    """
    below = np.count_nonzero(table < middle[:, None] - 0.25, axis=1)
    above = np.count_nonzero(table > middle[:, None] + 0.25, axis=1)
    equal = np.count_nonzero(np.isfinite(table), axis=1) - below - above
    return middle + (above - below) / (2 * np.maximum(equal, 1)) * (equal > 0)


def background_levels(signal, points):
    """The background of an isotope, piece by piece.

    Args:
        signal (np.ndarray): Counts of each point, NaN for those to leave out.
        points (int): Points of a piece; the rest at the end is not used.

    Returns:
        np.ndarray: Counts, NaN for a piece with less than half of its points.
        All are NaN when the background is far too low to matter.
    """
    pieces = len(signal) // points
    nothing = np.full(pieces, np.nan)
    table = np.asarray(signal[:pieces * points], dtype=np.float32)
    sample = table[::max(table.size // SAMPLE_POINTS, 1)]
    sample = sample[np.isfinite(sample)]
    if not sample.size:
        return nothing
    level, limit = _general_level(sample)
    if level < LEAST_LEVEL / 5:
        return nothing
    table = table.reshape(pieces, points)
    if level >= HIGH_LEVEL:
        table = table[:, ::max(points // MEDIAN_POINTS, 1)]
    whole = bool(np.isfinite(table.sum(dtype=float)))
    enough = np.ones(pieces, dtype=bool) if whole else np.isfinite(table).sum(axis=1) >= table.shape[1] / 2
    if not enough.any():
        return nothing
    if level >= HIGH_LEVEL:
        middle = np.median(table, axis=1) if whole else np.nanmedian(table[enough], axis=1)
        nothing[enough] = _between(table if whole else table[enough], middle.astype(float)) \
            if bool((sample == np.round(sample)).all()) else middle
        return nothing
    low = table <= limit
    count = np.count_nonzero(low, axis=1)
    enough &= count >= points / 4
    total = np.einsum("ij,ij->i", table if whole else np.nan_to_num(table), low)
    return np.where(enough, total / np.maximum(count, 1), np.nan)


def find_drift(levels):
    """The isotopes whose background goes steadily up or down over the whole run.

    The first quarter of the run is compared with the last one.

    Args:
        levels (Levels): Background of a run.

    Returns:
        list[Drift]: One, or none when no background does so.
    """
    pieces = levels.values.shape[1]
    if pieces < 2 * PARTS:
        return []
    side = PARTS // 4
    known = np.isfinite(levels.values)
    begins = [part[0] for part in np.array_split(np.arange(pieces), PARTS)]
    total = lambda values: np.add.reduceat(values, begins, axis=1)
    count = total(known.astype(int))
    rows = np.flatnonzero(count.min(axis=1) >= 2)
    if not len(rows):
        return []
    count, values = count[rows], np.where(known[rows], levels.values[rows], 0.0)
    means = total(values) / count
    lengths = np.diff(np.append(begins, pieces))
    spread = np.where(known[rows], values - np.repeat(means, lengths, axis=1), 0.0)
    errors = total(spread ** 2) / (count - 1) / count
    found = []
    for row, mean, error in zip(rows, means, errors):
        start, end = mean[:side].mean(), mean[-side:].mean()
        if min(start, end) <= 0 or max(start, end) < LEAST_LEVEL or max(end / start, start / end) * (1 - CHANGE) < 1:
            continue
        certainty = abs(end - start) * side / max(np.sqrt(error[:side].sum() + error[-side:].sum()), 1e-9)
        order = np.corrcoef(np.arange(PARTS), np.argsort(np.argsort(mean)))[0, 1]
        if abs(order) >= ORDER and certainty >= CERTAINTY:
            found.append((certainty, levels.names[row], float(end / start - 1), tuple(mean.tolist())))
    if not found:
        return []
    found.sort(reverse=True)
    return [Drift(changes=tuple((name, change) for _, name, change, _ in found),
                  curves={name: means for _, name, _, means in found},
                  view=(float(levels.begin), float(levels.begin + pieces * levels.step)))]
