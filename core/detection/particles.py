"""Building particles from the peaks found for each isotope."""
from __future__ import annotations

from itertools import chain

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
