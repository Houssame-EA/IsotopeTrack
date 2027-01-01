"""The numbers worked out from the particles that were detected.

They come from the detected peaks, the calibration and the signals each time
they are shown, and are kept nowhere.
"""
from __future__ import annotations

import weakref
from dataclasses import dataclass

import numpy as np

from core.detection.exclusions import regions_of
from core.model import kept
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
    signal = (window.data_by_sample.get(sample) or {}).get(isotope.name)
    everything = sum(len(peaks) for peaks in detected.values())
    return Summary(
        particles=len(counts),
        per_ml=window.particles_per_ml(sample, len(counts), isotope.name),
        counts=_total_mean_median(counts),
        mass=_total_mean_median(counts / per_fg if per_fg > 0 else ()),
        mean_signal=0.0 if signal is None else mean_signal(window, sample, isotope.name, signal),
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
    return [(isotope, *mean_std_signal(window, sample, isotope.name, channels[isotope.name]))
            for isotope in sorted(window.isotopes) if isotope.name in channels]


def mean_signals(window, known=None, progress=lambda done: None):
    """The mean signal of every selected isotope in every sample.

    Exclusion regions and blanked points are left out, as in :func:`summary_of`.

    Args:
        window (MainWindow): Window holding the project.
        known (dict | None): What an earlier call worked out. A signal that is
            still the same is not read again; the new ones are added.
        progress (callable): Called with the number of samples that are done.

    Returns:
        dict[str, dict[str, float]]: Mean counts by sample and isotope, without
        those that cannot be worked out.
    """
    known = {} if known is None else known
    before, means = dict(known), {}
    known.clear()
    for done, (sample, channels) in enumerate(window.data_by_sample.items()):
        progress(done)
        means[sample] = {}
        time = window.time_array_by_sample.get(sample)
        for isotope in window.isotopes:
            signal = kept(channels, isotope.name)
            if signal is None:
                continue
            left_out = repr(list(regions_of(window._exclusion_regions_by_sample.get(sample), isotope.name)))
            entry = before.get((sample, isotope.name))
            if entry is None or entry[0]() is not signal or entry[1] != (id(time), left_out):
                entry = _weak(signal), (id(time), left_out), mean_signal(
                    window, sample, isotope.name, channels[isotope.name], default=float("nan"))
            known[sample, isotope.name] = entry
            if np.isfinite(entry[2]):
                means[sample][isotope.name] = entry[2]
    return means


def _weak(signal):
    """How to find a signal again as long as it is in memory."""
    try:
        return weakref.ref(signal)
    except TypeError:
        return lambda: None
