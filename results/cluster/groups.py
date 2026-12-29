"""What the clustering window says about each group: its name, its elements, where it is and what is different.

Pure calculation without a window. A *group* is one cluster as the user sees it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from results.cluster.names import isotopes_in_name, short_name
from results.insights.figures.difference import FEWEST, find_difference
from results.insights.figures.pairs import percent
from results.insights.figures.short import between, listed

MORE_COMMON = 2.0
"""How many times as common a group must be in a sample, compared with the next one, to be called different."""

CLEAR = 3.0
"""How many times the counting error the step to the next sample must be."""

FEWEST_IN_GROUP = 10
"""Particles a group needs in the sample where it is most common before the samples are compared."""

LARGEST = 0.7
"""Share of the particles that the largest groups of the first sentence hold together."""


@dataclass(frozen=True)
class Group:
    """One cluster.

    Attributes:
        cluster (int): Its number, from 0.
        name (str): Such as ``Fe + Si``, or the name the user typed.
        count (int): Its particles.
        share (float): Their percentage of all clustered particles.
        parts (tuple): ``(isotope, percentage of the signal)``, the largest first.
        found (tuple): ``(isotope, percentage of the particles that have it)``, the most common first.
        in_samples (dict[str, float]): Sample -> percentage of its particles that are in this group.
        runs (dict[str, np.ndarray]): Sample -> the same for each of its runs.
        most_in (tuple[str]): The samples in which the group is clearly more common, or clearly rarer.
        more (bool): Whether it is more common there.
        said (str): What is different, in one sentence; empty when nothing is.
    """

    cluster: int
    name: str
    count: int
    share: float
    parts: tuple
    found: tuple
    in_samples: dict = field(default_factory=dict)
    runs: dict = field(default_factory=dict)
    most_in: tuple = ()
    more: bool = True
    said: str = ""


def shares_in_runs(labels, samples, runs) -> dict:
    """How common each cluster is in every run of every sample.

    Args:
        labels (np.ndarray): Cluster of each particle; -1 is no cluster.
        samples (np.ndarray): Sample of each particle.
        runs (np.ndarray): Run of each particle.

    Returns:
        dict: ``{cluster: {sample: (percentage in the sample, percentages in its runs)}}``. A run with fewer than
        :data:`~results.insights.figures.difference.FEWEST` particles is left out.
    """
    labels = np.asarray(labels)
    clusters = [int(one) for one in np.unique(labels) if one >= 0]
    place = np.searchsorted(clusters, labels)
    held = labels >= 0
    found = {cluster: {} for cluster in clusters}
    for sample in dict.fromkeys(samples.tolist()):
        mine = samples == sample
        total = int(mine.sum())
        whole = 100.0 * np.bincount(place[mine & held], minlength=len(clusters)) / total
        of_runs = []
        for run in dict.fromkeys(runs[mine].tolist()):
            here = mine & (runs == run)
            if here.sum() >= FEWEST:
                of_runs.append(100.0 * np.bincount(place[here & held], minlength=len(clusters)) / here.sum())
        for index, cluster in enumerate(clusters):
            found[cluster][str(sample)] = (float(whole[index]), np.array([one[index] for one in of_runs]))
    return found


def _errors_apart(one, other) -> float:
    """How many counting errors two shares are apart, from ``(particles in the group, particles of the sample)``."""
    (a, whole_a), (b, whole_b) = one, other
    share = (a + b) / (whole_a + whole_b)
    error = np.sqrt(share * (1 - share) * (1 / whole_a + 1 / whole_b))
    return float(abs(a / whole_a - b / whole_b) / error) if error > 0 else 0.0


def difference_of(in_samples, runs, counts, sizes):
    """The samples in which a group is clearly more common or clearly rarer than in all others.

    Args:
        in_samples (dict[str, float]): Percentage in each sample.
        runs (dict[str, np.ndarray]): Percentages in the runs of each sample.
        counts (dict[str, int]): Particles of the group in each sample.
        sizes (dict[str, int]): All particles of each sample.

    Returns:
        tuple: ``(samples, whether more common, sentence)``; no samples and an empty sentence when none is different.
    """
    runs = {name: values for name, values in runs.items() if len(values)}
    found = find_difference(runs)
    if found is None or not found.apart or max(counts.values(), default=0) < FEWEST_IN_GROUP:
        return (), True, ""
    mine, others = [in_samples[name] for name in found.names], [
        value for name, value in in_samples.items() if name in runs and name not in found.names]
    high, low = (min(mine), max(others)) if found.more else (min(others), max(mine))
    if high < MORE_COMMON * low or high <= 0:
        return (), True, ""
    order = min if found.more else max
    last = order(found.names, key=in_samples.get)
    nearest = (max if found.more else min)((name for name in runs if name not in found.names), key=in_samples.get)
    if _errors_apart(*((counts.get(name, 0), sizes[name]) for name in (last, nearest))) < CLEAR:
        return (), True, ""
    names, many = tuple(name for name in in_samples if name in found.names), len(found.names) > 1
    return names, found.more, (
        f"{listed(names)} {'are' if many else 'is'} different: {between(mine, percent)}% of "
        f"{'their' if many else 'its'} particles are in this group, in the other samples {between(others, percent)}%.")


def groups_of(described, labels, samples=None, runs=None, given=None) -> list[Group]:
    """All groups of one clustering, the largest first.

    Args:
        described (dict): ``{cluster: description}``, see :func:`results.cluster.fitter.describe_clusters`.
        labels (np.ndarray): Cluster of each clustered particle.
        samples (np.ndarray | None): Their samples, or None when there is only one.
        runs (np.ndarray | None): Their runs; the samples when there are none.
        given (dict | None): Names that the user typed, by cluster.

    Returns:
        list[Group]: The groups without the particles that are in no cluster.
    """
    given, total = given or {}, max(len(labels), 1)
    where, sizes = {}, {}
    if samples is not None and len(set(np.asarray(samples).tolist())) > 1:
        where = shares_in_runs(labels, np.asarray(samples), np.asarray(samples if runs is None else runs))
        sizes = {str(name): int(size) for name, size in zip(*np.unique(np.asarray(samples), return_counts=True))}
    made = []
    for cluster, one in described.items():
        count = int(one.get("particle_count", 0))
        in_samples = {name: whole for name, (whole, _runs) in where.get(int(cluster), {}).items()}
        of_runs = {name: values for name, (_whole, values) in where.get(int(cluster), {}).items()}
        most_in, more, said = (), True, ""
        if in_samples:
            breakdown = one.get("sample_breakdown") or {}
            most_in, more, said = difference_of(
                in_samples, of_runs, {name: found["count"] for name, found in breakdown.items()}, sizes)
        stats = one.get("element_stats") or {}
        found = sorted(((label, 100.0 * float(own.get("frequency", 0))) for label, own in stats.items()
                        if own.get("frequency")), key=lambda pair: -pair[1])
        made.append(Group(
            int(cluster), given.get(int(cluster)) or short_name(isotopes_in_name(one)) or "No signal", count,
            100.0 * count / total, tuple(one.get("composition") or ()), tuple(found), in_samples, of_runs, most_in, more,
            said))
    return sorted(made, key=lambda group: -group.count)


def summary(groups, total, noise=0) -> tuple[str, str]:
    """The first sentence of the tab: how many groups there are, and what matters about them.

    Args:
        groups (list[Group]): The groups, the largest first.
        total (int): Particles that were clustered.
        noise (int): Those in no group.

    Returns:
        tuple[str, str]: The sentence in bold and the sentences after it.
    """
    if not groups:
        return "No groups were found.", ""
    first = f"{len(groups)} group{'s' if len(groups) > 1 else ''} in {total:,} particles."
    rest = []
    if len(groups) > 3:
        held, count = 0.0, 0
        for group in groups:
            held, count = held + group.share, count + 1
            if held >= 100.0 * LARGEST:
                break
        rest.append(f"The {count} largest hold {held:.0f}% of them." if count > 1 else
                    f"The largest holds {held:.0f}% of them.")
    different = sum(bool(group.most_in) for group in groups)
    if different:
        rest.append(f"{different} group{'s are' if different > 1 else ' is'} different between the samples.")
    if noise:
        rest.append(f"{noise:,} particles are in no group.")
    return first, " ".join(rest)


def joined(labels, one, other) -> np.ndarray:
    """The labels after a cluster is joined with another one, numbered again without a gap.

    Args:
        labels (np.ndarray): Cluster of each particle.
        one (int): The cluster that stays.
        other (int): The cluster that becomes part of it.
    """
    labels = np.array(labels, copy=True)
    labels[labels == other] = one
    held = labels >= 0
    labels[held] = np.unique(labels[held], return_inverse=True)[1]
    return labels


def size_bins(totals, most=28):
    """A histogram of the sizes of particles on a log scale.

    Args:
        totals (np.ndarray): Sum of all isotopes in each particle.
        most (int): How many bars.

    Returns:
        tuple: The counts and the edges, or two empty arrays when no particle has a signal.
    """
    totals = np.asarray(totals, dtype=float)
    totals = totals[np.isfinite(totals) & (totals > 0)]
    if not totals.size:
        return np.zeros(0), np.zeros(0)
    low, high = np.log10(totals.min()), np.log10(totals.max())
    if high - low < 0.1:
        low, high = low - 0.05, high + 0.05
    counts, edges = np.histogram(np.log10(totals), bins=min(most, max(6, int(np.sqrt(totals.size)))), range=(low, high))
    return counts, 10.0 ** edges


STABLE, UNSTABLE = 0.85, 0.6
"""Mean overlap (Jaccard) from which a group is stable, and below which it is not (Hennig 2007)."""


def stability_said(found, names) -> tuple[str, str]:
    """Whether the groups come back when the particles are drawn again, in words.

    Args:
        found (dict): ``cluster_jaccard`` (``{cluster: overlap}``), ``particle_stability`` and ``n_boot``.
        names (dict): Cluster -> its name.

    Returns:
        tuple[str, str]: The sentence in bold and those after it.
    """
    overlap = found.get("cluster_jaccard") or {}
    if not overlap:
        return "", ""

    def listed(clusters):
        return ", ".join(names.get(one, f"cluster {int(one) + 1}") for one in sorted(clusters, key=overlap.get))
    stable = [one for one, value in overlap.items() if value >= STABLE]
    weak = [one for one, value in overlap.items() if value < UNSTABLE]
    middle = [one for one in overlap if one not in stable and one not in weak]
    first = (f"All {len(overlap)} groups are stable." if len(stable) == len(overlap) else
             f"{len(stable)} of {len(overlap)} groups are stable.")
    rest = [f"The particles were drawn again {found.get('n_boot', 0)} times."]
    if middle:
        rest.append(f"Nearly stable: {listed(middle)}.")
    if weak:
        rest.append(f"Not stable: {listed(weak)}. {'This one' if len(weak) == 1 else 'These'} may be chance: try another number of groups.")
    particles = np.asarray(found.get("particle_stability") if found.get("particle_stability") is not None else [], dtype=float)
    if particles.size:
        rest.append(f"A particle comes back to its group in {100 * particles.mean():.0f}% of the cases.")
    return first, " ".join(rest)
