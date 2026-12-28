"""The points of a signal that belong to its peaks, to show them on a plot.

A peak keeps its first and last point (``left_idx`` and ``right_idx``) and the
level that its counts were summed from (``integration_method``).
"""
from __future__ import annotations

import numpy as np


def peaks_in(signal, peaks):
    """The peaks that lie in a signal.

    Args:
        signal (np.ndarray): Counts of every point.
        peaks (list[dict | None] | None): Peaks, None where one was rejected.

    Returns:
        list[dict]: Those that start before its end.
    """
    return [peak for peak in peaks or () if peak and peak["left_idx"] < len(signal)]


def _points(signal, peaks):
    """The indices of all points of the peaks, one peak after the other.

    Returns:
        tuple[np.ndarray, np.ndarray]: The indices, and how many each peak has.
    """
    count = len(peaks)
    starts = np.fromiter((peak["left_idx"] for peak in peaks), np.intp, count)
    ends = np.fromiter((peak["right_idx"] for peak in peaks), np.intp, count) + 1
    sizes = np.minimum(ends, len(signal)) - starts
    before = np.cumsum(sizes) - sizes
    return np.repeat(starts - before, sizes) + np.arange(sizes.sum()), sizes


def integration_level(background, threshold, method):
    """The level that the counts of a peak are summed from.

    Args:
        background (float | np.ndarray): Background, one value or one per point.
        threshold (float | np.ndarray): Detection threshold, likewise.
        method (str): ``"Background"``, ``"Threshold"`` or ``"Midpoint"``.

    Returns:
        float | np.ndarray: One value or one per point.
    """
    if method == "Threshold":
        return threshold
    if method == "Midpoint":
        return (background + threshold) / 2.0
    return background


def integrated_points(signal, peaks, background, threshold):
    """The points whose counts were summed, those above the integration level.

    Args:
        signal (np.ndarray): Counts of every point.
        peaks (list[dict]): Peaks that lie in it, see :func:`peaks_in`.
        background (float | np.ndarray): Background, one value or one per point.
        threshold (float | np.ndarray): Detection threshold, likewise.

    Returns:
        np.ndarray: Their indices, one peak after the other.
    """
    points, sizes = _points(signal, peaks)
    counts = signal[points]
    methods = [peak.get("integration_method", "Background") for peak in peaks]
    summed = np.zeros(len(points), dtype=bool)
    for method in set(methods):
        level = integration_level(background, threshold, method)
        summed |= (np.repeat([other == method for other in methods], sizes)
                   & (counts > (level[points] if np.ndim(level) else level)))
    return points[summed]


def highest_points(signal, peaks):
    """The highest point of each peak, the first one when several are as high.

    Args:
        signal (np.ndarray): Counts of every point.
        peaks (list[dict]): Peaks that lie in it, see :func:`peaks_in`.

    Returns:
        np.ndarray: The index of each peak's highest point.
    """
    points, sizes = _points(signal, peaks)
    if not len(points):
        return points
    counts = np.where(np.isnan(signal[points]), -np.inf, signal[points])
    first = np.cumsum(sizes) - sizes
    top = np.flatnonzero(counts == np.repeat(np.maximum.reduceat(counts, first), sizes))
    return points[top[np.searchsorted(top, first)]]
