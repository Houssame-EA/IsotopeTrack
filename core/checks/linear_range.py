"""How many counts of an isotope the detector can still count, measured in the sample itself.

Above some height of a peak the detector (ADC) counts too little. An isotope and
a rarer isotope of the same element come in the same particles, in a fixed ratio.
In small particles both are counted well. In large ones the abundant isotope
reaches the end of the linear range first, and its share of the counts goes
down. Where that begins is the limit of this isotope, in this sample.

Nothing comes from another day, another element or another instrument, so it
works wherever the isotopes are measured at the same time. Only how sharply the
curve bends is given, and it depends on the dwell time: see :func:`sharpness_at`.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

SHARPNESS = ((0.21, 3.5), (0.4, 2.5), (0.8, 2.2))
"""How sharply the curve bends at a dwell time in ms. Up to 0.2 ms: 156 Nu runs, 12 elements from Mg to Pb.
Above: Nu runs with 0.4 and 0.8 ms, and TOFWERK runs with 2 ms, which show the same."""

STILL_COUNTED = 0.95
"""Part of the counts that is still counted at the limit."""

BENDS = 2.4
"""The curve is fitted up to this many times the real counts at the limit; far above it has no fixed form."""

LEAST_COUNTS = 30.0
"""Counts of a point, all isotopes together, from which it is used."""

BINS = 34
"""Groups of points by their counts, in equal steps of the logarithm."""

LEAST_BINS = 6

LEAST_PARTICLES = 3
"""Particles above the limit without which it is not believed."""

MOST_ERROR = 0.05
"""Largest relative error of a limit that is believed."""

MOVES = ((0.2, 0.02), (0.4, 0.05), (0.8, 0.08))
"""How much a limit goes up and down at a dwell time in ms, relative, besides its own error. In a long point it matters
how the particles fall into the points: the same run gave other limits when its points began at another moment."""

LEAST_GAIN = 10.0
"""How much better than a straight line the curve has to be (chi square)."""

ISOTOPE_POWER = 0.37
"""A heavier isotope of the element reaches its limit a little later: mass to this power."""

LEAST_RATIO = 1.3
"""How many times rarer another isotope of the element has to be to compare with."""

MOST_SHARED = 0.45
"""An isotope is not used when another element has more than this part of its abundance at the same mass."""

MOST_SHARED_FIRST = 0.0026
"""The most abundant isotope that is used has to be nearly alone at its mass: abundance of another element there.
58Ni is not, because much iron brings 58Fe."""

RATIO_OFF = 2.0
"""How far the ratio of the isotopes may be from the natural one, as a factor. Hydrides and the mass
bias change it up to 1.8 times; a larger difference means that another element is measured."""

MOST_RARER = 3
"""Rarer isotopes that are used, the most abundant ones."""

_GRID = np.geomspace(1e-3, 100.0, 400)


@dataclass(frozen=True)
class LinearRange:
    """Where the linear range of an isotope ends in a sample.

    Attributes:
        mass (float): Mass of the isotope.
        limit (float): Highest point of a particle, in counts, up to which
            :data:`STILL_COUNTED` is counted.
        error (float): Relative error of the limit.
        particles (int): Particles that go above it.
        expected (tuple[float, ...]): Real counts of the points, in groups.
        measured (tuple[float, ...]): Counts that were measured for them.
        end (float): The most counts that a point can have.
        sharpness (float): How sharply the curve bends.
    """

    mass: float
    limit: float
    error: float
    particles: int
    expected: tuple
    measured: tuple
    end: float
    sharpness: float = SHARPNESS[0][1]

    @property
    def net(self):
        """float: The limit without the background."""
        return STILL_COUNTED * _real_at_limit(self.sharpness) * self.end

    def limit_at(self, mass):
        """The limit of another isotope of the same element.

        Args:
            mass (float): Its mass.
        """
        return self.limit * (mass / self.mass) ** ISOTOPE_POWER


def usable_isotopes(table):
    """The natural isotopes of each element that hardly share their mass with another element.

    Args:
        table (dict[str, list[tuple[int, float, float]]]): Nominal mass, mass
            and abundance of the isotopes, by element symbol.

    Returns:
        dict[str, list[tuple[float, float, float]]]: Mass, abundance, and the
        abundance of another element at the same mass; the most abundant first.
    """
    at = {}
    for symbol, isotopes in table.items():
        for nominal, _, part in isotopes:
            at.setdefault(nominal, []).append((symbol, part))
    found = {}
    for symbol, isotopes in table.items():
        alone = ((mass, part, max((other for name, other in at[nominal] if name != symbol), default=0.0))
                 for nominal, mass, part in isotopes if part > 0)
        found[symbol] = sorted((one for one in alone if one[2] <= MOST_SHARED * one[1]), key=lambda one: -one[1])
    return found


def isotopes_to_compare(isotopes):
    """Choose what :func:`find_linear_range` needs among the isotopes that were measured.

    Args:
        isotopes (list[tuple[float, float, float]]): Those of an element, as
            :func:`usable_isotopes` gives them.

    Returns:
        tuple[list[float], float]: The mass of the most abundant one that is
        alone at its mass, then of the rarer ones; and the natural ratio of
        the rarer ones over it. No masses when nothing can be compared.
    """
    first = next((one for one in isotopes if one[2] <= MOST_SHARED_FIRST), None)
    if first is None:
        return [], 0.0
    rarer = [one for one in isotopes if one[1] * LEAST_RATIO <= first[1]][:MOST_RARER]
    if not rarer:
        return [], 0.0
    return [first[0], *(one[0] for one in rarer)], sum(one[1] for one in rarer) / first[1]


def sharpness_at(dwell=None):
    """How sharply the curve bends.

    The detector loses counts in each of its extractions. A short point is a
    piece of a particle, in which all extractions are about equally high, so
    they reach the end together. A long point holds the whole particle, its
    top and its flanks, so the loss begins earlier and grows slowly.

    Args:
        dwell (float | None): Dwell time in ms; None for a short one.

    Returns:
        float: See :func:`counted`.
    """
    times, values = zip(*SHARPNESS)
    return float(np.interp(np.log(dwell), np.log(times), values)) if dwell else values[0]


def whole_error(found, dwell=None):
    """How far a limit can be off, with what comes from the length of the points.

    Args:
        found (LinearRange): The limit.
        dwell (float | None): Dwell time in ms; None for a short one.

    Returns:
        float: Relative standard error.
    """
    times, values = zip(*MOVES)
    moves = float(np.interp(np.log(dwell), np.log(times), values)) if dwell else values[0]
    return float(np.hypot(found.error, moves))


def counted(real, end, sharpness=SHARPNESS[0][1]):
    """Counts that the detector gives for real ones.

    Args:
        real (np.ndarray): Real counts of a point.
        end (float): The most counts that it can give.
        sharpness (float): How sharply the curve bends, from :func:`sharpness_at`.
    """
    return real * _kept(np.asarray(real) / end, sharpness)


def _kept(part, sharpness):
    return (1.0 + part ** sharpness) ** (-1.0 / sharpness)


@lru_cache(maxsize=16)
def _table(sharpness):
    return _kept(_GRID, sharpness)


def _real_at_limit(sharpness):
    """Real counts at the limit, over the end."""
    return (STILL_COUNTED ** -sharpness - 1.0) ** (1.0 / sharpness)


def _share(total, end, ratio, others, sharpness):
    """Share of the isotope in the counts of a point, for the logarithm of all its counts.

    Args:
        total (np.ndarray): Logarithm of the counts.
        end (float): The most counts of the isotope.
        ratio (float): Real counts of the other isotopes together, over its own.
        others (list[tuple[float, float]]): For each other isotope its part of
            them, and its end over that of the isotope.
        sharpness (float): How sharply the curve bends.
    """
    own = _GRID * _table(sharpness)
    rest = sum(_GRID * ratio * part * _kept(_GRID * ratio * part / later, sharpness) for part, later in others)
    return np.interp(total - np.log(end), np.log(own + rest), own / (own + rest))


class _Groups:
    """Points put together by their counts, and the curve that fits them best."""

    def __init__(self, own, total, noise, others, sharpness):
        self.sharpness = sharpness
        place = np.log(total / total.min())
        place = np.minimum((place / max(place.max(), 1e-9) * BINS).astype(int), BINS - 1)
        add = lambda values=None: np.bincount(place, values, minlength=BINS)
        count = add()
        used = count > 0
        counts, share = add(total)[used], add(own)[used]
        self.height = add(total * total)[used] / counts
        self.share = share / counts
        self.others = others
        middle = np.clip(self.share, 0.02, 0.98)
        middle = middle * (1 - middle)
        self.weight = 1 / np.sqrt(1.3 * np.maximum(middle, 3e-3) / counts + noise * count[used] / counts ** 2
                                  + (0.02 * middle) ** 2 / np.sqrt(count[used]) + 1e-6)
        self.counts = counts
        self.use = np.ones(len(counts), dtype=bool)

    def away(self, end, ratio):
        """Distance of each group from a curve, in standard errors."""
        use = self.use
        return (self.share[use] - _share(np.log(self.height[use]), np.exp(end), np.exp(ratio), self.others,
                                         self.sharpness)
                ) * self.weight[use]

    @staticmethod
    def cost(away):
        """Sum of squares in which a group that is far off counts less."""
        return float(18 * (np.sqrt(1 + (away / 3) ** 2) - 1).sum())

    def _slopes(self, at, away, free):
        step = np.eye(2) * 0.01
        return np.stack([(self.away(*(at + step[one])) - away) / 0.01 for one in free], axis=1)

    def descend(self, at, free=(0, 1)):
        """Go from a start to the best curve near it.

        Args:
            at (tuple[float, float]): Logarithm of the end and of the ratio.
            free (tuple[int, ...]): Which of the two may change.

        Returns:
            tuple[np.ndarray, float]: The best one, and its cost.
        """
        at, free = np.array(at, dtype=float), list(free)
        away = self.away(*at)
        cost, damping = self.cost(away), 1e-2
        slopes = self._slopes(at, away, free)
        for _ in range(25):
            weighted = slopes * (1 / np.sqrt(1 + (away / 3) ** 2))[:, None]
            matrix = weighted.T @ slopes
            matrix += damping * np.diag(np.diag(matrix) + 1e-9)
            step = np.clip(-np.linalg.solve(matrix, weighted.T @ away), -0.5, 0.5)
            there = at.copy()
            there[free] += step
            away_there = self.away(*there)
            cost_there = self.cost(away_there)
            if cost_there < cost:
                small = cost - cost_there < 1e-4 * max(cost, 1.0)
                at, away, cost, damping = there, away_there, cost_there, damping / 5
                if small:
                    break
                slopes = self._slopes(at, away, free)
            else:
                damping *= 8
                if damping > 1e5:
                    break
        return at, cost

    def straight(self):
        """Ratio of the small particles, and the cost when the isotope never reaches an end."""
        use = np.flatnonzero(self.use)
        low = use[:max(len(use) // 3, 3)]
        share = np.clip(np.average(self.share[low], weights=self.counts[low]), 0.01, 0.995)
        at, cost = self.descend((np.log(1e9), np.log(1 / share - 1)), free=(1,))
        return float(at[1]), cost

    def error(self, at, cost):
        """Relative error of the end."""
        away = self.away(*at)
        slopes = self._slopes(at, away, [0, 1])
        matrix = (slopes * (1 / np.sqrt(1 + (away / 3) ** 2))[:, None]).T @ slopes
        spread = max(cost / max(len(away) - 2, 1), 1.0)
        try:
            return float(np.sqrt(max(np.linalg.inv(matrix)[0, 0], 0.0) * spread)), spread
        except np.linalg.LinAlgError:
            return np.inf, spread

    def keep_below(self, end, ratio):
        """Use only the groups up to :data:`BENDS` times the limit; tell whether enough are left."""
        own, bend = BENDS * _real_at_limit(self.sharpness) * end, self.sharpness
        top = counted(own, end, bend) + sum(counted(own * ratio * part, end * later, bend) for part, later in self.others)
        use = self.height <= top
        if use.sum() < LEAST_BINS or (use == self.use).all():
            return False
        self.use = use
        return True


def _background(signal):
    """The counts between the particles, and how much they go up and down."""
    some = signal[::max(len(signal) // 20_000, 1)]
    level = float(np.median(some))
    return level, 1.48 * float(np.median(np.abs(some - level)))


def find_linear_range(signal, others, mass, other_masses, natural=None, dwell=None):
    """Measure where the linear range of an isotope ends, from rarer isotopes of its element.

    Args:
        signal (np.ndarray): Counts of each point of the run, NaN for those to
            leave out.
        others (list[np.ndarray]): The same for the rarer isotopes.
        mass (float): Mass of the isotope.
        other_masses (list[float]): Masses of the rarer ones.
        natural (float | None): Natural ratio of the rarer ones together over
            the isotope, when it is to be checked.
        dwell (float | None): Dwell time in ms.

    Returns:
        LinearRange | None: None when the sample does not show it: too few
        large particles, no bend, or another element at these masses.
    """
    signals = [np.asarray(one, dtype=np.float32) for one in (signal, *others)]
    known = np.isfinite(sum(signals))
    if not known.all():
        signals = [np.where(known, one, 0.0) for one in signals]
    levels, moves = zip(*(_background(one[known]) if known.any() else (0.0, 0.0) for one in signals))
    level = sum(levels)
    noise = max(level, max(moves) ** 2)
    total = sum(signals) - level
    if not others or total.size == 0:
        return None
    places = np.flatnonzero((total >= max(LEAST_COUNTS, 8 * np.sqrt(noise))) & known)
    if len(places) < 20:
        return None
    own, rare = signals[0][places] - levels[0], [one[places] - at for one, at in zip(signals[1:], levels[1:])]
    sums = np.maximum([float(one.sum()) for one in rare], 1.0)
    parts = [(float(one / sums.sum()), (heavy / mass) ** ISOTOPE_POWER) for one, heavy in zip(sums, other_masses)]
    bend = sharpness_at(dwell)
    groups = _Groups(own.astype(float), total[places].astype(float), 2 * noise, parts, bend)
    if len(groups.height) < LEAST_BINS:
        return None
    ratio, _ = groups.straight()
    if natural is not None and abs(ratio - np.log(natural)) > np.log(RATIO_OFF):
        return None
    ends = np.log(np.geomspace(250.0, max(3 * groups.height.max(), 800.0), 14))
    best = sorted(ends, key=lambda end: groups.cost(groups.away(end, ratio)))[:2]
    at, cost = min((groups.descend((end, ratio)) for end in best), key=lambda one: one[1])
    for _ in range(2):
        if not groups.keep_below(*np.exp(at)):
            break
        at, cost = groups.descend(at)
    error, spread = groups.error(at, cost)
    gain = (groups.straight()[1] - cost) / spread
    end = float(np.exp(at[0]))
    height = STILL_COUNTED * _real_at_limit(bend) * end
    first = np.concatenate(([0], np.flatnonzero(np.diff(places) > 1) + 1))
    particles = int((np.maximum.reduceat(own, first) > height).sum())
    if particles < LEAST_PARTICLES or error > MOST_ERROR or gain < LEAST_GAIN:
        return None
    measured = groups.share * groups.height
    expected = (1 - groups.share) * groups.height / np.exp(at[1])
    return LinearRange(mass, height + levels[0], error, particles, tuple(expected.tolist()), tuple(measured.tolist()),
                       end, bend)
