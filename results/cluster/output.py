"""What the Clustering node sends on: its particles, with each cluster acting as a sample.

Every particle leaves tagged with the cluster it was given, as its
``source_sample``, so any node behind the Clustering node (histogram,
isotopic ratio, Figure Builder, Insights, ...) works on the clusters with no
change of its own. The particle's real sample becomes its ``original_sample``
(its replicate), and the sample it arrived under is kept as
``cluster_sample``. Particles the clustering left out (filtered, too rare,
noise) are sent on as ``Unclassified``.

Pure logic, no Qt dependency.
"""

from __future__ import annotations

import re

import numpy as np

from results.utils_sort import isotope_mass_key

UNCLASSIFIED = "Unclassified"
"""Name of the particles the clustering left out."""

NAME_MODES = {"composition": "Cluster 4 (Al, Fe)", "number": "Cluster 4"}
"""How the clusters are named."""

NAME_ISOTOPES = 2
"""Isotopes named after the cluster number."""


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


def matches(state: dict, particles: list) -> bool:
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
    for i, s in zip(indices, samples):
        if str(particles[int(i)].get("source_sample", "Sample")) != str(s) and str(s) != "Sample":
            return False
    return True


def _symbol(label: str) -> str:
    """The element of an isotope label: ``27Al`` → ``Al``."""
    found = re.search(r"[A-Z][a-z]?", str(label))
    return found.group(0) if found else str(label)


def cluster_names(particles: list, rows: np.ndarray, labels: np.ndarray, mode: str) -> dict:
    """The name of every cluster, from its number and, by default, its main isotopes.

    The isotopes named are those detected in the largest share of the
    cluster's particles; between equally common ones, the lighter first.
    """
    names = {}
    for label in sorted(set(labels.tolist())):
        if label < 0:
            continue
        number = f"Cluster {label + 1}"
        if mode == "number":
            names[label] = number
            continue
        counts: dict[str, int] = {}
        for i in rows[labels == label]:
            for iso, value in (particles[int(i)].get("elements") or {}).items():
                if value and value > 0:
                    counts[iso] = counts.get(iso, 0) + 1
        top = []
        for iso in sorted(counts, key=lambda k: (-counts[k], isotope_mass_key(k))):
            symbol = _symbol(iso)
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
        ``Unclassified`` unless it is left out. Particles are copies; the input is not changed.
        Concentrations per mL are left out, since a cluster mixes samples
        with different volumes and dilutions. ``cluster_source`` records
        the algorithm, the number of clusters, their names, and the map and
        tree of :func:`cluster_views`.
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
    names = cluster_names(particles, rows, labels, config.get("output_names", "composition"))
    given = {int(r): names.get(int(lab), UNCLASSIFIED) for r, lab in zip(rows, labels)}
    send_unclassified = config.get("output_unclassified", True)
    kept = np.array([send_unclassified or given.get(i, UNCLASSIFIED) != UNCLASSIFIED
                     for i in range(len(particles))], dtype=bool)
    position = np.cumsum(kept) - 1
    out_particles = []
    for i, p in enumerate(particles):
        if not kept[i]:
            continue
        q = dict(p)
        name = given.get(i, UNCLASSIFIED)
        q["cluster_sample"] = p.get("source_sample", "Sample")
        q["original_sample"] = p.get("original_sample") or p.get("source_sample", "Sample")
        q["source_sample"] = name
        q["cluster"] = name
        out_particles.append(q)
    order = [names[k] for k in sorted(names)]
    if any(q["cluster"] == UNCLASSIFIED for q in out_particles):
        order.append(UNCLASSIFIED)
    out = dict(input_data)
    out.update({
        "type": "multiple_sample_data",
        "sample_names": order,
        "original_sample_names": list(dict.fromkeys(q["original_sample"] for q in out_particles)),
        "sample_config": None,
        "particle_data": out_particles,
        "total_particles": len(out_particles),
        "filtered_particles": len(out_particles),
        "sum_replicates": True,
        "concentration_meta": {},
        "cluster_source": dict({"algorithm": algorithm, "clusters": len(names), "names": order},
                               **cluster_views(state, algorithm, rows, names,
                                               kept, position)),
    })
    return out
