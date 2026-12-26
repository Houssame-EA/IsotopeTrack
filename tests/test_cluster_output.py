"""What the Clustering node sends on: clusters as samples, left-out particles as Unclassified."""

import numpy as np
import pytest

from results.cluster.output import (
    UNCLASSIFIED, cluster_output, cluster_views, matches, reduction_info, tree_info,
)
from results.particle_reader import as_dicts


def particle(sample, elements, original=None):
    p = {"source_sample": sample, "elements": elements}
    if original:
        p["original_sample"] = original
    return p


def data():
    particles = [
        particle("A", {"27Al": 5, "56Fe": 3}, "A_1"),
        particle("A", {"63Cu": 4, "56Fe": 2}, "A_2"),
        particle("B", {"27Al": 6, "56Fe": 1}),
        particle("B", {"63Cu": 2}),
        particle("B", {"63Cu": 7, "56Fe": 4}),
    ]
    return {"type": "multiple_sample_data", "sample_names": ["A", "B"],
            "particle_data": particles, "concentration_meta": {"A": {"volume_ml": 1.0}},
            "selected_isotopes": [{"label": "27Al"}]}


def state(labels=(0, 1, 0, 1), indices=(0, 1, 2, 4)):
    samples = [data()["particle_data"][i]["source_sample"] for i in indices]
    return {"final_results": {"K-Means": {"labels": np.array(labels)},
                              "Hierarchical": {"labels": np.array([0, 0, 0, -1])}},
            "optimal_algo": "K-Means", "particle_indices": np.array(indices),
            "particle_samples": np.array(samples)}


def test_clusters_become_the_samples_and_left_out_particles_are_unclassified():
    source = data()
    out = cluster_output(source, state(), {})
    clusters = [p["cluster"] for p in as_dicts(out["particle_data"])]
    assert clusters == ["Cluster 1 (Al, Fe)", "Cluster 2 (Fe, Cu)", "Cluster 1 (Al, Fe)",
                        UNCLASSIFIED, "Cluster 2 (Fe, Cu)"]
    assert [p["source_sample"] for p in as_dicts(out["particle_data"])] == [
        "Cluster 1 (Al, Fe) · A", "Cluster 2 (Fe, Cu) · A", "Cluster 1 (Al, Fe) · B",
        "Unclassified · B", "Cluster 2 (Fe, Cu) · B"]
    assert out["sample_names"] == ["Cluster 1 (Al, Fe) · A", "Cluster 1 (Al, Fe) · B",
                                   "Cluster 2 (Fe, Cu) · A", "Cluster 2 (Fe, Cu) · B",
                                   "Unclassified · B"]
    assert [p["original_sample"] for p in as_dicts(out["particle_data"])] == ["A_1", "A_2", "B", "B", "B"]
    assert [p["cluster_sample"] for p in as_dicts(out["particle_data"])] == ["A", "A", "B", "B", "B"]
    assert out["concentration_meta"] == {"Cluster 1 (Al, Fe) · A": {"volume_ml": 1.0},
                                         "Cluster 2 (Fe, Cu) · A": {"volume_ml": 1.0}}
    src = out["cluster_source"]
    assert src["algorithm"] == "K-Means" and src["by_sample"] and src["samples"] == ["A", "B"]
    assert src["names"] == ["Cluster 1 (Al, Fe)", "Cluster 2 (Fe, Cu)", UNCLASSIFIED]
    assert src["groups"]["Cluster 2 (Fe, Cu) · B"] == {"cluster": "Cluster 2 (Fe, Cu)",
                                                       "sample": "B"}
    assert list(src["groups"]) == out["sample_names"]
    assert source["particle_data"][0]["source_sample"] == "A"
    assert "cluster" not in source["particle_data"][0]


def test_names_by_number_and_another_algorithm_with_noise():
    out = cluster_output(data(), state(), {"output_algorithm": "Hierarchical",
                                           "output_names": "number"})
    names = [p["cluster"] for p in as_dicts(out["particle_data"])]
    assert names == ["Cluster 1", "Cluster 1", "Cluster 1", UNCLASSIFIED, UNCLASSIFIED]
    assert out["sample_names"] == ["Cluster 1 · A", "Cluster 1 · B", "Unclassified · B"]


