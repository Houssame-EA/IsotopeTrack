"""What the numbered nodes of the results canvas hold for the Insights: checked samples and clusters."""

from __future__ import annotations

import logging

import numpy as np

from results.particle_reader import particle_values, split_particles

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


def find_batch_node(scene):
    """Find the batch node feeding the canvas, if there is one.

    Args:
        scene: The canvas scene.

    Returns:
        The batch sample selector node, or ``None``.
    """
    for node in getattr(scene, "workflow_nodes", []):
        if getattr(node, "node_type", "") == "batch_sample_selector":
            return node
    return None


def without_repeats(seq) -> list[str]:
    """Drop duplicates and falsy entries while preserving order.

    Args:
        seq: Any iterable of strings.

    Returns:
        The distinct truthy items, first occurrence order preserved.
    """
    seen: set = set()
    return [x for x in seq if x and not (x in seen or seen.add(x))]


MAX_SELECTOR_NODES = 10
"""Most sample selector nodes Insights follows before searching every sample."""

SELECTOR_TYPES = ("sample_selector", "multiple_sample_selector")
"""Node types whose checked samples set what Insights searches."""

CLUSTER_TYPES = ("clustering_plot",)
"""Node types whose clusters Insights can search like samples."""

CLUSTER_SEP = " · "
"""Between a cluster (split by sample or not) and a replicate in the name of one Insights sample."""


def cluster_nodes(scene) -> list:
    """The Clustering nodes on the canvas, in the order they were added."""
    return [n for n in getattr(scene, "workflow_nodes", None) or []
            if getattr(n, "node_type", "") in CLUSTER_TYPES]


def cluster_pool(node) -> dict:
    """What a Clustering node sends on, split into one Insights sample per group and replicate.

    The groups are the samples the node sends on: its clusters, each split
    by sample when the node was fed more than one. A group whose particles
    come from replicates is split into ``group · replicate``, so the
    replicate checks work in every group; any other keeps the group's name.
    The split is kept until the clustering, its input or its settings
    change, so the same lists come back on every call.

    Returns:
        ``{name: particles}``, empty before a clustering matches the input.
    """
    cfg = getattr(node, "config", None) or {}
    key = (id(getattr(node, "saved_cluster_state", None)), id(getattr(node, "input_data", None)),
           cfg.get("output_algorithm"), cfg.get("output_names"),
           cfg.get("output_unclassified", True))
    cached = getattr(node, "_insights_pool", None)
    if cached is not None and cached[0] == key:
        return cached[1]
    try:
        out = node.get_output_data() or {}
    except Exception:
        _itk_log.exception("[Insights] could not read the clusters")
        out = {}
    order = {name: i for i, name in enumerate(out.get("sample_names") or [])}
    particles = out.get("particle_data") or []
    origins = list(zip(map(str, particle_values(particles, "source_sample", "")),
                       map(str, particle_values(particles, "original_sample", ""))))
    replicated: dict[str, set] = {}
    for group, replicate in set(origins):
        replicated.setdefault(group, set()).add(replicate)
    named = {(group, replicate): f"{group}{CLUSTER_SEP}{replicate}"
             if len(replicated[group]) > 1 else group for group, replicate in set(origins)}
    groups = {name: origin[0] for origin, name in named.items()}
    pool = split_particles(particles, [named[origin] for origin in origins])
    pool = dict(sorted(pool.items(), key=lambda kv: (order.get(groups[kv[0]], 1e9), kv[0])))
    node._insights_pool = (key, pool)
    node._insights_groups = groups
    return pool


def cluster_groups(node) -> dict[str, str]:
    """The group, a sample the Clustering node sends on, of each Insights sample of :func:`cluster_pool`."""
    cluster_pool(node)
    return dict(getattr(node, "_insights_groups", None) or {})


def cluster_count(node) -> int:
    """How many clusters, Unclassified apart, a Clustering node sends on."""
    from results.cluster.output import UNCLASSIFIED
    return len({str(c or "") for members in cluster_pool(node).values()
                for c in particle_values(members, "cluster")} - {UNCLASSIFIED, ""})


