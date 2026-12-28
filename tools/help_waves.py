"""An example for the page Peak Integration: narrow particles on a high background with waves.

The signal is simulated and always the same, so the real counts of each particle are known. It is searched with the
code of the detection.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from core.detection.background import ends_of
from core.detection.points import integration_level

DWELL_S = 0.002
"""Time of one point, in seconds."""

BACKGROUND, NOISE, WAVES = 2700.0, 95.0, 120.0
"""Counts of the background, and how far noise and waves move it."""

THRESHOLD = 3550.0
REAL = 4000.0
"""Counts of each particle."""

SHAPE = 0.1, 0.45, 0.3, 0.1, 0.05
"""How the counts of a particle are spread over its points."""

POINTS, APART = 60_000, 150
SHOWN = 80
"""Points that are shown."""

USUAL = 0.05
"""The particle that is shown has not a larger error than this, like most of them."""

METHODS = "Background", "Midpoint", "Threshold"
WITHOUT = "Background, before"
"""A particle ends only where the signal is down at the background, as until version 1.15."""


@dataclass(frozen=True)
class WavyEvent:
    """A part of the signal with one particle in the middle.

    Attributes:
        signal (np.ndarray): Counts of the points that are shown.
        particles (dict[str, list[dict]]): What each method finds there, and :data:`WITHOUT`.
        main (dict[str, dict]): The particle in the middle.
        levels (dict[str, float]): What each method subtracts.
        errors (dict[str, float]): Mean error of all particles of the signal, 0.2 for 20 % too much.
        count (int): How many particles these are.
    """

    signal: np.ndarray
    particles: dict
    main: dict
    levels: dict
    errors: dict
    count: int


def _signal():
    """The whole signal and where its particles are highest."""
    random = np.random.default_rng(7)
    slow = np.convolve(random.standard_normal(POINTS), np.ones(20), "same")
    signal = BACKGROUND + WAVES * slow / slow.std() + NOISE * random.standard_normal(POINTS)
    tops = np.arange(APART, POINTS - APART, APART)
    for beside, share in enumerate(SHAPE):
        signal[tops - 1 + beside] += REAL * share
    return signal, tops


def _own(particles, tops):
    """The particle that has each of some points."""
    starts = np.array([particle["left_idx"] for particle in particles])
    return [particles[place] for place in np.searchsorted(starts, tops, "right") - 1]


@lru_cache(maxsize=1)
def wavy_event():
    """The example; worked out once.

    Returns:
        WavyEvent: A part with the particle that would get the most counts of a wave.
    """
    from processing.peak_detection import PeakDetection
    signal, tops = _signal()
    time = np.arange(POINTS) * DWELL_S
    ends = ends_of(signal, BACKGROUND, THRESHOLD, DWELL_S)
    find = PeakDetection().find_particles_safe
    found = {name: [particle for particle in find(
        time, signal, BACKGROUND, THRESHOLD, ends=None if name == WITHOUT else ends,
        integration_method="Background" if name == WITHOUT else name) if particle] for name in (*METHODS, WITHOUT)}
    own = {name: _own(particles, tops) for name, particles in found.items()}
    counts = {name: np.array([particle["total_counts"] for particle in particles]) for name, particles in own.items()}
    usual = np.abs(counts["Background"] / REAL - 1) < USUAL
    fits = np.array([max(top - before["left_idx"], before["right_idx"] - top) < SHOWN // 2 - 5
                     for before, top in zip(own[WITHOUT], tops)])
    place = int(np.argmax(np.where(usual & fits, counts[WITHOUT], 0.0)))
    first = int(tops[place]) - SHOWN // 2
    inside = {name: [{**particle, "left_idx": particle["left_idx"] - first, "right_idx": particle["right_idx"] - first}
                     for particle in particles
                     if particle["left_idx"] >= first and particle["right_idx"] < first + SHOWN]
              for name, particles in found.items()}
    return WavyEvent(
        signal=signal[first:first + SHOWN], particles=inside,
        main={name: next(p for p in particles if p["left_idx"] <= SHOWN // 2 <= p["right_idx"])
              for name, particles in inside.items()},
        levels={name: float(integration_level(BACKGROUND, THRESHOLD, name)) for name in (*METHODS, WITHOUT)},
        errors={name: float(values.mean() / REAL - 1) for name, values in counts.items()}, count=len(tops))
