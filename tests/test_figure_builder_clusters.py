"""Figure Builder panels read from the Clustering node: its own map and its own tree."""

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from results.cluster.output import cluster_output, tree_info
from results.figure_builder.core import engine
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.core.spec import make_panel, normalise_spec


def clustered(algorithm="Hierarchical", reduction="PCA"):
    """Twelve particles in two clear clusters, clustered as the node does it."""
    from sklearn.cluster import AgglomerativeClustering
    from sklearn.decomposition import PCA

    rng = np.random.default_rng(3)
    a = rng.normal([50, 5, 1], 1, (6, 3))
    b = rng.normal([2, 40, 30], 1, (6, 3))
    counts = np.vstack([a, b]).clip(0.5)
    isotopes = ["27Al", "56Fe", "63Cu"]
    particles = [{"source_sample": "S", "elements": dict(zip(isotopes, row))} for row in counts]
    x = np.log(counts) - np.log(counts).mean(axis=1, keepdims=True)
    pca = PCA(n_components=2).fit(x)
    coords = pca.transform(x)
    est = AgglomerativeClustering(n_clusters=2, compute_distances=True).fit(coords)
    state = {"final_results": {algorithm: {"labels": est.labels_}}, "optimal_algo": algorithm,
             "particle_indices": np.arange(12), "particle_samples": np.array(["S"] * 12),
             "data_matrix": coords, "tree": tree_info(est, "ward"),
             "reduction": None if reduction is None else {
                 "method": "PCA", "variance": list(pca.explained_variance_ratio_),
                 "loadings": pca.components_.tolist(), "features": isotopes}}
    data = {"type": "multiple_sample_data", "sample_names": ["S"], "particle_data": particles}
    return ParticleTable.from_input(cluster_output(data, state, {}), "Counts")


def render(table, **panel):
    spec = normalise_spec({"panels": [make_panel(**panel)]})
    fig = Figure(figsize=(5, 4))
    FigureCanvasAgg(fig)
    return engine.render(fig, spec, table)


def test_the_pca_panel_draws_the_map_the_clustering_ran_in():
    table = clustered()
    assert table.cluster_source["map"]["method"] == "PCA"
    report = render(table, kind="pca", group_by="sample")
    assert not report.errors
    assert any("Map from the Clustering node" in s for s in report.stats)
    assert not any(s.startswith("PCA (") for s in report.stats)


def test_no_second_pca_when_the_clustering_had_no_reduction():
    report = render(clustered(reduction=None), kind="pca", group_by="sample")
    assert "without PCA, t-SNE or UMAP" in next(iter(report.errors.values()))


def test_the_dendrogram_is_the_hierarchical_fit():
    report = render(clustered(), kind="cluster_tree")
    assert not report.errors
    assert any("ward linkage" in s and "2 clusters" in s for s in report.stats)


def test_no_dendrogram_for_other_algorithms_or_without_a_clustering_node():
    report = render(clustered(algorithm="K-Means"), kind="cluster_tree")
    assert "not from a hierarchical clustering" in next(iter(report.errors.values()))
    plain = ParticleTable.from_input({"type": "sample_data", "sample_name": "S",
                                      "particle_data": [{"elements": {"27Al": 1.0}}]}, "Counts")
    report = render(plain, kind="cluster_tree")
    assert "Connect a Clustering node" in next(iter(report.errors.values()))


def test_a_pca_panel_without_a_clustering_node_still_fits_its_own():
    plain = ParticleTable.from_input({"type": "sample_data", "sample_name": "S", "particle_data": [
        {"elements": {"27Al": float(i + 1), "56Fe": float(10 - i), "63Cu": float(i % 3 + 1)}}
        for i in range(8)]}, "Counts")
    report = render(plain, kind="pca", isotopes="27Al, 56Fe, 63Cu")
    assert not report.errors
    assert any(s.startswith("PCA (") for s in report.stats)


@pytest.fixture(autouse=True)
def _agg():
    import matplotlib
    matplotlib.use("Agg")
