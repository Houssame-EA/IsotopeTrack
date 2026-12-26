"""Which peaks of different isotopes belong to one particle, from the moment they arrive.

All elements of a particle reach the detector together, so the moments at which
half of the counts of each peak have arrived, their centres, are close. Two
particles that only meet can have any distance. In a histogram of the distances
between the centres, real particles are a narrow peak and chance is flat. That
gives the distance that is allowed, without a setting: :func:`learn` finds it
from the peaks of all samples that have the same dwell time, together with how
much earlier or later each isotope usually comes, and :func:`group` puts the
peaks of one sample together.

Distances are counted in steps of 0.2 ms, or of one dwell when it is longer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.special import gammainc

SHORTEST_STEP = 0.2044e-3
"""Length of a step in s, when the dwell time is not longer."""

SIDE = 12
"""Steps on each side in which the distances between two peaks are looked at."""

FINE = 20
"""Bins per step in which the distances are counted."""

HALF_STEP = FINE // 2
"""Fine bins in half a step, the bin in which a narrow peak is looked for."""

WIDEST = 3
"""Steps that a narrow peak may reach on each side of its highest bin."""

CLEAR = 5
"""How far a narrow peak has to be above chance, in standard deviations."""

ENOUGH_PAIRS = 30
"""Real pairs of two isotopes from which the usual distance is taken."""

FEW_PAIRS = 8
"""As :data:`ENOUGH_PAIRS`, when no two isotopes have as many."""

LARGEST_CHANCE = 0.05
"""Two isotopes that come together this easily by chance are never put together."""


@dataclass(frozen=True)
class Peaks:
    """The peaks of one sample, one entry of each array per peak.

    Attributes:
        isotope (np.ndarray): Position of the isotope in the list of names.
        first (np.ndarray): First point of the peak.
        last (np.ndarray): Last point of the peak.
        counts (np.ndarray): Counts of the peak.
        centre (np.ndarray): Where half of the counts have arrived, in points.
    """

    isotope: np.ndarray
    first: np.ndarray
    last: np.ndarray
    counts: np.ndarray
    centre: np.ndarray

    def __len__(self):
        return len(self.isotope)


@dataclass(frozen=True)
class Rule:
    """What :func:`learn` found in the samples of one dwell time.

    Attributes:
        half_width (float): Largest distance from the usual one, in s.
        offsets (dict[str, float]): By isotope, how much later than the others
            it usually comes, in s.
        apart (frozenset[tuple[str, str]]): Isotopes that only come together by
            chance, in the order of their names.
        pairs (int): Number of pairs of isotopes with a narrow peak.
    """

    half_width: float
    offsets: dict = field(default_factory=dict)
    apart: frozenset = frozenset()
    pairs: int = 0

    def to_project(self):
        """The rule as plain values, for a project file.

        Returns:
            dict: What :meth:`from_project` reads.
        """
        return {"half_width": self.half_width, "offsets": dict(self.offsets),
                "apart": sorted(self.apart), "pairs": self.pairs}

    @classmethod
    def from_project(cls, saved):
        """Read what :meth:`to_project` gave.

        Args:
            saved (dict): The plain values.

        Returns:
            Rule: The rule.
        """
        return cls(float(saved["half_width"]), dict(saved["offsets"]),
                   frozenset(tuple(pair) for pair in saved["apart"]), int(saved["pairs"]))


def step_of(dwell):
    """The step in which distances are counted.

    Args:
        dwell (float): Dwell time in s.

    Returns:
        float: Its length in s.
    """
    return max(dwell, SHORTEST_STEP)


def centres(signal, background, first, last):
    """Where half of the counts above the background of each peak have arrived.

    The counts of a point are spread evenly over its dwell time, so the centre
    of a peak with one point is that point.

    Args:
        signal (np.ndarray): Counts of each point of the sample.
        background (float | np.ndarray): Background, also one for each point.
        first (np.ndarray): First point of each peak.
        last (np.ndarray): Last point of each peak.

    Returns:
        np.ndarray: The centres in points, the middle of a peak without counts.
    """
    first, last = np.asarray(first, dtype=np.int64), np.asarray(last, dtype=np.int64)
    if not len(first):
        return np.zeros(0)
    sizes = last - first + 1
    begin = np.concatenate(([0], np.cumsum(sizes)))
    peak = np.repeat(np.arange(len(first)), sizes)
    points = np.arange(begin[-1]) - begin[peak] + first[peak]
    level = background[points] if np.ndim(background) else background
    counts = np.maximum(np.nan_to_num(np.asarray(signal[points], dtype=float) - level), 0)
    arrived = np.concatenate(([0.0], np.cumsum(counts)))
    total = arrived[begin[1:]] - arrived[begin[:-1]]
    half = arrived[begin[:-1]] + total / 2
    point = np.clip(np.searchsorted(arrived, half, side="left") - 1, begin[:-1], begin[1:] - 1)
    inside = np.divide(half - arrived[point], counts[point],
                       out=np.full(len(first), 0.5), where=counts[point] > 0)
    found = first + (point - begin[:-1]) - 0.5 + np.clip(inside, 0, 1)
    return np.where(total > 0, found, (first + last) / 2)


def _close_pairs(position, reach):
    """All pairs of positions that are not further apart than *reach*.

    Args:
        position (np.ndarray): Sorted positions.
        reach (float): Largest distance.

    Returns:
        tuple[np.ndarray, np.ndarray]: The first and the second of each pair.
    """
    many = np.searchsorted(position, position + reach, side="right") - np.arange(len(position)) - 1
    one = np.repeat(np.arange(len(position)), many)
    other = np.arange(len(one)) - np.repeat(np.cumsum(many) - many, many) + one + 1
    return one, other


def _count_distances(samples, dwell, isotopes):
    """How often two isotopes come at each distance.

    Args:
        samples (Iterable[Peaks]): The samples.
        dwell (float): Their dwell time in s.
        isotopes (int): Number of isotopes.

    Returns:
        tuple[np.ndarray, np.ndarray]: The keys ``first isotope * isotopes +
        second isotope`` of the pairs that were seen, and for each the number
        of pairs of peaks in each fine bin from ``-SIDE`` to ``SIDE`` steps.
    """
    bins = 2 * SIDE * FINE
    known, table = np.zeros(0, dtype=np.int64), np.zeros((0, bins), dtype=np.int32)
    for peaks in samples:
        order = np.argsort(peaks.centre, kind="stable")
        position = peaks.centre[order] * (dwell / step_of(dwell))
        isotope = peaks.isotope[order].astype(np.int64)
        one, other = _close_pairs(position, SIDE)
        a, b = isotope[one], isotope[other]
        differ = a != b
        a, b, distance = a[differ], b[differ], (position[other] - position[one])[differ]
        distance = np.where(a > b, -distance, distance)
        key = np.minimum(a, b) * isotopes + np.maximum(a, b)
        place = np.clip(((distance + SIDE) * FINE).astype(np.int64), 0, bins - 1)
        new = np.setdiff1d(key, known)
        if len(new):
            everything = np.concatenate((known, new))
            order = np.argsort(everything)
            table = np.concatenate((table, np.zeros((len(new), bins), dtype=np.int32)))[order]
            known = everything[order]
        row = np.searchsorted(known, key)
        table += np.bincount(row * bins + place,
                             minlength=len(known) * bins).reshape(-1, bins).astype(np.int32)
    return known, table


def _narrow_peaks(table):
    """Look for the narrow peak of each pair of isotopes.

    Args:
        table (np.ndarray): Second result of :func:`_count_distances`.

    Returns:
        tuple[np.ndarray, np.ndarray, np.ndarray]: For each pair, the first
        half step of the peak, the one after its last, and the number of pairs
        of peaks that are more than chance; 0 without a clear peak.
    """
    half = table.reshape(len(table), -1, HALF_STEP).sum(axis=2)
    middle = (np.arange(half.shape[1]) + 0.5) / 2 - SIDE
    chance = np.maximum(half[:, np.abs(middle) > SIDE / 2].mean(axis=1), 1e-9)
    top = np.argmax(np.where(np.abs(middle) <= SIDE / 2, half, -1), axis=1)
    rows, first, last = np.arange(len(half)), top.copy(), top.copy()
    for edge, way in ((first, -1), (last, 1)):
        growing = np.ones(len(half), dtype=bool)
        for _ in range(2 * WIDEST):
            following = np.clip(edge + way, 0, half.shape[1] - 1)
            growing &= half[rows, following] > np.maximum(2 * chance, 0.5)
            edge[growing] += way
    counted = np.concatenate((np.zeros((len(half), 1), dtype=np.int64), np.cumsum(half, axis=1)),
                             axis=1)
    inside = counted[rows, last + 1] - counted[rows, first]
    by_chance = chance * (last - first + 1)
    more = inside - by_chance
    clear = (more >= CLEAR * np.sqrt(by_chance + 1)) & (inside >= 5)
    return first, last + 1, np.where(clear, more, 0.0)


def _median(counts):
    """The median of distances of which the numbers in fine bins are known, in steps."""
    arrived = np.cumsum(counts)
    place = int(np.searchsorted(arrived, arrived[-1] / 2))
    before = arrived[place] - counts[place]
    return (place + (arrived[-1] / 2 - before) / counts[place]) / FINE - SIDE


def _usual_offsets(pairs, medians, weights, isotopes):
    """How much later than the others each isotope comes, from the distances of the pairs.

    Args:
        pairs (np.ndarray): Two isotopes per row.
        medians (np.ndarray): Usual distance of each pair.
        weights (np.ndarray): Real pairs of peaks of each.
        isotopes (int): Number of isotopes.

    Returns:
        np.ndarray: By isotope, 0 for one that is in no pair.
    """
    strength = np.sqrt(np.minimum(weights, 1000))
    rows = np.arange(len(pairs))
    system = np.zeros((len(pairs) + isotopes, isotopes))
    system[rows, pairs[:, 1]] = strength
    system[rows, pairs[:, 0]] = -strength
    system[len(pairs):] = np.eye(isotopes) / 2
    return np.linalg.lstsq(system, np.concatenate((strength * medians, np.zeros(isotopes))),
                           rcond=None)[0]


def _half_width(table, shift):
    """How far from the usual distance real particles reach, all pairs together.

    Args:
        table (np.ndarray): Fine bins of the pairs with a clear peak.
        shift (np.ndarray): Usual distance of each pair, in steps.

    Returns:
        float: Steps from which on there are hardly more than by chance.
    """
    middle = (np.arange(table.shape[1]) + 0.5) / FINE - SIDE
    distance = np.abs(middle[None, :] - shift[:, None])
    near = distance < 5
    seen = np.bincount((distance[near] * 4).astype(np.int64), weights=table[near], minlength=20)
    chance = seen[-6:].mean()
    quiet = np.flatnonzero(seen <= 2 * chance)
    return max(quiet[0], 1) / 4 if len(quiet) else 5.0


def _only_by_chance(table, shift, half_width):
    """Which pairs of isotopes are not seen together more often than by chance.

    Args:
        table (np.ndarray): Fine bins of all pairs.
        shift (np.ndarray): Usual distance of each pair, in steps.
        half_width (float): Steps that are allowed on each side of it.

    Returns:
        np.ndarray: True for those that are never put together.
    """
    middle = (np.arange(table.shape[1]) + 0.5) / FINE - SIDE
    distance = np.abs(middle[None, :] - shift[:, None])
    outside = max(half_width + 1, 4)
    seen = (table * (distance <= half_width)).sum(axis=1)
    expected = np.maximum(
        (table * (distance > outside)).sum(axis=1) * half_width / (SIDE - outside), 0.02)
    return (seen <= 2 * expected) | (gammainc(np.maximum(seen, 1), expected) > LARGEST_CHANCE)


def learn(samples, dwell, names):
    """Find the allowed distance from the peaks of samples with the same dwell time.

    Args:
        samples (Iterable[Peaks]): Their peaks.
        dwell (float): Dwell time in s.
        names (Sequence[str]): Names of the isotopes.

    Returns:
        Rule | None: None when no two isotopes come together more often than by
        chance.
    """
    keys, table = _count_distances(samples, dwell, len(names))
    if not len(keys):
        return None
    pairs = np.column_stack((keys // len(names), keys % len(names)))
    first, after, more = _narrow_peaks(table)
    clear = np.flatnonzero(more >= ENOUGH_PAIRS)
    if not len(clear):
        clear = np.flatnonzero(more >= FEW_PAIRS)
    if not len(clear):
        return None
    medians = np.array([
        _median(table[k, first[k] * HALF_STEP:after[k] * HALF_STEP]) + first[k] / 2 for k in clear])
    offsets = np.round(_usual_offsets(pairs[clear], medians, more[clear], len(names)), 2)
    shift = offsets[pairs[:, 1]] - offsets[pairs[:, 0]]
    half_width = float(_half_width(table[clear], shift[clear]))
    apart = _only_by_chance(table, shift, half_width)
    step = step_of(dwell)
    return Rule(
        half_width * step,
        {names[i]: float(offsets[i] * step) for i in np.flatnonzero(offsets)},
        frozenset(tuple(sorted((names[a], names[b]))) for a, b in pairs[apart]), len(clear))


def group(peaks, rule, dwell, names):
    """Put the peaks of a sample together into particles.

    The closest peaks are taken first. A particle has at most one peak of each
    isotope and is not longer than twice the allowed distance, except for the
    pieces of :func:`_put_pieces_back`.

    Args:
        peaks (Peaks): The peaks.
        rule (Rule | None): What :func:`learn` found, None to leave all peaks
            alone.
        dwell (float): Dwell time in s.
        names (Sequence[str]): Names of the isotopes.

    Returns:
        np.ndarray: For each peak the number of its particle, from 0 on.
    """
    if rule is None or not len(peaks):
        return np.arange(len(peaks))
    offsets = np.array([rule.offsets.get(name, 0.0) for name in names])
    moment = peaks.centre * dwell - offsets[peaks.isotope]
    order = np.argsort(moment, kind="stable")
    moment, isotope = moment[order], peaks.isotope[order]
    together = np.ones((len(names), len(names)), dtype=bool)
    np.fill_diagonal(together, False)
    place = {name: i for i, name in enumerate(names)}
    for a, b in rule.apart:
        if a in place and b in place:
            together[place[a], place[b]] = together[place[b], place[a]] = False
    one, other = _close_pairs(moment, rule.half_width)
    allowed = together[isotope[one], isotope[other]]
    one, other = one[allowed], other[allowed]
    closest = np.argsort(moment[other] - moment[one], kind="stable")
    found = _join(one[closest].tolist(), other[closest].tolist(), moment.tolist(),
                  isotope.tolist(), 2 * rule.half_width)
    particle = np.empty(len(peaks), dtype=np.int64)
    particle[order] = found
    return np.unique(_put_pieces_back(peaks, particle), return_inverse=True)[1]


def _join(one, other, moment, isotope, longest):
    """Join pairs of peaks, one after the other, while the particle stays possible.

    Args:
        one (list[int]): First peak of each pair.
        other (list[int]): Second peak of each pair.
        moment (list[float]): Moment of each peak.
        isotope (list[int]): Isotope of each peak.
        longest (float): Longest time between two peaks of a particle.

    Returns:
        list[int]: For each peak, a peak that stands for its particle.
    """
    above = list(range(len(moment)))
    holds = [1 << mine for mine in isotope]
    earliest, latest = list(moment), list(moment)

    def top(peak):
        while above[peak] != peak:
            above[peak] = above[above[peak]]
            peak = above[peak]
        return peak

    for a, b in zip(one, other):
        a, b = top(a), top(b)
        if a == b or holds[a] & holds[b]:
            continue
        start, end = min(earliest[a], earliest[b]), max(latest[a], latest[b])
        if end - start > longest:
            continue
        above[b] = a
        holds[a] |= holds[b]
        earliest[a], latest[a] = start, end
    return [top(peak) for peak in range(len(moment))]


def _put_pieces_back(peaks, particle):
    """Give a particle the pieces of its weak peaks that the detection cut off.

    A piece touches a peak of the same isotope in the particle, and lies within
    the strongest peak of that particle, which was not cut there.

    Args:
        peaks (Peaks): The peaks.
        particle (np.ndarray): The particle of each peak.

    Returns:
        np.ndarray: The particle of each peak, with the pieces.
    """
    order = np.lexsort((peaks.first, peaks.isotope))
    one, other = order[:-1], order[1:]
    touching = ((peaks.isotope[one] == peaks.isotope[other])
                & (peaks.first[other] - peaks.last[one] <= 1) & (particle[one] != particle[other]))
    if not touching.any():
        return particle
    particle = particle.copy()
    wanted = np.isin(particle, np.concatenate((particle[one[touching]], particle[other[touching]])))
    members = {}
    for peak in np.flatnonzero(wanted).tolist():
        members.setdefault(int(particle[peak]), []).append(peak)
    counts, isotope = peaks.counts, peaks.isotope
    for a, b in zip(one[touching].tolist(), other[touching].tolist()):
        strong, weak = int(particle[a]), int(particle[b])
        if strong == weak:
            continue
        if max(counts[members[strong]]) < max(counts[members[weak]]):
            strong, weak = weak, strong
        highest = max(members[strong], key=counts.__getitem__)
        held = {int(isotope[peak]) for peak in members[strong]} - {int(isotope[highest])}
        if all(int(isotope[peak]) in held
               and peaks.first[highest] <= peaks.centre[peak] <= peaks.last[highest]
               for peak in members[weak]):
            particle[members[weak]] = strong
            members[strong] += members.pop(weak)
    return particle
