"""Where a particle ends when the background goes up and down.

Detection has one background for a run, or one that follows the signal when the user sets a window. A particle begins
and ends where the signal is down at it. When the signal goes up and down for some points, it often does not get down
to it beside a particle, and the particle would get counts that are not its own. There it ends where the signal is
back among the usual ups and downs of the background, see :func:`ends_of`.
"""
from __future__ import annotations

import math

import numpy as np

AROUND = 0.001
"""What is this close to a peak may belong to it, in seconds."""

WAVES = 1.5
"""In waves a particle ends this many standard deviations of the waves above the background."""

SURE = 1.15
"""How many times more the points must vary than their noise, before there are waves."""

BESIDE = 3
"""Points beside a particle that are not looked at for waves."""

LEAST_POINTS = 1000
"""Points without particles that are needed to look for waves."""

LEAST_BACKGROUND = 5.0
"""Counts below which a background has no waves that matter: the signal soon gets down to it."""


def _regions(above):
    """Where points above a level begin and end.

    Args:
        above (np.ndarray): Whether each point is above it.

    Returns:
        tuple[np.ndarray, np.ndarray]: The first point of each stretch, and the one after its last.
    """
    changes = np.flatnonzero(np.diff(above, prepend=False, append=False))
    return changes[::2], changes[1::2]


def _with_peak(signal, level, peaks, beside):
    """The points of all stretches above a level that have a peak, and of those next to them.

    Args:
        signal (np.ndarray): Counts of every point.
        level (float | np.ndarray): The level, not above the threshold.
        peaks (np.ndarray): Indices of the points above the threshold.
        beside (int): How many points on each side.

    Returns:
        np.ndarray: Whether each point is one of them.
    """
    starts, ends = _regions(signal > level)
    own = np.unique(np.searchsorted(starts, peaks, "right") - 1)
    marks = np.zeros(len(signal) + 1, dtype=np.int32)
    np.add.at(marks, np.maximum(starts[own] - beside, 0), 1)
    np.add.at(marks, np.minimum(ends[own] + beside, len(signal)), -1)
    return np.cumsum(marks[:-1]) > 0


def waves_of(signal, background, peaks):
    """How far the background goes up and down in waves that last for some points.

    Noise is another one at each point, while a wave goes on. So what the points differ from the background by is
    compared with what they differ from the next one by.

    Args:
        signal (np.ndarray): Counts of every point; NaN where nothing was measured.
        background (float | np.ndarray): Background, one value or one per point.
        peaks (np.ndarray): Indices of the points above the threshold.

    Returns:
        float: Standard deviation of the waves in counts, 0 when there are none.
    """
    free = np.isfinite(signal) & ~_with_peak(signal, background, peaks, BESIDE)
    pairs = free[1:] & free[:-1]
    if np.count_nonzero(pairs) < LEAST_POINTS:
        return 0.0
    counts = np.where(free, signal, 0.0).astype(np.float64)
    away = np.where(free, counts - background, 0.0)
    steps = np.where(pairs, np.diff(counts), 0.0)
    whole = np.dot(away, away) / np.count_nonzero(free)
    noise = np.dot(steps, steps) / np.count_nonzero(pairs) / 2
    return math.sqrt(whole - noise) if whole > SURE * noise else 0.0


def ends_of(signal, background, threshold, dwell):
    """The level at which particles begin and end, when that is not the background.

    Args:
        signal (np.ndarray): Counts of every point; NaN where nothing was measured.
        background (float | np.ndarray): The background of the whole run, or one value per point.
        threshold (float | np.ndarray): The detection threshold, likewise.
        dwell (float): Time of one point, in seconds.

    Returns:
        np.ndarray | None: One value per point: the background close to a peak, and the threshold elsewhere. None
        when the background has no waves, and particles begin and end at it.
    """
    peaks = np.flatnonzero(signal >= threshold)
    if not len(peaks) or np.mean(background) < LEAST_BACKGROUND:
        return None
    waves = waves_of(signal, background, peaks)
    if not waves:
        return None
    among = np.minimum(background + WAVES * waves, threshold)
    near = _with_peak(signal, among, peaks, int(AROUND / dwell + 1e-6) if dwell > 0 else 0)
    return np.where(near, background, threshold)


def ends_with_spikes(signal, background, threshold, usual, dwell):
    """The same as :func:`ends_of`, for a run whose spikes have a background of their own.

    The rest of the run gives the same as without them. In a spike the signal
    is compared as if it had the usual background there.

    Args:
        signal (np.ndarray): Counts of every point; NaN where nothing was measured.
        background (np.ndarray): Background of each point.
        threshold (np.ndarray): Detection threshold of each point.
        usual (tuple): Background and threshold without the spikes, one value or one per point.
        dwell (float): Time of one point, in seconds.

    Returns:
        np.ndarray | None: See :func:`ends_of`.
    """
    ends = ends_of(signal, *usual, dwell)
    if ends is None:
        return None
    level, top = usual
    flat = level + (signal - background) * (top - level) / np.maximum(threshold - background, 1e-9)
    inside = ends_of(flat, *usual, dwell)
    near = np.where(background != level, True if inside is None else inside == level, ends == level)
    return np.where(near, background, threshold)


def dwell_of(time):
    """The time of one point.

    Args:
        time (np.ndarray | None): Time of each point, in seconds.

    Returns:
        float: 0 when it is not known.
    """
    return float(np.median(np.diff(time[:1000]))) if time is not None and len(time) > 1 else 0.0
