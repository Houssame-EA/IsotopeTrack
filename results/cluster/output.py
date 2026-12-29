"""What the Clustering node sends on: its particles, with each cluster acting as a sample.

Every particle leaves tagged with the cluster it was given, as its
``source_sample``, so any node behind the Clustering node (histogram,
isotopic ratio, Figure Builder, Insights, ...) works on the clusters with no
change of its own. When the node was fed more than one sample, each cluster
is split by sample, ``Cluster 1 (Al, Fe) · Sample A``, so every result
behind it still tells the samples apart. The sample a particle arrived under
is kept as ``cluster_sample``, its cluster as ``cluster``, and its replicate
as ``original_sample``. Particles the clustering left out (filtered, too
rare, noise) are sent on as ``Unclassified``, split by sample the same way.

Pure logic, no Qt dependency.
"""

from __future__ import annotations

import numpy as np

from results.cluster.names import (
    element_of,
    isotopes_in_name,
    short_name,
    usual_isotopes,
)
from results.detected import detected
from results.particle_reader import particle_values, take_particles, with_values
from results.utils_sort import isotope_mass_key

UNCLASSIFIED = "Unclassified"
"""Name of the particles the clustering left out."""

USUAL, TWO_MOST_COMMON, NUMBER = "elements", "composition", "number"
NAME_MODES = {USUAL: "Cluster 4 (Fe + Al)", NUMBER: "Cluster 4"}
"""How the clusters are named: after the elements that at least half of their particles have, or by number only.

Projects saved before 1.16.1 have :data:`TWO_MOST_COMMON`. They keep those names, which other nodes may use, until they
are clustered again.
"""

NAME_ISOTOPES = 2
"""Elements in the names of :data:`TWO_MOST_COMMON`."""

SAMPLE_SEP = " · "
"""Between a cluster and its sample in the name of a cluster split by sample."""


def group_name(cluster: str, sample: str, split: bool) -> str:
    """The sample name a cluster's particles of one sample are sent on under.

    Args:
        cluster: The cluster's name.
        sample: The sample the particles arrived under.
        split: Whether the node was fed more than one sample.

    Returns:
        ``cluster · sample`` when split, else the cluster's name alone.
    """
    return f"{cluster}{SAMPLE_SEP}{sample}" if split else cluster


def unclassified(names) -> list[str]:
    """The names among *names* holding the particles the clustering left out, split by sample or not."""
    return [str(n) for n in names if str(n).split(SAMPLE_SEP)[0] == UNCLASSIFIED]


def input_samples(input_data: dict | None, particles) -> list[str]:
    """The samples the node was fed, in the order the node before it lists them.

    A Single Sample node sends one sample, even when it sums replicates
    whose particles still carry their own sample names.
    """
    if (input_data or {}).get("type") == "sample_data":
        return [str(input_data.get("sample_name") or "Sample")]
    present = list(dict.fromkeys(map(str, particle_values(particles, "source_sample", "Sample"))))
    listed = [str(n) for n in (input_data or {}).get("sample_names") or [] if str(n) in present]
    return listed + [n for n in present if n not in listed]


def _meta_for(meta: dict, sample: str, alone: bool):
    """A sample's concentration metadata.

    Args:
        meta: The input's ``concentration_meta``.
        sample: The sample asked for.
        alone: Whether it is the input's only sample; its metadata is then
            the only entry, whatever name it was given.
    """
    if not isinstance(meta, dict) or not meta:
        return None
    entry = meta.get(sample)
    if entry is None and alone and len(meta) == 1:
        entry = next(iter(meta.values()))
    return entry


def result_for(state: dict | None, algorithm: str = "") -> tuple[str, np.ndarray] | None:
    """The algorithm whose clusters are sent on, and its label of every clustered particle.

    Args:
        state: The node's ``saved_cluster_state``.
        algorithm: The algorithm asked for; blank or unknown means the one the
            clustering picked as best, else the first.

    Returns:
        ``(algorithm, labels)``, or ``None`` when nothing has been clustered.
    """
    results = (state or {}).get("final_results") or {}
    if not results:
        return None
    name = algorithm if algorithm in results else (state.get("optimal_algo")
                                                   if state.get("optimal_algo") in results
                                                   else next(iter(results)))
    labels = (results.get(name) or {}).get("labels")
    if labels is None:
        return None
    return name, np.asarray(labels)


def matches(state: dict, particles) -> bool:
    """Whether a saved clustering still belongs to these particles.

    The clustering keeps, for every particle it used, the particle's place in
    the input and the sample it came from; both must still agree.
    """
    indices = state.get("particle_indices")
    samples = state.get("particle_samples")
    if indices is None:
        return len(particles) == len(samples) if samples is not None else False
    indices = np.asarray(indices)
    if indices.size and (indices.max() >= len(particles) or indices.min() < 0):
        return False
    if samples is None or len(samples) != len(indices):
        return True
    names = particle_values(particles, "source_sample", "Sample")
    return all(str(names[i]) == str(s) or str(s) == "Sample"
               for i, s in zip(indices.tolist(), samples))


