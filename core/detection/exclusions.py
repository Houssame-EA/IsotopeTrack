"""Exclusion regions: the time ranges of a sample that are left out.

A region is a dictionary, as a project file holds it: its ``bounds`` in seconds,
its ``scope``, ``"sample"`` when it counts for every isotope or ``"element"``
when it counts for one, and that isotope as ``element_key``.
"""
from __future__ import annotations

import numpy as np


def regions_of(regions, isotope):
    """The regions that count for an isotope.

    Args:
        regions (list[dict] | None): Every region of the sample.
        isotope (str | None): Its name, such as ``"56Fe"``.

    Returns:
        list[dict]: Those of the whole sample and those of the isotope.
    """
    return [region for region in regions or ()
            if region.get("scope") == "sample" or region.get("element_key") == isotope]


def after_editing(regions, shown, isotope):
    """The regions of a sample after those on the plot were changed.

    Args:
        regions (list[dict] | None): Every region of the sample before.
        shown (list[tuple[float, float, str]]): Start, end and scope of the
            ones now on the plot, which shows those of one isotope.
        isotope (str | None): The isotope on the plot.

    Returns:
        list[dict]: The new ones, and the regions of the other isotopes as
        they were.
    """
    on_plot = regions_of(regions, isotope)
    return [region for region in regions or () if region not in on_plot] + [
        {"bounds": (float(start), float(end)), "scope": scope,
         "element_key": None if scope == "sample" else isotope}
        for start, end, scope in shown]


def kept_points(time, regions):
    """Which points of a signal are outside every region.

    Args:
        time (np.ndarray): Time of each point, in seconds.
        regions (list[dict]): The regions that count.

    Returns:
        np.ndarray: True for the points to use.
    """
    time = np.asarray(time)
    kept = np.ones(len(time), dtype=bool)
    for region in regions:
        start, end = sorted(region["bounds"])
        kept &= ~((time >= start) & (time <= end))
    return kept


def excluded_ranges(regions, begin, end):
    """The time that the regions take from a measurement.

    Args:
        regions (list[dict]): The regions that count.
        begin (float): Start of the measurement, in seconds.
        end (float): End of the measurement, in seconds.

    Returns:
        list[tuple[float, float]]: Start and end of each range, in order.
        Regions that overlap are one range.
    """
    ranges = []
    for start, stop in sorted(tuple(sorted(region["bounds"])) for region in regions):
        start, stop = max(float(start), begin), min(float(stop), end)
        if stop <= start:
            continue
        if ranges and start <= ranges[-1][1]:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], stop))
        else:
            ranges.append((start, stop))
    return ranges


def without_regions(signal, time, regions):
    """A signal in which nothing can be detected inside the regions.

    The points inside get the median of the others, which leaves the
    background as it is.

    Args:
        signal (np.ndarray): Counts of each point.
        time (np.ndarray | None): Time of each point, in seconds.
        regions (list[dict]): The regions that count.

    Returns:
        np.ndarray: The signal itself when no point is inside.
    """
    if not regions or time is None or len(time) != len(signal):
        return signal
    kept = kept_points(time, regions)
    if kept.all():
        return signal
    changed = np.array(signal, dtype=float)
    changed[~kept] = np.median(changed[kept]) if kept.any() else 0.0
    return changed


def peaks_outside(peaks, time, regions):
    """The peaks whose middle is outside every region.

    Args:
        peaks (list[dict]): Peaks of one isotope.
        time (np.ndarray): Time of each point, in seconds.
        regions (list[dict]): The regions that count.

    Returns:
        list[dict]: The peaks to keep.
    """
    if not regions or not peaks:
        return peaks
    middle = np.array([(time[peak["left_idx"]] + time[peak["right_idx"]]) / 2 for peak in peaks])
    return [peak for peak, keep in zip(peaks, kept_points(middle, regions)) if keep]