def clustering_summary(node) -> tuple:
    """How a Clustering node made the clusters it sends on, as ``(name, value)`` pairs.

    Read from what the node saved when it ran; nothing is computed again.

    Returns:
        Pairs for ``algorithm``, ``clusters``, ``particles``, ``scaling``,
        ``method`` (the reduction, or ``"None"``), ``dims`` (columns the
        clustering ran on), ``components`` and ``inputs`` (a PCA's kept
        components and the columns it had), ``variance`` and ``tree``;
        empty before a clustering.
    """
    from results.cluster.output import result_for
    state = getattr(node, "saved_cluster_state", None) or {}
    cfg = getattr(node, "config", None) or {}
    found = result_for(state, cfg.get("output_algorithm", ""))
    if found is None:
        return ()
    algorithm, labels = found
    labels = np.asarray(labels).astype(int)
    reduction = state.get("reduction") or {}
    matrix = state.get("data_matrix")
    dims = int(np.shape(matrix)[1]) if matrix is not None and np.ndim(matrix) == 2 else 0
    return (("algorithm", str(algorithm)),
            ("clusters", len({int(v) for v in labels if v >= 0})),
            ("particles", len(labels)),
            ("scaling", str(cfg.get("scaling", "CLR"))),
            ("method", str(reduction.get("method") or "None")),
            ("dims", dims),
            ("components", reduction.get("components")),
            ("inputs", reduction.get("inputs")),
            ("variance", tuple(reduction.get("variance") or ())),
            ("tree", bool(state.get("tree")) and algorithm == "Hierarchical"))


def cluster_of(name: str) -> str:
    """The cluster of an Insights sample named ``cluster``, ``cluster · sample`` or ``cluster · sample · replicate``."""
    return str(name).split(CLUSTER_SEP)[0]


def selector_nodes(scene) -> list:
    """The Single and Multi-Sample nodes on the canvas, in the order they were added."""
    return [n for n in getattr(scene, "workflow_nodes", None) or []
            if getattr(n, "node_type", "") in SELECTOR_TYPES]


def checked_samples(node) -> list[str]:
    """The samples a selector node has checked.

    A Single Sample node checks its sample, or all its replicates when it sums
    them. A Multi-Sample node checks the samples marked included in its
    table, or its selected samples when it has no table.

    Args:
        node: A Single or Multi-Sample node.

    Returns:
        Sample names, in the node's order; empty when nothing is checked.
    """
    if getattr(node, "node_type", "") == "sample_selector":
        members = list(getattr(node, "replicate_samples", None) or [])
        if getattr(node, "sum_replicates", False) and members:
            return [str(m) for m in members]
        sample = getattr(node, "selected_sample", None)
        return [str(sample)] if sample else []
    config = getattr(node, "sample_config", None) or {}
    if config:
        return [str(s) for s, c in config.items() if (c or {}).get("included")]
    return [str(s) for s in getattr(node, "selected_samples", None) or []]


def node_number(node) -> int:
    """The number a selector node shows on the canvas, or 0 when it has none."""
    try:
        return int(getattr(node, "insights_number", 0) or 0)
    except (TypeError, ValueError):
        return 0


def numbered_selectors(scene) -> list:
    """The numbered Single and Multi-Sample nodes and Clustering nodes, in number order."""
    return sorted((n for n in selector_nodes(scene) + cluster_nodes(scene) if node_number(n) > 0),
                  key=node_number)


def find_selector(scene, number: int):
    """The selector or Clustering node carrying *number*, or ``None``."""
    for node in selector_nodes(scene) + cluster_nodes(scene):
        if number and node_number(node) == number:
            return node
    return None


def node_labels(node) -> tuple[str, ...]:
    """The isotope labels a selector node sends on; empty when it keeps every element."""
    out = []
    chosen = getattr(node, "selected_isotopes", None) or []
    for item in (node.isotopes_left() if hasattr(node, "isotopes_left") else []) or chosen:
        label = item.get("label") if isinstance(item, dict) else item
        if label and str(label) not in out:
            out.append(str(label))
    return tuple(out)


class OneNode:
    """A scene holding one node, for reading that node's own replicate groups."""

    def __init__(self, node):
        """Hold *node* as the only workflow node."""
        self.workflow_nodes = [node]


def canvas_samples(scene) -> tuple[list[str], int]:
    """The samples checked across the canvas's selector nodes.

    Args:
        scene: The canvas scene.

    Returns:
        ``(samples, selectors)``: every checked sample once, in node order,
        and how many selector nodes there are. *samples* is empty when there
        are more than :data:`MAX_SELECTOR_NODES` of them, so every sample is
        searched instead.
    """
    nodes = selector_nodes(scene)
    if len(nodes) > MAX_SELECTOR_NODES:
        return [], len(nodes)
    return without_repeats(s for node in nodes for s in checked_samples(node)), len(nodes)