def cluster_names(particles, rows: np.ndarray, labels: np.ndarray, mode: str, described=None, given=None) -> dict:
    """The name of every cluster, from its number and, by default, the elements that most of its particles have.

    Args:
        particles: The particles that reached the node.
        rows: Which of them were clustered.
        labels: The cluster of each of those.
        mode: One of :data:`NAME_MODES`, or :data:`TWO_MOST_COMMON`.
        described: What is known of each cluster (see :func:`~results.cluster.fitter.describe_clusters`); its elements
            are then named in the order of the window.
        given: Names that the user typed, by cluster.
    """
    described, given = described or {}, given or {}
    found = None
    if mode != "number":
        found = detected(particles, "elements")
        cluster_of = np.full(len(particles), -1)
        cluster_of[rows] = labels
        cluster_of = cluster_of[found.particle]
    names = {}
    for label in sorted(set(labels.tolist())):
        if label < 0:
            continue
        number = f"Cluster {label + 1}"
        if given.get(label):
            names[label] = f"{number} ({given[label]})"
            continue
        if mode == "number":
            names[label] = number
            continue
        isotope, first, count = np.unique(
            found.isotope[cluster_of == label], return_index=True, return_counts=True)
        order = np.argsort(first)
        counts = {found.labels[i]: n
                  for i, n in zip(isotope[order].tolist(), count[order].tolist())}
        common = sorted(counts, key=lambda k: (-counts[k], isotope_mass_key(k)))
        if mode != TWO_MOST_COMMON:
            members = int(np.count_nonzero(labels == label))
            known = described.get(label)
            usual = isotopes_in_name(known) if known else usual_isotopes(
                {iso: counts[iso] / members for iso in common})
            names[label] = f"{number} ({short_name(usual)})" if usual else number
            continue
        top = []
        for iso in common:
            symbol = element_of(iso)
            if symbol not in top:
                top.append(symbol)
            if len(top) == NAME_ISOTOPES:
                break
        names[label] = f"{number} ({', '.join(top)})" if top else number
    return names


MAP_METHODS = ("PCA", "t-SNE", "UMAP")
"""Reductions whose coordinates the clustering ran in, and so can be drawn as its map."""

MAP_DIMS = 3
"""Coordinates kept for the map: enough for a 2-D or a 3-D view."""


def reduction_info(method: str | None, model=None, features: list | None = None) -> dict | None:
    """What the clustering's own reduction can show, recorded when it ran.

    Args:
        method: The reduction the clustering ran in (``cfg['_matrix_mode']``).
        model: The fitted PCA, when the reduction was a PCA.
        features: Names of the columns the PCA was fitted on.

    Returns:
        ``{"method", "variance", "loadings", "features", "components",
        "inputs"}``, all but the method only for a PCA: its explained
        variance, its loadings when each column is one isotope, and how many
        components it kept of how many columns; ``None`` when the clustering
        ran without a reduction.
    """
    if method not in MAP_METHODS:
        return None
    info = {"method": method, "variance": None, "loadings": None, "features": None,
            "components": None, "inputs": None}
    if method == "PCA" and model is not None:
        if getattr(model, "n_components_", None) is not None:
            info["components"] = int(model.n_components_)
        if getattr(model, "n_features_in_", None) is not None:
            info["inputs"] = int(model.n_features_in_)
        ratio = getattr(model, "explained_variance_ratio_", None)
        comps = getattr(model, "components_", None)
        if ratio is not None:
            info["variance"] = [float(v) for v in np.asarray(ratio)[:MAP_DIMS]]
        if comps is not None and features and np.asarray(comps).shape[1] == len(features):
            info["loadings"] = np.asarray(comps, float)[:MAP_DIMS].tolist()
            info["features"] = list(features)
    return info


def tree_info(estimator, linkage: str = "ward") -> dict | None:
    """The top of the tree a hierarchical clustering built, read from its fit.

    Args:
        estimator: The fitted ``AgglomerativeClustering``, or None.
        linkage: Its linkage method.

    Returns:
        ``{"merges", "n_leaves", "leaf_labels", "linkage"}`` in scipy's
        ``[a, b, height, size]`` form, at most
        :data:`results.cluster.detail.MAX_DENDRO_LEAVES` leaves, or ``None``
        when the estimator kept no merge heights.
    """
    if estimator is None:
        return None
    from results.cluster.detail import _linkage_from_estimator
    merges, n_leaves, leaf_labels = _linkage_from_estimator(estimator)
    if merges is None:
        return None
    return {"merges": merges, "n_leaves": int(n_leaves),
            "leaf_labels": [int(v) for v in leaf_labels], "linkage": str(linkage)}


