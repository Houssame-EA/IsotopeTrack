"""What the Clustering node sends on: clusters as samples, left-out particles as Unclassified."""

import numpy as np
import pytest

from results.cluster.output import UNCLASSIFIED, cluster_output, matches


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
    names = [p["source_sample"] for p in out["particle_data"]]
    assert names == ["Cluster 1 (Al, Fe)", "Cluster 2 (Fe, Cu)", "Cluster 1 (Al, Fe)",
                     UNCLASSIFIED, "Cluster 2 (Fe, Cu)"]
    assert out["sample_names"] == ["Cluster 1 (Al, Fe)", "Cluster 2 (Fe, Cu)", UNCLASSIFIED]
    assert [p["original_sample"] for p in out["particle_data"]] == ["A_1", "A_2", "B", "B", "B"]
    assert [p["cluster_sample"] for p in out["particle_data"]] == ["A", "A", "B", "B", "B"]
    assert out["concentration_meta"] == {}
    assert out["cluster_source"]["algorithm"] == "K-Means"
    assert source["particle_data"][0]["source_sample"] == "A"
    assert "cluster" not in source["particle_data"][0]


def test_names_by_number_and_another_algorithm_with_noise():
    out = cluster_output(data(), state(), {"output_algorithm": "Hierarchical",
                                           "output_names": "number"})
    names = [p["source_sample"] for p in out["particle_data"]]
    assert names == ["Cluster 1", "Cluster 1", "Cluster 1", UNCLASSIFIED, UNCLASSIFIED]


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
    assert sink.got and sink.got[-1]["sample_names"][0] == "Cluster 1 (Al, Fe)"
    node.input_data = dict(data(), particle_data=data()["particle_data"][:2])
    item._push_downstream()
    assert cleared == [sink]


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
