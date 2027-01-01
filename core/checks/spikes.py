"""Spikes: the background goes up or down for a moment, and comes back.

It can be one isotope alone, such as when some dissolved silicon passes, or
several together, such as when a bubble comes or less sample arrives. Where the
background is higher its points are above the threshold of the run, so the
detection takes them for particles that are not there; where it is lower, small
particles are missed. A slow change over the whole run is a drift, see
:mod:`core.checks.drift`.

The usual background is a good one everywhere else. So only the points of a
spike get a background of their own, worked out with a short moving window; the
rest of the run stays as it was, see :func:`follow_spikes`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

from core.checks.drift import HIGH_LEVEL, LEAST_LEVEL, background_levels

PIECE_S = 0.1
"""Length of a piece, in seconds. A particle is far shorter than half of it."""

LEAST_POINTS, MOST_POINTS = 40, 2_500
"""Points that a piece has. The most is half of the usual window of the background."""

AROUND = 149
"""The usual level at some time is the median of so many pieces around it, 15 s."""

CHANGE, CERTAINTY, ALONE = 0.12, 5.0, 8.0
"""How far the background goes away in a spike, at least: as a part of itself, in multiples of its usual noise, and
the same for a spike of one piece alone."""

LONG_CHANGE, LONG_CERTAINTY, LONG_PIECES = 0.15, 3.0, 5
"""The same for the mean of so many pieces side by side, for a change that is less clear but goes on."""

LONGEST_PIECES = 70
"""A background that stays away longer than so many pieces, 7 s, is no spike."""

GAP_PIECES = 3
"""Pieces between two spikes that are still one."""

BESIDE_PIECES = 2
"""Pieces before and after a spike in which the background is followed too, at least. It can need longer to come
back; then it is followed until it is within its usual noise."""

STEPS = 5
"""How often a low background and its threshold are worked out again from each other."""

SHOWN_S = 1.5
"""Seconds that are shown before and after a spike, at least."""

REGULAR = 0.15
"""How different the times between spikes can be that come again and again."""


@dataclass(frozen=True)
class Spike:
    """A moment in which the background of an isotope is higher or lower.

    Attributes:
        first (int): Its first point.
        last (int): Its last point.
        change (float): How far the background goes at most, 0.31 for 31 % more, −0.4 for 40 % less.
        certainty (float): The same in multiples of its usual noise, always above zero.
        away (tuple[int, int]): From the first to the last point at which the
            background is not back at its usual level.
    """

    first: int
    last: int
    change: float
    certainty: float
    away: tuple


def points_in_piece(step):
    """How many points of a signal make a piece. It is also the window of the background in a spike.

    Args:
        step (float): Time from one point to the next, in seconds.
    """
    return int(np.clip(round(PIECE_S / step), LEAST_POINTS, MOST_POINTS))


def find_spikes(signal, points):
    """The spikes of an isotope.

    Args:
        signal (np.ndarray): Counts of each point, NaN for those to leave out.
        points (int): Points of a piece, see :func:`points_in_piece`.

    Returns:
        list[Spike]: In the order of time.
    """
    levels = background_levels(signal, points)
    if not np.isfinite(levels).any():
        return []
    for piece in np.flatnonzero(~np.isfinite(levels)):
        part = signal[piece * points:(piece + 1) * points]
        part = part[np.isfinite(part)]
        if len(part) >= points / 2:
            levels[piece] = np.median(part)
    known = np.isfinite(levels)
    if known.sum() < 20:
        return []
    levels = np.where(known, levels, np.nanmedian(levels))
    usual = np.maximum(median_filter(levels, size=min(AROUND, len(levels)), mode="nearest"), 1e-9)
    away = np.where(known, levels - usual, 0.0)
    noise = max(1.4826 * float(np.median(np.abs(away[known]))), float(np.sqrt(np.median(usual) / points)))
    found = []
    for sign in (1, -1):
        size = sign * away
        clear = (size > CERTAINTY * noise) & (size > CHANGE * usual)
        together = uniform_filter1d(size, LONG_PIECES, mode="nearest")
        long = (together > np.maximum(LONG_CERTAINTY * noise, LONG_CHANGE * usual)) & (size > LONG_CERTAINTY / 2 * noise)
        back = np.flatnonzero(together <= noise)
        for first, last in _groups((clear | long) & (np.maximum(levels, usual) >= LEAST_LEVEL)):
            top = first + int(np.argmax(size[first:last + 1]))
            before, after = back[back < first], back[back > last]
            begin = min(first - BESIDE_PIECES, before[-1] + 1 if len(before) else 0)
            end = max(last + BESIDE_PIECES, after[0] - 1 if len(after) else len(levels) - 1)
            begin, end = max(begin, first - LONGEST_PIECES, 0), min(end, last + LONGEST_PIECES, len(levels) - 1)
            if last - first < LONGEST_PIECES and (last > first or size[top] > ALONE * noise):
                found.append(Spike(first * points, (last + 1) * points - 1, float(away[top] / usual[top]),
                                   float(size[top] / noise), (begin * points, (end + 1) * points - 1)))
    return sorted(found, key=lambda spike: spike.first)


def _groups(marked):
    """First and last of the pieces that are marked, over small gaps."""
    places = np.flatnonzero(marked)
    if not len(places):
        return []
    return [(int(group[0]), int(group[-1])) for group in np.split(places, np.flatnonzero(np.diff(places) > GAP_PIECES) + 1)]


@dataclass(frozen=True)
class Moment:
    """A moment in which one or several isotopes have a spike.

    Attributes:
        start (float): Start, in seconds.
        end (float): End, in seconds.
        changes (tuple[tuple[str, float], ...]): The isotopes with how far
            their background goes, −0.4 for 40 % less; the clearest one first.
        curves (dict[str, tuple[float, ...]]): Level of each isotope, some
            time longer than the moment on both sides.
        view (tuple[float, float]): Start and end of the curves.
    """

    start: float
    end: float
    changes: tuple
    curves: dict
    view: tuple


def moments_of(spikes, signals, clock, points):
    """Put the spikes of the isotopes of a run together that come at the same time.

    Args:
        spikes (dict[str, list[Spike]]): From :func:`find_spikes`, by isotope.
        signals (callable): Gives the counts of an isotope.
        clock (tuple[float, float]): Time of the first point, and from one
            point to the next, in seconds.
        points (int): Points of a piece.

    Returns:
        list[Moment]: In the order of time.
    """
    begin, step = clock
    groups = []
    for spike, name in sorted(((spike, name) for name, mine in spikes.items() for spike in mine),
                              key=lambda one: one[0].first):
        if groups and spike.first <= groups[-1][0] + points:
            groups[-1][0] = max(groups[-1][0], spike.last)
            groups[-1][1].append((spike, name))
        else:
            groups.append([spike.last, [(spike, name)]])
    found, part = [], max(points // 2, 1)
    for last, mine in groups:
        first = mine[0][0].first
        side = max(int(SHOWN_S / step), last - first)
        changes = {}
        for spike, name in sorted(mine, key=lambda one: -one[0].certainty):
            changes.setdefault(name, spike.change)
        size = min(len(signals(name)) for name in changes)
        left, right = max(first - side, 0), min(last + 1 + side, size)
        found.append(Moment(
            begin + first * step, begin + (last + 1) * step, tuple(changes.items()),
            {name: tuple(background_levels(signals(name)[left:right], part).tolist()) for name in changes},
            (begin + left * step, begin + right * step)))
    return found


def time_between(starts):
    """How often spikes come, when they come again and again after the same time.

    That is how those look that something in the instrument makes, such as a pump.

    Args:
        starts (Sequence[float]): When they are, in seconds.

    Returns:
        float | None: Seconds from one to the next; None when they are not regular.
    """
    between = np.diff(sorted(starts))
    if len(between) < 2 or min(between) <= 0 or max(between) > (1 + REGULAR) * min(between):
        return None
    return float(np.mean(between))


def follow_spikes(signal, background, threshold, spikes, points, threshold_at):
    """Give the points of spikes a background and a threshold of their own.

    Both go only up in a spike that goes up, and only down in one that goes
    down. In the rest of the run they stay what they are.

    Args:
        signal (np.ndarray): Counts of each point.
        background (float | np.ndarray): Background of the run.
        threshold (float | np.ndarray): Threshold of the run.
        spikes (Iterable[Spike]): Its spikes.
        points (int): Length of the short window.
        threshold_at (callable): Gives the threshold for an array of
            backgrounds, from where they are in the run (a slice) and themselves.

    Returns:
        tuple[np.ndarray, np.ndarray]: Background and threshold of each point.
    """
    size = len(signal)
    background, threshold = (np.array(np.broadcast_to(np.asarray(one, dtype=float), size)) for one in (background, threshold))
    for spike in spikes:
        inside = slice(spike.away[0], min(spike.away[1] + 1, size))
        farther = np.maximum if spike.change > 0 else np.minimum
        around = slice(max(inside.start - points, 0), min(inside.stop + points, size))
        part = np.asarray(signal[around], dtype=float)
        part = np.where(np.isfinite(part), part, background[around])
        local = median_filter(part, size=points | 1, mode="nearest")
        if local.max() < HIGH_LEVEL + 1:
            local = _low_background(part, np.maximum(local, background[around]), points, around, threshold_at)
        local = farther(local, background[around])[inside.start - around.start:inside.stop - around.start]
        background[inside] = local
        threshold[inside] = farther(threshold_at(inside, local), threshold[inside])
    return background, threshold


def _low_background(part, local, points, place, threshold_at):
    """The moving mean of the points below the threshold. The median of a few counts can only be a whole number."""
    for _ in range(STEPS):
        below = part < threshold_at(place, local)
        share = np.maximum(uniform_filter1d(below.astype(float), points, mode="nearest"), 1 / points)
        local = uniform_filter1d(np.where(below, part, 0.0), points, mode="nearest") / share
    return local
