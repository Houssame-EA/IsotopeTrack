"""Numbers about whole samples: which are alike, whether enough particles were measured, and how two of them differ.

Everything here works on plain arrays, so the charts of the Figure Builder and the cards of the Insights say the same.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import stats

FEWEST = 20
"""Particles a run needs before it counts."""

ENOUGH = 90.0
"""Percentage of the next particles that must be of a known kind before a sample has enough particles."""

SMALLEST_SHARE = 1.0
"""Percentage of the particles that must have an element, in one sample at least, before the element is compared."""

SMALLEST_FOLD = 1.2
"""Two samples are different in an element when the whole range of their ratio is farther from 1 than this factor."""

APART = 1.25
"""A sample, or a group of samples, is apart when it is this many times farther from the others than they are from each other."""

MOST_LEAVES = 300
"""With more runs than this, the tree is made of samples."""


def one_per_element(labels, counts) -> list:
    """The isotope of each element that is found most often, the most frequent element first.

    Args:
        labels: Isotopes, such as ``"56Fe"``.
        counts: How many particles have each.
    """
    best = {}
    for at in np.argsort(-np.asarray(counts), kind="stable"):
        if counts[at] > 0:
            best.setdefault(str(labels[at]).lstrip("0123456789"), labels[at])
    return list(best.values())


def kinds_of(present) -> np.ndarray:
    """How many particles there are of each kind; a kind is the elements that a particle has.

    Args:
        present: Particles × elements, whether the element is in the particle.
    """
    present = np.asarray(present, dtype=bool)
    present = present[present.any(axis=1)]
    if not len(present):
        return np.zeros(0, dtype=int)
    packed = np.ascontiguousarray(np.packbits(present, axis=1))
    _kinds, counts = np.unique(packed.view(np.dtype((np.void, packed.shape[1]))).ravel(), return_counts=True)
    return counts


def known_share(counts, particles=None) -> float:
    """The percentage of the next particles that are expected to be of a kind that was already seen.

    This is the sample coverage of Good (1953), and for fewer particles than were measured that of Chao and Jost
    (Ecology 93, 2012, 2533-2547). Nothing is drawn at random.

    Args:
        counts: Particles of each kind, see :func:`kinds_of`.
        particles: Ask for a measurement of only this many of the particles; all of them when it is not given.
    """
    counts = np.asarray(counts)
    total = int(counts.sum())
    if total < 2:
        return 0.0
    sizes, how_many = np.unique(counts, return_counts=True)
    if particles is None or particles >= total:
        once, twice = (int(how_many[sizes == size].sum()) for size in (1, 2))
        if not once:
            return 100.0
        rest = (total - 1) * once / ((total - 1) * once + 2 * twice) if twice else (total - 1) * (once - 1) / ((total - 1) * (once - 1) + 2)
        return 100.0 * (1.0 - once / total * rest)
    from scipy.special import gammaln
    left = total - sizes >= particles
    sizes, how_many = sizes[left].astype(float), how_many[left]
    chance = np.exp(gammaln(total - sizes + 1) - gammaln(total - sizes - particles + 1) - gammaln(total) + gammaln(total - particles))
    return 100.0 * (1.0 - float((how_many * sizes / total * chance).sum()))


def particles_needed(counts, level=ENOUGH) -> int | None:
    """How many particles are needed until *level* percent of the next ones are of a known kind; None when it was not reached."""
    total = int(np.sum(counts))
    if known_share(counts) < level:
        return None
    low, high = 1, total
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (low, middle) if known_share(counts, middle) >= level else (middle, high)
    return high


def distances(shares) -> np.ndarray:
    """How different each pair of rows is, from 0 (the same) to 1 (nothing in common).

    The rows are percentages of particles with each element. They are scaled to one and compared by their square roots
    (Hellinger distance), so that rare elements count too, but less.
    """
    from scipy.spatial.distance import pdist
    shares = np.asarray(shares, dtype=float)
    total = shares.sum(axis=1, keepdims=True)
    return pdist(np.sqrt(np.divide(shares, total, out=np.zeros_like(shares), where=total > 0))) / np.sqrt(2.0)


@dataclass
class Tree:
    """Runs of samples, joined with those that are alike.

    Attributes:
        merges (np.ndarray): As from :func:`scipy.cluster.hierarchy.linkage`.
        samples (list): The sample of each leaf.
        runs (list): The run of each leaf.
        order (list[int]): The leaves from one end to the other.
        broken (list): Samples of which the runs are not together.
    """

    merges: np.ndarray
    samples: list
    runs: list
    order: list = field(default_factory=list)
    broken: list = field(default_factory=list)

    @property
    def together(self):
        """Whether the runs of every sample are joined before any other sample."""
        return not self.broken


def compared_elements(shares) -> np.ndarray:
    """Which elements are compared: those that are in :data:`SMALLEST_SHARE` percent of the particles of one sample at least."""
    return np.flatnonzero(np.asarray(shares).max(axis=0) >= SMALLEST_SHARE)


def tree_of(shares, samples, runs) -> Tree | None:
    """Join the runs that are alike, step by step.

    Args:
        shares: Runs × elements, percentages of particles.
        samples: The sample of each run.
        runs: The name of each run.

    Returns:
        None with fewer than two runs.
    """
    from scipy.cluster.hierarchy import leaves_list, linkage
    if len(samples) < 2:
        return None
    merges = linkage(distances(shares), "average", optimal_ordering=len(samples) <= MOST_LEAVES)
    inside, broken = [{at} for at in range(len(samples))], []
    for first, second, _height, _size in merges:
        inside.append(inside[int(first)] | inside[int(second)])
    joined = {frozenset(one) for one in inside}
    for name in dict.fromkeys(samples):
        if frozenset(at for at, sample in enumerate(samples) if sample == name) not in joined:
            broken.append(name)
    return Tree(merges, list(samples), list(runs), leaves_list(merges).tolist(), broken)


@dataclass(frozen=True)
class Split:
    """Two parts that the samples fall into.

    Attributes:
        small (tuple[int]): The samples of the smaller part.
        large (tuple[int]): The others.
        times (float): How many times farther the parts are from each other than the samples inside them.
        alike (tuple[int, int]): The two samples that are most alike.
        far (tuple[int, int]): The two samples that are most different.
    """

    small: tuple
    large: tuple
    times: float
    alike: tuple
    far: tuple


def split_of(shares) -> Split | None:
    """The first branch of the tree of the samples, or None with fewer than three samples.

    Args:
        shares: Samples × elements, percentages of particles.
    """
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    if len(shares) < 3:
        return None
    apart = distances(shares)
    part = fcluster(linkage(apart, "average"), 2, "maxclust")
    square, first = squareform(apart), part == 1
    if first.all():
        return None
    across = square[np.ix_(first, ~first)].mean()
    one, other = np.triu_indices(len(square), 1)
    same = part[one] == part[other]
    inside = square[one, other][same].mean() if same.any() else 0.0
    small, large = sorted((np.flatnonzero(first), np.flatnonzero(~first)), key=len)
    pairs = square[one, other]
    near, far = int(np.argmin(pairs)), int(np.argmax(pairs))
    return Split(tuple(small.tolist()), tuple(large.tolist()), float(across / inside) if inside > 0 else np.inf,
                 (int(one[near]), int(other[near])), (int(one[far]), int(other[far])))


@dataclass(frozen=True)
class Change:
    """How two samples differ in one element.

    Attributes:
        at (int): Which element.
        fold (float): log2 of the share of particles in the second sample over that in the first.
        half (float): Half of its 95 % range, in the same unit.
        first (float): Percentage of the particles of the first sample that have the element.
        second (float): The same for the second.
    """

    at: int
    fold: float
    half: float
    first: float
    second: float

    @property
    def clear(self):
        """Whether the whole range is farther from 1 than :data:`SMALLEST_FOLD`."""
        return self.least > np.log2(SMALLEST_FOLD)

    @property
    def least(self):
        """How far the range is from the same at least, in log2; not above 0 when it reaches it."""
        return abs(self.fold) - self.half

    @property
    def times(self):
        """The ratio as a factor of 1 or more."""
        return 2.0 ** abs(self.fold)


def _about(found, sizes):
    """Mean share, and the square of its relative error, for one sample.

    The error comes from the runs, but is never smaller than that of counting.
    """
    found, sizes = np.asarray(found, dtype=float), np.asarray(sizes, dtype=float)
    share = (found.sum(axis=0) + 0.5) / (sizes.sum() + 1.0)
    error = 1.0 / (found.sum(axis=0) + 0.5)
    if len(sizes) > 1:
        each = found / sizes[:, None]
        middle = np.maximum(each.mean(axis=0), 1e-12)
        between = each.var(axis=0, ddof=1) / len(sizes) / middle ** 2
        error = np.maximum(error, np.where(found.sum(axis=0) > 0, between, error))
    return share, error


def changes(first, second) -> list:
    """How two samples differ in every element, from what the second has less of to what it has more of.

    Args:
        first: ``(found, sizes)``: runs × elements, how many particles have each element, and how many particles each
            run has.
        second: The same for the other sample.

    Returns:
        list[Change]: The elements that are in :data:`SMALLEST_SHARE` percent of the particles of one of the two.
    """
    (here, here_error), (there, there_error) = _about(*first), _about(*second)
    error = here_error + there_error
    runs = [len(one[1]) for one in (first, second)]
    if min(runs) > 1:
        freedom = error ** 2 / (here_error ** 2 / (runs[0] - 1) + there_error ** 2 / (runs[1] - 1))
        wide = stats.t.ppf(0.975, freedom)
    else:
        wide = np.full(len(error), stats.norm.ppf(0.975))
    fold, half = np.log2(there / here), wide * np.sqrt(error) / np.log(2.0)
    found = [Change(at, float(fold[at]), float(half[at]), 100.0 * float(here[at]), 100.0 * float(there[at])) for at in range(len(fold))
             if 100.0 * max(here[at], there[at]) >= SMALLEST_SHARE]
    return sorted(found, key=lambda one: one.fold)


def number_and_mass(present, mass):
    """The percentage of the particles that have each element, and of the measured mass that is this element.

    Args:
        present: Particles × elements, whether the element is in the particle.
        mass: The mass of each element in each particle, 0 where there is none.

    Returns:
        Two arrays with one value for each element; None when nothing has a mass.
    """
    mass = np.nan_to_num(np.asarray(mass, dtype=float))
    total = mass.sum()
    if not len(mass) or total <= 0:
        return None
    return 100.0 * np.asarray(present, dtype=bool).mean(axis=0), 100.0 * mass.sum(axis=0) / total
