"""Drift: the background of a run does not stay where it was.

The detection works with one background for the whole run, unless the user turns
on its window. Where the real background is higher, a peak takes in many points
of background and its particle looks too big; where it is lower, small particles
are missed. Two things are looked for:

- a moment, in which several isotopes go up or down together for a second or a
  few, for example because less sample arrives, see :func:`find_moments`;
- a slow change from the start to the end of the run, see :func:`find_slow`.

Both work on the level of the background in short pieces of the run, see
:func:`background_levels`. Particles do not move that level.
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

MOMENT_CHANGE = 0.15
"""How far an isotope leaves its usual level in a moment, at least."""

MOMENT_CERTAINTY = 3.0
"""The same in multiples of its usual noise."""

MOMENT_ISOTOPES = 3
"""Isotopes that do so together, at least; and one in ten of all. When fewer are
measured all of them have to, twice as clearly."""

ONE_COUNT = 1.5
"""Counts that a median has to move when fewer isotopes than that are measured, because the median of a
few counts can jump by a whole one without a reason."""

MOMENT_PIECES = 2
"""Pieces that a moment lasts, at least."""

AROUND_S = 15.0
"""The usual level at some time is the median over this many seconds around it."""

SLOW_PARTS = 20
"""Parts in which a run is followed for a slow change."""

SLOW_CHANGE = 0.20
"""Change from the first to the last quarter of the run that counts, at least."""

SLOW_ORDER = 0.80
"""How steadily the parts go up or down, as a correlation of their ranks with time."""

SLOW_CERTAINTY = 6.0
"""The change in multiples of its standard error, at least."""

LEAST_LEVEL = 1.0
"""Counts below which a background is too low to matter for a particle."""

MOMENT_WINDOW_S = 1.0
SLOW_WINDOW_S = 10.0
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
    """A background that does not stay where it was.

    Attributes:
        slow (bool): Over the whole run; False for a moment.
        start (float): Start, in seconds.
        end (float): End, in seconds.
        changes (tuple[tuple[str, float], ...]): The isotopes with how much
            they change, −0.34 for 34 % less; the clearest one first.
        curves (dict[str, tuple[float, ...]]): Level of each isotope, some
            seconds longer than the moment on both sides.
        view (tuple[float, float]): Start and end of the curves.
        window_s (float): Seconds over which a background has to be averaged
            to follow it.
    """

    slow: bool
    start: float
    end: float
    changes: tuple
    curves: dict
    view: tuple
    window_s: float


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
        if whole:
            return np.median(table, axis=1).astype(float)
        nothing[enough] = np.nanmedian(table[enough], axis=1)
        return nothing
    low = table <= limit
    count = np.count_nonzero(low, axis=1)
    enough &= count >= points / 4
    total = np.einsum("ij,ij->i", table if whole else np.nan_to_num(table), low)
    return np.where(enough, total / np.maximum(count, 1), np.nan)


def _usual(values, step):
    """The usual level at every piece: the median over the time around it.

    It changes slowly, so it is worked out for every fourth piece.
    """
    pieces = values.shape[1]
    side = min(int(round(AROUND_S / step / 2)), max((pieces - 1) // 2, 1))
    padded = np.pad(values, ((0, 0), (side, side)), mode="edge")
    places = np.unique(np.append(np.arange(0, pieces, 4), pieces - 1))
    around = np.lib.stride_tricks.sliding_window_view(padded, 2 * side + 1, axis=1)[:, places]
    middle = (np.nanmedian if np.isnan(values).any() else np.median)(around, axis=2)
    return np.stack([np.interp(np.arange(pieces), places, row) for row in middle])


def _groups(marked, gap=2):
    """Start and end of the pieces that are marked, over gaps of up to *gap* pieces."""
    places = np.flatnonzero(marked)
    if not len(places):
        return []
    breaks = np.flatnonzero(np.diff(places) > gap + 1)
    return list(zip(places[np.concatenate(([0], breaks + 1))], places[np.concatenate((breaks, [len(places) - 1]))]))


def find_moments(levels):
    """The moments in which several isotopes go up or down together.

    Args:
        levels (Levels): Background of a run.

    Returns:
        list[Drift]: In the order of time.
    """
    names, values, step = np.array(levels.names, dtype=object), levels.values, levels.step
    if not len(names) or values.shape[1] < 12:
        return []
    known = np.isfinite(values).mean(axis=1) >= 0.5
    names, values = names[known], values[known]
    high = np.array([np.nanmedian(row) >= LEAST_LEVEL for row in values], dtype=bool)
    names, values = names[high], values[high]
    if not len(names):
        return []
    usual = np.maximum(_usual(values, step), 1e-9)
    away = np.nan_to_num(values / usual - 1)
    noise = 1.4826 * np.median(np.abs(away), axis=1, keepdims=True)
    needed = min(max(MOMENT_ISOTOPES, int(np.ceil(len(names) / 10))), len(names))
    certainty = MOMENT_CERTAINTY * (1 if needed >= MOMENT_ISOTOPES else 2)
    found = []
    for sign in (-1, 1):
        hit = (sign * away > MOMENT_CHANGE) & (sign * away > certainty * noise)
        if needed < MOMENT_ISOTOPES:
            hit &= (np.nanmedian(values, axis=1, keepdims=True) < HIGH_LEVEL - 0.5) | (
                sign * away * usual > ONE_COUNT)
        for first, last in _groups(hit.sum(axis=0) >= needed):
            if last - first + 1 >= MOMENT_PIECES:
                found.append(_moment(levels, names, values, usual, away * sign / np.maximum(noise, 0.01),
                                     hit, first, last))
    return sorted(found, key=lambda drift: drift.start)


def _moment(levels, names, values, usual, certainty, hit, first, last):
    """Describe a moment: its isotopes, how much they change, and their curves."""
    step, inside = levels.step, slice(first, last + 1)
    before = slice(max(first - int(round(3 / step)), 0), max(first - 1, 0))
    changes = {}
    for row in np.flatnonzero(hit[:, inside].any(axis=1)):
        place = first + int(np.argmax(certainty[row, inside]))
        earlier = values[row, before]
        level = np.nanmedian(earlier) if np.isfinite(earlier).sum() >= 4 else usual[row, place]
        changes[row] = float(values[row, place] / level - 1) if level > 0 else 0.0
    order = sorted(changes, key=lambda row: -certainty[row, inside].max())
    around = int(round(max(5.0, (last - first + 1) * step) / step))
    left, right = max(first - around, 0), min(last + 1 + around, values.shape[1])
    clock = lambda piece: float(levels.begin + piece * step)
    return Drift(
        slow=False, start=clock(first), end=clock(last + 1),
        changes=tuple((names[row], changes[row]) for row in order),
        curves={names[row]: tuple(values[row, left:right].tolist()) for row in order},
        view=(clock(left), clock(right)), window_s=MOMENT_WINDOW_S)


def find_slow(levels):
    """The isotopes whose background goes steadily up or down over the whole run.

    The first quarter of the run is compared with the last one.

    Args:
        levels (Levels): Background of a run.

    Returns:
        Drift | None: None when no background does so.
    """
    pieces = levels.values.shape[1]
    if pieces < 2 * SLOW_PARTS:
        return None
    side = SLOW_PARTS // 4
    known = np.isfinite(levels.values)
    begins = [part[0] for part in np.array_split(np.arange(pieces), SLOW_PARTS)]
    total = lambda values: np.add.reduceat(values, begins, axis=1)
    count = total(known.astype(int))
    rows = np.flatnonzero(count.min(axis=1) >= 2)
    if not len(rows):
        return None
    count, values = count[rows], np.where(known[rows], levels.values[rows], 0.0)
    means = total(values) / count
    lengths = np.diff(np.append(begins, pieces))
    spread = np.where(known[rows], values - np.repeat(means, lengths, axis=1), 0.0)
    errors = total(spread ** 2) / (count - 1) / count
    found = []
    for row, mean, error in zip(rows, means, errors):
        start, end = mean[:side].mean(), mean[-side:].mean()
        if min(start, end) <= 0 or max(start, end) < LEAST_LEVEL or max(end / start, start / end) * (1 - SLOW_CHANGE) < 1:
            continue
        certainty = abs(end - start) * side / max(np.sqrt(error[:side].sum() + error[-side:].sum()), 1e-9)
        order = np.corrcoef(np.arange(SLOW_PARTS), np.argsort(np.argsort(mean)))[0, 1]
        if abs(order) >= SLOW_ORDER and certainty >= SLOW_CERTAINTY:
            found.append((certainty, levels.names[row], float(end / start - 1), tuple(mean.tolist())))
    if not found:
        return None
    found.sort(reverse=True)
    whole = float(levels.begin), float(levels.begin + pieces * levels.step)
    return Drift(slow=True, start=whole[0], end=whole[1],
                 changes=tuple((name, change) for _, name, change, _ in found),
                 curves={name: means for _, name, _, means in found}, view=whole, window_s=SLOW_WINDOW_S)


def find_drift(levels):
    """Every drift of a run: the slow one first, then the moments.

    Args:
        levels (Levels): Background of a run.

    Returns:
        list[Drift]: Empty for a stable run.
    """
    slow = find_slow(levels)
    return ([slow] if slow else []) + find_moments(levels)
