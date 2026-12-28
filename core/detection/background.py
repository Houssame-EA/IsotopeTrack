"""The background around each point, where it is not the same during the whole run.

Detection finds one background for a run. Where the real background is higher, a particle would begin and end far
beside its peak, because the signal hardly gets down to that level, and the counts between are not its own. Here the
background follows the signal wherever it is clearly another one; where it is not, the one of the run is kept as it is.
"""
from __future__ import annotations

import math

import numpy as np

BLOCK = 20
"""Points that are taken together, at least."""

LEAST_TIME = 0.0035
"""A block is at least as long as this, in seconds, so that it is longer than a particle."""

AROUND = 0.001
"""What is this close to a point above the threshold may belong to a particle, in seconds."""

SPANS = 51, 13, 3
"""How many blocks a mean is taken over, from slow changes to fast ones. A shorter one counts only where it differs."""

CLEAR = 5.0
"""How many standard errors a mean must differ by."""

LEAST_SHARE = 0.25
"""What part of a span must be left when the particles are taken out."""


def _around(high, wide, size):
    """The indices of points and of those next to them.

    Args:
        high (np.ndarray): The indices, ascending.
        wide (int): How many points on each side.
        size (int): Number of points of the signal.

    Returns:
        np.ndarray: Each index once.
    """
    marks = np.zeros(size + 1, dtype=np.int32)
    np.add.at(marks, np.maximum(high - wide, 0), 1)
    np.add.at(marks, np.minimum(high + wide + 1, size), -1)
    return np.flatnonzero(np.cumsum(marks[:-1]))


def _blocks(signal, outside, block, wide):
    """What the points without particles add up to in each block.

    Args:
        signal (np.ndarray): Counts of every point.
        outside (np.ndarray): Indices of the points that are no background.
        block (int): Points of a block.
        wide (int): How many points beside those are left out too.

    Returns:
        tuple[np.ndarray, np.ndarray, np.ndarray]: How many there are, their sum and the sum of their squares. The
        last block also has the points that are left at the end.
    """
    count = len(signal) // block
    edges = np.arange(count) * block
    left = _around(outside, wide, len(signal))
    kept = signal.astype(np.float64)
    kept[left] = 0.0
    sizes = np.full(count, block, dtype=np.float64)
    sizes[-1] += len(signal) - count * block
    sizes -= np.bincount(np.minimum(left // block, count - 1), minlength=count)
    return sizes, np.add.reduceat(kept, edges), np.add.reduceat(kept * kept, edges)


def _over(values, span):
    """The sum over some blocks around each block, fewer at the ends."""
    before = np.concatenate(([0.0], np.cumsum(values)))
    here = np.arange(len(values))
    return before[np.minimum(here + span // 2 + 1, len(values))] - before[np.maximum(here - span // 2, 0)]


def local_background(signal, background, threshold, dwell):
    """The background around each point of a signal.

    Args:
        signal (np.ndarray): Counts of every point; NaN where nothing was measured.
        background (float): The background of the whole run.
        threshold (float): Its detection threshold.
        dwell (float): Time of one point, in seconds.

    Returns:
        float | np.ndarray: *background* itself when it holds for the whole run, else one value per point.
    """
    block = max(BLOCK, math.ceil(LEAST_TIME / dwell)) if dwell > 0 else BLOCK
    outside = np.flatnonzero(~(signal < threshold))
    if not len(outside) or len(signal) < 10 * block:
        return background
    sizes, sums, squares = _blocks(signal, outside, block, math.ceil(AROUND / dwell) if dwell > 0 else 1)
    if sizes.sum() < 10 * block:
        return background
    mean = sums.sum() / sizes.sum()
    spread = max(squares.sum() / sizes.sum() - mean * mean, 1e-12)
    lopsided = (CLEAR ** 2 - 1) / 6 * spread / max(mean, 1e-12)
    level = np.full(len(sizes), mean)
    for span in SPANS:
        points = _over(sizes, span)
        there = points >= LEAST_SHARE * span * block
        found = _over(sums, span) / np.maximum(points, 1.0)
        points = np.maximum(points, 1.0)
        clear = there & (np.abs(found - level) > CLEAR * np.sqrt(spread / points) + lopsided / points)
        level = np.where(clear, found, level)
    if np.all(level == mean):
        return background
    centres = (np.arange(len(level)) + 0.5) * block
    level = np.where(level == mean, background, np.maximum(background + level - mean, 0.0))
    return np.interp(np.arange(len(signal)), centres, level)


def dwell_of(time):
    """The time of one point.

    Args:
        time (np.ndarray | None): Time of each point, in seconds.

    Returns:
        float: 0 when it is not known.
    """
    return float(np.median(np.diff(time[:1000]))) if time is not None and len(time) > 1 else 0.0
