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


def cluster_output(input_data: dict | None, state: dict | None, config: dict | None) -> dict | None:
    """The data the Clustering node sends on, or ``None`` before a clustering matches its input.

    Args:
        input_data: What the node received.
        state: Its ``saved_cluster_state``.
        config: Its settings: ``output_algorithm`` and ``output_names``.

    Returns:
        A ``multiple_sample_data`` dict whose samples are the clusters, plus
        ``Unclassified``. Particles are copies; the input is not changed.
        Concentrations per mL are left out, since a cluster mixes samples
        with different volumes and dilutions. ``cluster_source`` records
        the algorithm, the number of clusters and their names.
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
    out_particles = []
    for i, p in enumerate(particles):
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
        "cluster_source": {"algorithm": algorithm, "clusters": len(names), "names": order},
    })
    return out
