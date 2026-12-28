"""The signal of an isotope in a sample, with what was detected in it."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.detection.background import dwell_of, local_background
from core.detection.exclusions import kept_points, regions_of
from core.detection.points import peaks_in
from core.model import Isotope


@dataclass(frozen=True)
class Trace:
    """What a plot needs to show an isotope of a sample.

    Attributes:
        isotope (Isotope): The isotope.
        time (np.ndarray | None): Time of each point in seconds, None when the
            sample has no time axis that fits the signal.
        signal (np.ndarray): Counts of each point.
        peaks (list[dict] | None): Its peaks, None when it was not detected yet.
        background (float | np.ndarray): Background, one value or one per point.
        threshold (float | np.ndarray): Detection threshold, likewise.
    """

    isotope: Isotope
    time: np.ndarray | None
    signal: np.ndarray
    peaks: list | None
    background: float | np.ndarray
    threshold: float | np.ndarray

    def peaks_between(self, start, end):
        """The peaks that have a part in a time range.

        Args:
            start (float): Its start, in seconds.
            end (float): Its end.

        Returns:
            list[dict]: In the order of the peaks.
        """
        first = np.searchsorted(self.time, start)
        after = np.searchsorted(self.time, end, side="right")
        return [peak for peak in self.peaks or ()
                if peak["left_idx"] < after and peak["right_idx"] >= first]


def used_signal(window, sample, name, signal):
    """A signal without the times that the user leaves out.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        name (str): Name of the isotope.
        signal (np.ndarray): Its counts.

    Returns:
        np.ndarray: NaN at these times; the signal itself when there are none.
    """
    time = window.time_array_by_sample.get(sample)
    regions = regions_of(window._exclusion_regions_by_sample.get(sample), name)
    if not regions or time is None or len(time) != len(signal):
        return signal
    return np.where(kept_points(time, regions), signal, np.nan)


def _background(signal, time, levels):
    """The background that the peaks of an isotope were summed from, one value or one per point."""
    background, threshold = levels.get("background", 0), levels.get("threshold", 0)
    if not levels.get("local_background"):
        return background
    return local_background(signal, background, threshold, dwell_of(time))


def trace_of(window, sample, isotope):
    """The signal of an isotope in a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.
        isotope (Isotope | None): The isotope.

    Returns:
        Trace | None: None when the sample was measured without the isotope.
    """
    channels = window.data_by_sample.get(sample) or {}
    if isotope is None or isotope.name not in channels:
        return None
    signal = channels[isotope.name]
    time = window.time_array_by_sample.get(sample)
    detected = window.sample_detected_peaks.get(sample) or {}
    levels = (window.element_thresholds.get(sample) or {}).get(isotope.name) or {}
    return Trace(
        isotope=isotope,
        time=time if time is not None and len(time) == len(signal) else None,
        signal=signal,
        peaks=peaks_in(signal, detected[isotope.name]) if isotope.name in detected else None,
        background=_background(signal, time, levels),
        threshold=levels.get("threshold", 0),
    )
