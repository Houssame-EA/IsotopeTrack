"""Putting the peaks of the samples together into particles, with the method the user chose.

``Overlap`` puts two peaks together that share enough of their time, see
:mod:`core.detection.particles`. ``Peak centre`` compares the moments at which
they arrive, see :mod:`core.detection.coincidence`. What it needs is learned
from all samples that have the same dwell time, and kept by dwell time in
``window.coincidence_rules``, so that one sample can be put together again
alone, also after the project was closed.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.detection import coincidence
from core.detection.particles import particles_from_groups, particles_from_peaks
from core.model import isotopes_by_name
from core.model.columns import unwrapped

OVERLAP, CENTRE = "overlap", "centre"

LABELS = {OVERLAP: "Overlap", CENTRE: "Peak centre (Dev new)"}
"""Name of each method for the user, in the order of the menu."""

DEFAULT_METHOD = CENTRE
"""The method of a new project. Projects of version 1.15 and older have the overlap."""

DEFAULT_PERCENTAGE = 70.0
"""Part of a peak that has to overlap, when that method is chosen in a new project."""

FORMER_PERCENTAGE = 75.0
"""The same in projects of version 1.15 and older, which could not change it."""


@dataclass(frozen=True)
class Learned:
    """What the peak centre method uses for a sample, for the user.

    Attributes:
        half_width (float): Largest distance from the usual one, in s.
        offsets (dict[str, float]): How much later than the others each isotope
            comes, in s.
        dwell (float): Dwell time of the sample, in s.
        samples (int): Number of samples with this dwell time.
    """

    half_width: float
    offsets: dict
    dwell: float
    samples: int


def from_project(window, saved):
    """Use the method that a project was saved with.

    Args:
        window (MainWindow): Window that is given the project.
        saved (dict): Its settings; a project of version 1.15 or older has only
            the percentage.
    """
    window.coincidence_method = saved.get("coincidence_method", OVERLAP)
    window.coincidence_rules = saved.get("coincidence_rules") or {}
    window.overlap_threshold_percentage = saved.get(
        "overlap_threshold_percentage", FORMER_PERCENTAGE)


def _dwell(window, sample):
    """Dwell time of a sample in s, None without a time axis."""
    time = window.time_array_by_sample.get(sample)
    if time is None or len(time) < 2:
        return None
    return float(np.median(np.diff(time[:1000])))


def _key(dwell):
    """Under which name the rule of a dwell time is kept, its length in µs."""
    return f"{dwell * 1e6:.0f}"


def _names(window):
    return sorted(isotopes_by_name(window.selected_isotopes))


def _peaks(window, sample, names):
    """The peaks of the selected isotopes in a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
        names (list[str]): Names of the isotopes.

    Returns:
        coincidence.Peaks: Without isotopes of which the sample has no signal.
    """
    signals = window.data_by_sample.get(sample) or {}
    levels = window.element_thresholds.get(sample) or {}
    detected = window.sample_detected_peaks.get(sample) or {}
    parts = []
    for i, name in enumerate(names):
        found = [peak for peak in detected.get(name) or () if peak]
        if not found or signals.get(name) is None:
            continue
        first = np.array([peak["left_idx"] for peak in found], dtype=np.int64)
        last = np.array([peak["right_idx"] for peak in found], dtype=np.int64)
        background = (levels.get(name) or {}).get("background", 0)
        parts.append((
            np.full(len(found), i), first, last,
            np.array([unwrapped(peak["total_counts"]) for peak in found], dtype=float),
            coincidence.centres(signals[name], background, first, last)))
    if not parts:
        return coincidence.Peaks(*(np.zeros(0, dtype=np.int64),) * 3, *(np.zeros(0),) * 2)
    return coincidence.Peaks(*map(np.concatenate, zip(*parts)))


def learn(window, progress=lambda: None):
    """Learn the allowed distance again from the peaks of all samples.

    Args:
        window (MainWindow): Window holding the project.
        progress (callable): Called after each sample.

    Returns:
        bool: Whether particles of other samples can change by it. Always False
        with the overlap method, which learns nothing.
    """
    if window.coincidence_method != CENTRE:
        return False
    names, by_dwell = _names(window), {}
    for sample in window.sample_detected_peaks:
        dwell = _dwell(window, sample)
        if dwell is not None:
            by_dwell.setdefault(_key(dwell), (dwell, []))[1].append(sample)

    def peaks_of(samples):
        for sample in samples:
            yield _peaks(window, sample, names)
            progress()

    rules = {}
    for key, (dwell, samples) in by_dwell.items():
        rule = coincidence.learn(peaks_of(samples), dwell, names)
        rules[key] = rule and rule.to_project()
    changed = rules != window.coincidence_rules
    window.coincidence_rules = rules
    return changed


def learned(window, sample):
    """What the peak centre method uses for a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.

    Returns:
        Learned | None: None before the first detection, and when no elements
        come together more often than by chance.
    """
    dwell = _dwell(window, sample)
    rule = window.coincidence_rules.get(_key(dwell)) if dwell is not None else None
    if not rule:
        return None
    alike = sum(_key(mine) == _key(dwell) for mine in
                (_dwell(window, other) for other in window.sample_detected_peaks)
                if mine is not None)
    return Learned(rule["half_width"], rule["offsets"], dwell, alike)


def particles(window, sample):
    """Put the peaks of a sample together with the method of the project.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name, of a sample with a time axis.

    Returns:
        ParticleTable: Its particles.
    """
    time = window.time_array_by_sample[sample]
    if window.coincidence_method == CENTRE:
        return _by_centre(window, sample, time)
    selected = isotopes_by_name(window.selected_isotopes)
    starts, ends, labels, counts = [], [], [], []
    for name, peaks in window.sample_detected_peaks[sample].items():
        peaks = [peak for peak in peaks or () if peak]
        if not peaks or name not in selected:
            continue
        starts.extend(time[[peak["left_idx"] for peak in peaks]])
        ends.extend(time[[peak["right_idx"] for peak in peaks]])
        labels.extend([name] * len(peaks))
        counts.extend(peak["total_counts"] for peak in peaks)
    return particles_from_peaks(starts, ends, labels, counts, window.overlap_threshold_percentage)


def _by_centre(window, sample, time):
    dwell = _dwell(window, sample)
    names = _names(window)
    if dwell is None:
        dwell = coincidence.SHORTEST_STEP
    if _key(dwell) not in window.coincidence_rules:
        learn(window)
    rule = window.coincidence_rules.get(_key(dwell))
    peaks = _peaks(window, sample, names)
    groups = coincidence.group(peaks, rule and coincidence.Rule.from_project(rule), dwell, names)
    return particles_from_groups(groups, time[peaks.first], time[peaks.last], peaks.isotope,
                                 peaks.counts, names)