def cluster_views(state: dict, algorithm: str, rows: np.ndarray, names: dict,
                  kept: np.ndarray | None = None, position: np.ndarray | None = None) -> dict:
    """The map and the tree of the clustering, as the node computed them.

    Nothing is fitted here: the map is the reduction the clustering itself
    ran in, and the tree is the hierarchical fit's own, given only when the
    clusters sent on are that fit's.

    Args:
        state: The node's ``saved_cluster_state``.
        algorithm: The algorithm whose clusters are sent on.
        rows: Index of each clustered particle among the node's input particles.
        names: Cluster name of each label.
        kept: Which input particles are sent on; None means all.
        position: Index of each input particle among those sent on.

    Returns:
        ``{"map": ..., "tree": ...}``; either is ``None`` when the clustering
        has none. The map holds ``coords`` and ``rows``, the index of each
        point among the particles sent on, beside :func:`reduction_info`'s
        fields; points of particles left out are dropped.
    """
    views = {"map": None, "tree": None}
    info = state.get("reduction")
    matrix = state.get("data_matrix")
    if info and matrix is not None:
        matrix = np.asarray(matrix)
        if matrix.ndim == 2 and len(matrix) == len(rows) and matrix.shape[1] >= 2:
            shown = (np.ones(len(rows), dtype=bool) if kept is None
                     else kept[np.asarray(rows, dtype=int)])
            sent = rows[shown] if position is None else position[rows[shown]]
            views["map"] = dict(info, coords=matrix[shown, :MAP_DIMS], rows=sent)
    tree = state.get("tree")
    if tree and algorithm == "Hierarchical":
        views["tree"] = dict(tree, leaf_names=[names.get(int(v), UNCLASSIFIED)
                                               for v in tree.get("leaf_labels", [])])
    return views


def cluster_output(input_data: dict | None, state: dict | None, config: dict | None) -> dict | None:
    """The data the Clustering node sends on, or ``None`` before a clustering matches its input.

    Args:
        input_data: What the node received.
        state: Its ``saved_cluster_state``.
        config: Its settings: ``output_algorithm``, ``output_names`` and
            ``output_unclassified`` (False leaves the unclassified particles out).

    Returns:
        A ``multiple_sample_data`` dict whose samples are the clusters, plus
        ``Unclassified`` unless it is left out; with more than one sample in
        the input, each of them split by sample (see :func:`group_name`),
        clusters first, then samples in the input's order. Particles are
        copies, stored like the input's (dictionaries or a table); the input
        is not changed. Each sample sent on keeps the
        concentration metadata of the sample its particles came from, so
        particles per mL stay right. ``cluster_source`` records the
        algorithm, the number of clusters, their names, whether and how
        they were split by sample, and the map and tree of
        :func:`cluster_views`.
    """
    config = config or {}
    particles = (input_data or {}).get("particle_data") or []
    found = result_for(state, config.get("output_algorithm", ""))
    if not particles or found is None or not matches(state, particles):
        return None
    algorithm, labels = found
    indices = state.get("particle_indices")
    rows = np.arange(len(particles)) if indices is None else np.asarray(indices, dtype=int)
    if len(rows) != len(labels):
        return None
    names = cluster_names(particles, rows, labels, config.get("output_names", USUAL),
                          (state.get("characterisation") or {}).get(algorithm),
                          (state.get("given_names") or {}).get(algorithm))
    given = np.full(len(particles), UNCLASSIFIED, dtype=object)
    given[rows] = [names.get(lab, UNCLASSIFIED) for lab in labels.tolist()]
    kept = np.full(len(particles), True)
    if not config.get("output_unclassified", True):
        kept = (given != UNCLASSIFIED).astype(bool)
    position = np.cumsum(kept) - 1
    samples = input_samples(input_data, particles)
    split = len(samples) > 1
    sent = take_particles(particles, np.flatnonzero(kept))
    cluster = given[kept].tolist()
    sample = particle_values(sent, "source_sample", "Sample")
    original = [o or s for o, s in zip(particle_values(sent, "original_sample"), sample)]
    present = set(zip(cluster, map(str, sample)))
    named = {pair: group_name(*pair, split) for pair in present}
    out_particles = with_values(sent, {
        "cluster_sample": sample,
        "original_sample": original,
        "source_sample": [named[c, str(s)] for c, s in zip(cluster, sample)],
        "cluster": cluster})
    clusters = [names[k] for k in sorted(names)]
    if UNCLASSIFIED in cluster:
        clusters.append(UNCLASSIFIED)
    if split:
        groups = {group_name(c, s, True): {"cluster": c, "sample": s}
                  for c in clusters for s in samples if (c, s) in present}
    else:
        groups = {c: {"cluster": c, "sample": samples[0]} for c in clusters}
    meta = (input_data or {}).get("concentration_meta") or {}
    concentration = {}
    for group, where in groups.items():
        entry = _meta_for(meta, where["sample"], not split)
        if entry:
            concentration[group] = entry
    out = dict(input_data)
    out.update({
        "type": "multiple_sample_data",
        "sample_names": list(groups),
        "original_sample_names": list(dict.fromkeys(original)),
        "sample_config": None,
        "particle_data": out_particles,
        "total_particles": len(out_particles),
        "filtered_particles": len(out_particles),
        "sum_replicates": True,
        "concentration_meta": concentration,
        "cluster_source": dict({"algorithm": algorithm, "clusters": len(names), "names": clusters,
                                "by_sample": split, "samples": samples, "groups": groups},
                               **cluster_views(state, algorithm, rows, names,
                                               kept, position)),
    })
    return out
