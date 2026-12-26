"""Building particles from the peaks found for each isotope."""
from __future__ import annotations

from itertools import chain

import numpy as np

from core.model.columns import unwrapped
from core.model.particles import ParticleTable


def _together(start1, end1, start2, end2, percentage):
    """Whether two time ranges share at least *percentage* % of either of them."""
    shared = min(end1, end2) - max(start1, start2)
    if shared <= 0 or end1 <= start1 or end2 <= start2:
        return False
    return max(shared / (end1 - start1) * 100, shared / (end2 - start2) * 100) >= percentage


def particles_from_peaks(starts, ends, labels, counts, min_overlap_percentage=75.0):
    """Put the peaks of all isotopes that come at the same time in one particle.

    The peaks are taken in the order of their start. Each one joins the
    particle before it when enough of either overlaps, else it starts a new
    particle. Two peaks of one isotope in the same particle are added up.

    Args:
        starts (Sequence[float]): Start of each peak, in s.
        ends (Sequence[float]): End of each peak, in s.
        labels (Sequence[str]): Isotope label of each peak.
        counts (Sequence[float]): Counts of each peak.
        min_overlap_percentage (float): Part of the peak or of the particle
            that must overlap for them to be one.

    Returns:
        ParticleTable: The particles, with their ``start_time``, ``end_time``
        and ``elements``.
    """
    counts = [unwrapped(value) for value in counts]
    begins, finishes, held = [], [], []
    for i in sorted(range(len(starts)), key=starts.__getitem__):
        start, end, label = starts[i], ends[i], labels[i]
        if not held or not _together(start, end, begins[-1], finishes[-1],
                                     min_overlap_percentage):
            begins.append(start)
            finishes.append(end)
            held.append({label: counts[i]})
            continue
        finishes[-1] = max(finishes[-1], end)
        begins[-1] = min(begins[-1], start)
        mine = held[-1]
        mine[label] = mine[label] + counts[i] if label in mine else counts[i]
    position = {label: j for j, label in enumerate(dict.fromkeys(chain.from_iterable(held)))}
    return ParticleTable.from_counts(
        begins, finishes, [len(mine) for mine in held], list(position),
        [position[label] for mine in held for label in mine],
        list(chain.from_iterable(mine.values() for mine in held)))


def particles_from_groups(groups, starts, ends, isotope, counts, names):
    """Make the particles of peaks that are already put together.

    Args:
        groups (np.ndarray): For each peak the number of its particle, see
            :func:`core.detection.coincidence.group`.
        starts (np.ndarray): Start of each peak, in s.
        ends (np.ndarray): End of each peak, in s.
        isotope (np.ndarray): Position of its isotope in *names*.
        counts (np.ndarray): Its counts. Two peaks of one isotope in the same
            particle are added up.
        names (Sequence[str]): Names of the isotopes.

    Returns:
        ParticleTable: The particles in the order of their start.
    """
    if not len(groups):
        return particles_from_peaks([], [], [], [])
    many = int(groups.max()) + 1
    begins, finishes = np.full(many, np.inf), np.full(many, -np.inf)
    np.minimum.at(begins, groups, starts)
    np.maximum.at(finishes, groups, ends)
    order = np.argsort(begins, kind="stable")
    place = np.empty(many, dtype=np.int64)
    place[order] = np.arange(many)
    entries = place[groups] * len(names) + isotope
    held, first, entry = np.unique(entries, return_index=True, return_inverse=True)
    total = np.bincount(entry, weights=counts)
    particle, mine = held // len(names), held % len(names)
    within = np.lexsort((starts[first], particle))
    particle, mine, total = particle[within], mine[within], total[within]
    labels, position = np.unique(mine, return_index=True)
    labels = labels[np.argsort(position)]
    column = np.empty(len(names), dtype=np.int64)
    column[labels] = np.arange(len(labels))
    return ParticleTable.from_counts(
        begins[order], finishes[order], np.bincount(particle, minlength=many),
        [names[i] for i in labels], column[mine], total)
