"""Which samples are searched, and which of them are replicates."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from core.sample_names import group_names, is_blank, short_names
from results.insights.canvas_nodes import (
    CLUSTER_TYPES,
    OneNode,
    canvas_samples,
    checked_samples,
    cluster_groups,
    cluster_pool,
    clustering_summary,
    find_batch_node,
    find_selector,
    node_labels,
    selector_nodes,
    without_repeats,
)
from results.insights.replicates import (
    ReplicateGroup,
    resolve_groups,
    user_group_map,
)
from results.particle_reader import split_by_sample

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


BATCH_SPLITS: dict[int, tuple[list, int, dict]] = {}
"""Batch list identity to ``(batch, length, pool)``, the last split of each batch."""


def _split_batch(batch) -> dict:
    """Split a batch's particles by sample, reusing the split while the batch is unchanged.

    The batch list itself is kept with its split, so its identity cannot be
    reused by another list while the entry exists; a changed length means
    particles were added or removed, and the batch is split again.

    Args:
        batch: Particles carrying ``source_sample``, a list or a table.

    Returns:
        Sample name to its particle dicts, without unnamed particles.
    """
    key = id(batch)
    cached = BATCH_SPLITS.get(key)
    if cached is not None and cached[0] is batch and cached[1] == len(batch):
        return cached[2]
    pool = split_by_sample(batch)
    pool.pop("", None)
    pool.pop(None, None)
    if len(BATCH_SPLITS) >= 8:
        BATCH_SPLITS.clear()
    BATCH_SPLITS[key] = (batch, len(batch), pool)
    return pool


def raw_pool(scene, parent_window, scope=None) -> dict:
    """Collect every loaded particle, grouped by sample, with all elements intact.

    This is the unfiltered source the whole panel reads from, deliberately
    bypassing the selector nodes so that no element selection can narrow it.

    A batch node's particle pool takes precedence when one is on the canvas,
    because in that workflow the main window holds no per-sample data. The
    split of a batch into samples is kept until the batch itself changes, so
    the same lists come back on every check and the scope's key stays the
    same; new lists on every call would make the panel search without end.

    Args:
        scene: The canvas scene, searched for a batch node.
        parent_window: Main window exposing ``sample_particle_data``.
        scope: The scope searched; a Clustering node's scope reads that
            node's clusters instead (see :func:`~results.insights.canvas_nodes.cluster_pool`).

    Returns:
        Sample name to its particle dicts. Empty if nothing is loaded.
    """
    if scope is not None and getattr(scope, "clusters", False):
        node = find_selector(scene, scope.node_number)
        return cluster_pool(node) if node is not None else {}
    for node in getattr(scene, "workflow_nodes", []):
        batch = getattr(node, "batch_particle_data", None)
        if batch:
            pool = _split_batch(batch)
            if pool:
                return pool

    pool = getattr(parent_window, "sample_particle_data", None)
    return pool if isinstance(pool, Mapping) else {}


@dataclass(frozen=True)
class AnalysisScope:
    """Which samples the Insights engine looks at, and how they group.

    Insights searches the samples checked in the sample selector nodes on the
    canvas, and every loaded sample when there is no selector, none has a
    sample checked, or there are too many selectors to follow. Every element
    is always searched. Each card then narrows the node it builds to the
    samples and elements the finding is about.

    Attributes:
        sample_names: The samples to analyse, in load order.
        origin: Where the samples came from. ``"node"`` for the samples
            checked in one numbered selector node; ``"canvas"`` for the
            samples checked in every selector node; ``"all"`` for the loaded
            pool; ``"batch"`` when a batch node supplies them.
        counts: Particle count per entry in *sample_names*, index aligned.
        pool_ids: Identity of each sample's particle list, index aligned. Two
            different datasets can share a name and a particle count, so the
            counts alone are not enough to tell cached contexts apart.
        groups: Replicate groups covering *sample_names*, see
            :mod:`results.insights.replicates`.
        selectors: How many Single and Multi-Sample nodes are on the canvas.
        node_number: The number of the selector node searched, or 0 when the
            search is not tied to one node.
        labels: The isotopes that node sends on; empty means every element.
        clusters: Whether the node searched is a Clustering node, whose
            samples are ``cluster · real sample`` (see :func:`~results.insights.canvas_nodes.cluster_pool`).
        blanks: Samples that are blanks by their names. They are not searched,
            because everything differs from a blank.
        clustering: For a Clustering node, how it made its clusters, as
            ``(name, value)`` pairs (see :func:`~results.insights.canvas_nodes.clustering_summary`).
    """

    sample_names: tuple[str, ...]
    origin: str
    counts: tuple[int, ...]
    pool_ids: tuple[int, ...] = ()
    groups: tuple[ReplicateGroup, ...] = ()
    selectors: int = 0
    node_number: int = 0
    labels: tuple[str, ...] = ()
    clusters: bool = False
    clustering: tuple = ()
    blanks: tuple[str, ...] = ()

    @property
    def short(self) -> dict[str, str]:
        """dict[str, str]: Short names for the samples and their groups, for texts and figures."""
        names = short_names([*self.sample_names, *self.blanks])
        return {**names, **group_names(names, [(group.name, group.members) for group in self.groups])}

    @property
    def key(self) -> str:
        """Return the cache fingerprint for this scope.

        Covers the samples, their particle counts, the identity of the
        underlying lists and the replicate grouping, so reloading data or
        regrouping replicates invalidates any context cached against the same
        sample names.
        """
        ids = ",".join(str(i) for i in self.pool_ids)
        grouping = ";".join(f"{g.name}={','.join(g.members)}" for g in self.groups)
        return (f"{self.origin}{self.node_number or ''}|{'|'.join(self.sample_names)}"
                f"|{sum(self.counts)}|{ids}|{grouping}|{','.join(self.labels)}")

    @property
    def total_particles(self) -> int:
        """Return the number of particles across every sample in scope."""
        return sum(self.counts)

    @property
    def is_multi(self) -> bool:
        """Return whether the scope spans more than one sample."""
        return len(self.sample_names) > 1

    def group_of(self, sample: str) -> ReplicateGroup | None:
        """Return the replicate group holding *sample*, if any."""
        for group in self.groups:
            if sample in group.members:
                return group
        return None


def _without_blanks(names):
    """The samples without the blanks, and the blanks. A search of nothing but blanks keeps them."""
    others = [name for name in names if not is_blank(name)]
    return (others, tuple(name for name in names if is_blank(name))) if others else (names, ())


def resolve_scope(scene, parent_window, number: int = 0, every: bool = False) -> AnalysisScope:
    """Collect the samples to search and work out their replicate groups.

    With *number*, the search follows that one selector node as its output
    does: its checked samples, its own groups (a sum group is one unit) and
    the elements it sends on. Without it, the samples checked in every Single
    and Multi-Sample node are searched, over every element; every loaded
    sample is, when there is no such node, none has a loaded sample checked,
    or there are more than :data:`~results.insights.canvas_nodes.MAX_SELECTOR_NODES` of them. Replicate
    groups come from the user's own grouping on the canvas when there is any,
    and are otherwise guessed from sample names.

    Args:
        scene: The canvas scene, read for selector nodes, a batch node and
            the user's replicate groups.
        parent_window: Main window holding the loaded particle data.
        number: A selector node's number; 0, or a number no node carries,
            searches across the canvas instead.
        every: Without a node, search every loaded sample, whatever the
            selector nodes have checked.

    Returns:
        The resolved scope, with empty ``sample_names`` when nothing is loaded
        or the chosen node has no loaded sample checked.
    """
    pool = raw_pool(scene, parent_window)
    origin = "batch" if find_batch_node(scene) is not None and pool else "all"
    names = [n for n in without_repeats(pool.keys()) if pool.get(n)]
    node = find_selector(scene, number)
    if node is not None and getattr(node, "node_type", "") in CLUSTER_TYPES:
        pool = cluster_pool(node)
        names = list(pool)
        groups = tuple(resolve_groups(names, cluster_groups(node)))
        return AnalysisScope(tuple(names), "node", tuple(len(pool[n]) for n in names),
                             tuple(id(pool[n]) for n in names), groups,
                             len(selector_nodes(scene)), number, (), True,
                             clustering_summary(node))
    if node is not None:
        wanted = set(checked_samples(node))
        names, blanks = _without_blanks([n for n in names if n in wanted])
        counts = tuple(len(pool.get(n, ())) for n in names)
        pool_ids = tuple(id(pool.get(n)) for n in names)
        try:
            user_map = user_group_map(OneNode(node), names)
        except Exception:
            _itk_log.exception("[Insights] could not read the node's groups")
            user_map = {}
        groups = tuple(resolve_groups(names, user_map))
        return AnalysisScope(tuple(names), "node", counts, pool_ids, groups,
                             len(selector_nodes(scene)), number, node_labels(node), blanks=blanks)
    checked, selectors = canvas_samples(scene)
    picked = [n for n in names if n in set(checked)]
    if picked and not every:
        names, origin = picked, "canvas"
    names, blanks = _without_blanks(names)
    counts = tuple(len(pool.get(n, ())) for n in names)
    pool_ids = tuple(id(pool.get(n)) for n in names)
    try:
        user_map = user_group_map(scene, names)
    except Exception:
        _itk_log.exception("[Insights] could not read replicate groups")
        user_map = {}
    groups = tuple(resolve_groups(names, user_map))
    return AnalysisScope(tuple(names), origin, counts, pool_ids, groups, selectors, blanks=blanks)