def test_an_unknown_algorithm_falls_back_to_the_best_one():
    out = cluster_output(data(), state(), {"output_algorithm": "Gone"})
    assert out["cluster_source"]["algorithm"] == "K-Means"


@pytest.mark.parametrize("change", ["fewer particles", "other samples"])
def test_nothing_is_sent_when_the_input_changed_since_the_clustering(change):
    source = data()
    if change == "fewer particles":
        source["particle_data"] = source["particle_data"][:3]
    else:
        for p in source["particle_data"]:
            p["source_sample"] = "C"
    assert not matches(state(), source["particle_data"])
    assert cluster_output(source, state(), {}) is None


def test_nothing_is_sent_before_any_clustering():
    assert cluster_output(data(), None, {}) is None
    assert cluster_output(data(), {"final_results": {}}, {}) is None


def one_sample():
    source = data()
    for p in source["particle_data"]:
        p["source_sample"] = "A"
    source["sample_names"] = ["A"]
    source["concentration_meta"] = {"A": {"volume_ml": 2.0, "dilution_factor": 10.0}}
    return source


def one_sample_state():
    st = state()
    st["particle_samples"] = np.array(["A"] * 4)
    return st


def test_one_sample_keeps_the_cluster_names_and_its_concentration():
    out = cluster_output(one_sample(), one_sample_state(), {})
    assert out["sample_names"] == ["Cluster 1 (Al, Fe)", "Cluster 2 (Fe, Cu)", UNCLASSIFIED]
    assert [p["source_sample"] for p in as_dicts(out["particle_data"])] == [
        p["cluster"] for p in as_dicts(out["particle_data"])]
    assert not out["cluster_source"]["by_sample"]
    assert out["concentration_meta"] == {n: {"volume_ml": 2.0, "dilution_factor": 10.0}
                                         for n in out["sample_names"]}


def test_one_sample_under_another_name_still_finds_its_concentration():
    source = one_sample()
    source["concentration_meta"] = {"A [W1]": {"volume_ml": 2.0}}
    out = cluster_output(source, one_sample_state(), {})
    assert set(out["concentration_meta"]) == set(out["sample_names"])


def test_a_single_sample_node_summing_replicates_is_one_sample():
    source = data()
    source.update({"type": "sample_data", "sample_name": "Summed: A, B",
                   "concentration_meta": {"Summed: A, B": {"volume_ml": 1.0}}})
    source.pop("sample_names")
    out = cluster_output(source, state(), {})
    assert out["sample_names"] == ["Cluster 1 (Al, Fe)", "Cluster 2 (Fe, Cu)", UNCLASSIFIED]
    assert not out["cluster_source"]["by_sample"]
    assert out["cluster_source"]["samples"] == ["Summed: A, B"]
    assert set(out["concentration_meta"]) == set(out["sample_names"])


def test_a_sample_without_concentration_borrows_none_from_another():
    out = cluster_output(data(), state(), {})
    assert not any(n.endswith(" · B") for n in out["concentration_meta"])


def test_split_samples_follow_the_input_order():
    source = data()
    source["sample_names"] = ["B", "A"]
    out = cluster_output(source, state(), {})
    assert out["sample_names"][:2] == ["Cluster 1 (Al, Fe) · B", "Cluster 1 (Al, Fe) · A"]
    assert out["cluster_source"]["samples"] == ["B", "A"]


def test_per_ml_is_right_for_every_split_sample():
    from results.figure_builder.core.expressions import ParticleTable
    from results.figures.base.per_ml import per_ml_factor
    source = data()
    source["concentration_meta"] = {"A": {"volume_ml": 1.0, "dilution_factor": 4.0},
                                    "B": {"volume_ml": 2.0, "dilution_factor": 1.0}}
    out = cluster_output(source, state(), {})
    assert per_ml_factor(out, "Cluster 1 (Al, Fe) · A") == 4.0
    assert per_ml_factor(out, "Cluster 1 (Al, Fe) · B") == 0.5
    table = ParticleTable.from_input(out)
    assert table.column("per_ml").tolist() == [4.0, 4.0, 0.5, 0.5, 0.5]


