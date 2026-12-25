"""The numbers worked out from the particles that were detected.

They come from the detected peaks, the calibration and the signals each time
they are shown, and are kept nowhere.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from processing import detection_registry
from utils.signal_stats import mean_signal, mean_std_signal


@dataclass(frozen=True)
class Summary:
    """The particles of an isotope in a sample, in numbers.

    Attributes:
        particles (int): How many were detected.
        per_ml (float): Particles per mL of the sample, with its dilution.
        counts (tuple[float, float, float]): Total, mean and median counts.
        mass (tuple[float, float, float]): Total, mean and median mass in fg;
            zeros without a calibration.
        mean_signal (float): Mean of the signal that was analysed, in counts.
        background (float): Background, in counts.
        threshold (float): Detection threshold, in counts.
        method (str): Name of the detection method.
        share (float): Percent of the peaks of all isotopes in the sample.
    """

    particles: int
    per_ml: float
    counts: tuple
    mass: tuple
    mean_signal: float
    background: float
    threshold: float
    method: str
    share: float


def _total_mean_median(values):
    if not len(values):
        return 0.0, 0.0, 0.0
    return float(np.sum(values)), float(np.mean(values)), float(np.median(values))


def summary_of(window, sample, isotope):
    """The numbers of an isotope in a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.
        isotope (Isotope): The isotope.

    Returns:
        Summary | None: None when the isotope was not detected in the sample yet.
    """
    detected = window.sample_detected_peaks.get(sample) or {}
    if isotope.name not in detected:
        return None
    counts = np.array([peak["total_counts"] for peak in detected[isotope.name] if peak], dtype=float)
    per_fg = window.calibration.counts_per_fg(isotope.name) or 0
    levels = (window.element_thresholds.get(sample) or {}).get(isotope.name) or {}
    channels = window.data_by_sample.get(sample) or {}
    channel = window.find_closest_isotope(isotope.mass, channels)
    everything = sum(len(peaks) for peaks in detected.values())
    return Summary(
        particles=len(counts),
        per_ml=window.particles_per_ml(sample, len(counts), isotope.name),
        counts=_total_mean_median(counts),
        mass=_total_mean_median(counts / per_fg if per_fg > 0 else ()),
        mean_signal=0.0 if channel is None else mean_signal(
            window, sample, isotope.name, channels[channel]),
        background=float(np.mean(levels.get("background", 0))),
        threshold=float(np.mean(levels.get("threshold", 0))),
        method=detection_registry.method_text(levels),
        share=100 * len(counts) / everything if everything else 0.0,
    )


def mean_counts(window, sample):
    """The mean signal of every selected isotope in a sample, and its spread.

    Exclusion regions and blanked points are left out, as in :func:`summary_of`.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.

    Returns:
        list[tuple[Isotope, float, float]]: The isotope, the mean and the
        standard deviation in counts, by mass; without the isotopes that the
        sample was not measured with.
    """
    channels = window.data_by_sample.get(sample) or {}
    found = []
    for isotope in sorted(window.isotopes):
        channel = window.find_closest_isotope(isotope.mass, channels)
        if channel is not None:
            found.append((isotope, *mean_std_signal(
                window, sample, isotope.name, channels[channel])))
    return found


def mean_signals(window):
    """The mean signal of every selected isotope in every sample.

    Exclusion regions and blanked points are left out, as in :func:`summary_of`.

    Args:
        window (MainWindow): Window holding the project.

    Returns:
        dict[str, dict[str, float]]: Mean counts by sample and isotope, without
        those that cannot be worked out.
    """
    means = {}
    for sample, channels in window.data_by_sample.items():
        means[sample] = {}
        for isotope in window.isotopes:
            channel = window.find_closest_isotope(isotope.mass, channels)
            if channel is None:
                continue
            mean = mean_signal(window, sample, isotope.name, channels[channel], default=float("nan"))
            if np.isfinite(mean):
                means[sample][isotope.name] = mean
    return means