def test_figure_builder_groups_by_cluster_or_by_cluster_and_sample():
    from results.figure_builder.charts.clusters import _cluster_colours
    from results.figure_builder.core.common import resolve_groups
    from results.figure_builder.core.expressions import ParticleTable
    table = ParticleTable.from_input(cluster_output(data(), state(), {}))
    by_cluster = resolve_groups({"group_by": "cluster"}, table)
    assert [g.key for g in by_cluster] == ["Cluster 1 (Al, Fe)", "Cluster 2 (Fe, Cu)",
                                           UNCLASSIFIED]
    assert [int(g.mask.sum()) for g in by_cluster] == [2, 2, 1]
    by_sample = resolve_groups({"group_by": "sample"}, table)
    assert [g.key for g in by_sample][:2] == ["Cluster 1 (Al, Fe) · A", "Cluster 1 (Al, Fe) · B"]
    assert set(_cluster_colours({}, table)) == {g.key for g in by_cluster}
    assert table.column("cluster").tolist()[3] == UNCLASSIFIED


class _Node:
    def __init__(self, out):
        self.out = out
        self.config = {}
        self.saved_cluster_state = object()
        self.input_data = object()

    def get_output_data(self):
        return self.out


def test_the_node_has_an_output_and_pushes_it_to_connected_nodes(qapp):
    from PySide6.QtWidgets import QGraphicsScene

    from results.cluster.dialog import ClusteringPlotNode
    from widget.canvas_widgets import ClusteringPlotNodeItem

    class Sink:
        def __init__(self):
            self.got = []

        def process_data(self, value):
            self.got.append(value)

    node = ClusteringPlotNode()
    assert node._has_output and node.output_channels == ["output"]
    node.input_data = data()
    node.saved_cluster_state = state()
    item = ClusteringPlotNodeItem(node)
    scene = QGraphicsScene()
    sink = Sink()
    cleared = []
    scene.workflow_links = [type("Link", (), {"source_node": node, "sink_node": sink})()]
    scene._clear_node_data = cleared.append
    scene.addItem(item)
    node.output_changed.emit()
    qapp.processEvents()
    assert sink.got and sink.got[-1]["sample_names"][0] == "Cluster 1 (Al, Fe) · A"
    node.input_data = dict(data(), particle_data=data()["particle_data"][:2])
    item._push_downstream()
    assert cleared == [sink]



def test_deleting_the_node_frees_its_clustering_and_window(qapp):
    from PySide6.QtWidgets import QDialog

    from results.cluster.dialog import ClusteringPlotNode
    from widget.canvas_widgets import EnhancedCanvasScene

    node = ClusteringPlotNode()
    node.input_data = data()
    node.saved_cluster_state = state()
    node._insights_pool = (("key",), {"Cluster 1 · A": []})
    window = QDialog()
    node._figure_dialog = window
    EnhancedCanvasScene._release_node_data(node)
    assert node.input_data is None
    assert node.saved_cluster_state is None
    assert node._insights_pool is None
    assert node._figure_dialog is None and not window.isVisible()
    assert node.get_output_data() is None


def test_the_map_is_the_pca_the_clustering_ran_in():
    from sklearn.decomposition import PCA

    from results.cluster.prep import apply_reduction

    rng = np.random.default_rng(0)
    scaled = rng.normal(size=(4, 3))
    fitted = {}
    coords = apply_reduction("PCA", scaled, {"n_components": 2}, keep=fitted)
    assert isinstance(fitted["model"], PCA)
    info = reduction_info("PCA", fitted["model"], ["27Al", "56Fe", "63Cu"])
    assert info["features"] == ["27Al", "56Fe", "63Cu"] and len(info["loadings"]) == 2
    assert info["variance"] == pytest.approx(list(fitted["model"].explained_variance_ratio_))
    st = dict(state(), data_matrix=coords, reduction=info)
    out = cluster_output(data(), st, {})
    shown = out["cluster_source"]["map"]
    assert shown["method"] == "PCA"
    assert np.array_equal(shown["coords"], coords) and list(shown["rows"]) == [0, 1, 2, 4]


def test_no_map_without_a_reduction_and_no_loadings_for_ilr_columns():
    assert reduction_info("None") is None and reduction_info(None) is None
    assert reduction_info("t-SNE") == {"method": "t-SNE", "variance": None, "loadings": None,
                                      "features": None, "components": None, "inputs": None}

    class Model:
        explained_variance_ratio_ = np.array([0.7, 0.3])
        components_ = np.ones((2, 2))

    info = reduction_info("PCA", Model(), ["27Al", "56Fe", "63Cu"])
    assert info["loadings"] is None and info["variance"] == [0.7, 0.3]
    out = cluster_output(data(), dict(state(), data_matrix=np.ones((4, 5))), {})
    assert out["cluster_source"]["map"] is None


def test_the_tree_is_the_hierarchical_fit_and_only_for_its_clusters():
    from sklearn.cluster import AgglomerativeClustering

    rng = np.random.default_rng(1)
    x = np.vstack([rng.normal(0, 0.1, (5, 2)), rng.normal(5, 0.1, (5, 2))])
    est = AgglomerativeClustering(n_clusters=2, compute_distances=True).fit(x)
    tree = tree_info(est, "ward")
    assert tree["linkage"] == "ward" and tree["n_leaves"] == 10
    assert len(tree["merges"]) == 9
    assert tree_info(None) is None
    rows = np.arange(10)
    names = {0: "Cluster 1", 1: "Cluster 2"}
    st = {"tree": tree}
    views = cluster_views(st, "Hierarchical", rows, names)
    assert set(views["tree"]["leaf_names"]) == {"Cluster 1", "Cluster 2"}
    assert cluster_views(st, "K-Means", rows, names)["tree"] is None


def test_the_unclassified_particles_can_be_left_out_and_the_map_follows():
    coords = np.arange(8, dtype=float).reshape(4, 2)
    info = {"method": "PCA", "variance": None, "loadings": None, "features": None}
    st = dict(state(), data_matrix=coords, reduction=info)
    cfg = {"output_algorithm": "Hierarchical", "output_unclassified": False}
    out = cluster_output(data(), st, cfg)
    assert not any(n.startswith(UNCLASSIFIED) for n in out["sample_names"])
    assert [p["cluster"] for p in as_dicts(out["particle_data"])] == [out["cluster_source"]["names"][0]] * 3
    shown = out["cluster_source"]["map"]
    assert list(shown["rows"]) == [0, 1, 2]
    assert np.array_equal(shown["coords"], coords[:3])
    kept = cluster_output(data(), st, dict(cfg, output_unclassified=True))
    assert kept["sample_names"][-1] == "Unclassified · B" and len(kept["particle_data"]) == 5
    assert list(kept["cluster_source"]["map"]["rows"]) == [0, 1, 2, 4]

@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_insights_compares_every_cluster_in_every_sample():
    from results.insights.engine import cluster_count, cluster_groups, cluster_pool
    node = _Node(cluster_output(data(), state(), {}))
    pool = cluster_pool(node)
    assert list(pool) == node.out["sample_names"]
    assert cluster_groups(node) == {n: n for n in pool}
    assert cluster_count(node) == 2


def test_insights_keeps_replicates_apart_inside_a_group():
    from results.insights.engine import cluster_groups, cluster_pool
    node = _Node(cluster_output(data(), state(labels=(0, 0, 0, 1)), {}))
    first = node.out["sample_names"][0]
    assert first.endswith(" · A")
    pool = cluster_pool(node)
    assert list(pool)[:2] == [f"{first} · A_1", f"{first} · A_2"]
    assert cluster_groups(node)[f"{first} · A_2"] == first
