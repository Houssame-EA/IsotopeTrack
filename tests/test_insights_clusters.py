"""Insights searches the clusters of a Clustering node like samples."""

import numpy as np
import pytest

from results.cluster.node import ClusteringPlotNode
from results.insights.canvas_nodes import (
    cluster_count,
    cluster_pool,
    find_selector,
    numbered_selectors,
)
from results.insights.context import build_context, context_for_stream
from results.insights.panel.describe import describe_scope
from results.insights.scope import resolve_scope
from results.insights.search import (
    CLUSTER_SKIPPED,
    DETECTORS,
    InsightCategory,
    run_detector,
)
from results.insights.searches.clusters import analyse_clusters
from results.insights.suggestion import Suggestion


class Scene:
    def __init__(self, nodes):
        self.workflow_nodes = list(nodes)

    def selectedItems(self):
        return []


def clustered_node(number=2):
    particles = []
    for sample in ("S_1", "S_2", "S_3"):
        for i in range(40):
            elements = {"27Al": 5.0, "56Fe": 3.0} if i % 2 else {"63Cu": 4.0, "56Fe": 2.0}
            particles.append({"source_sample": "S", "original_sample": sample,
                              "elements": elements})
    particles.append({"source_sample": "S", "original_sample": "S_1", "elements": {"56Fe": 1.0}})
    node = ClusteringPlotNode()
    node.insights_number = number
    node.input_data = {"type": "multiple_sample_data", "sample_names": ["S"],
                       "particle_data": particles}
    rows = np.arange(len(particles) - 1)
    node.saved_cluster_state = {
        "final_results": {"K-Means": {"labels": np.array([i % 2 for i in rows])}},
        "optimal_algo": "K-Means", "particle_indices": rows,
        "particle_samples": np.array(["S"] * len(rows))}
    return node


def two_sample_node(number=2):
    particles = []
    for sample in ("A", "B"):
        for replicate in (1, 2):
            for i in range(30):
                elements = {"27Al": 5.0, "56Fe": 3.0} if i % 2 else {"63Cu": 4.0, "56Fe": 2.0}
                particles.append({"source_sample": sample, "original_sample": f"{sample}_{replicate}",
                                  "elements": elements})
    node = ClusteringPlotNode()
    node.insights_number = number
    node.input_data = {"type": "multiple_sample_data", "sample_names": ["A", "B"],
                       "particle_data": particles}
    rows = np.arange(len(particles))
    node.saved_cluster_state = {
        "final_results": {"K-Means": {"labels": np.array([i % 2 for i in rows])}},
        "optimal_algo": "K-Means", "particle_indices": rows,
        "particle_samples": np.array([p["source_sample"] for p in particles])}
    return node


def test_with_two_samples_each_cluster_is_split_by_sample_with_its_replicates():
    node = two_sample_node()
    scope = resolve_scope(Scene([node]), None, number=2)
    names = {g.name: g.members for g in scope.groups}
    assert list(names) == ["Cluster 1 (Fe + Cu) · A", "Cluster 1 (Fe + Cu) · B",
                           "Cluster 2 (Al + Fe) · A", "Cluster 2 (Al + Fe) · B"]
    assert names["Cluster 2 (Al + Fe) · B"] == ("Cluster 2 (Al + Fe) · B · B_1",
                                               "Cluster 2 (Al + Fe) · B · B_2")
    first, _second = describe_scope(scope)
    assert first.startswith("2 clusters and 120 particles from the Clustering node 2, split by "
                            "sample into 4 groups")
    assert cluster_count(node) == 2


def test_a_single_sample_node_gives_one_group_per_cluster_with_its_replicates():
    node = two_sample_node()
    node.input_data = dict(node.input_data, type="sample_data", sample_name="Summed: A, B")
    node.input_data.pop("sample_names")
    scope = resolve_scope(Scene([node]), None, number=2)
    names = {g.name: g.members for g in scope.groups}
    assert list(names) == ["Cluster 1 (Fe + Cu)", "Cluster 2 (Al + Fe)"]
    assert names["Cluster 1 (Fe + Cu)"] == tuple(f"Cluster 1 (Fe + Cu) · {r}"
                                                for r in ("A_1", "A_2", "B_1", "B_2"))


def test_the_clustering_node_is_numbered_and_listed():
    node = clustered_node()
    assert numbered_selectors(Scene([node])) == [node]
    assert find_selector(Scene([node]), 2) is node


def test_each_cluster_is_a_group_of_its_real_samples():
    node = clustered_node()
    scope = resolve_scope(Scene([node]), None, number=2)
    assert scope.clusters and scope.origin == "node"
    names = {g.name: g.members for g in scope.groups}
    assert set(names) == {"Cluster 1 (Fe + Cu)", "Cluster 2 (Al + Fe)", "Unclassified"}
    assert names["Cluster 2 (Al + Fe)"] == tuple(f"Cluster 2 (Al + Fe) · S_{i}" for i in (1, 2, 3))
    assert scope.total_particles == 121
    again = resolve_scope(Scene([node]), None, number=2)
    assert again.key == scope.key


def test_the_context_reads_the_clusters():
    node = clustered_node()
    ctx = build_context(Scene([node]), None, resolve_scope(Scene([node]), None, number=2))
    assert ctx.n == 121
    assert set(ctx.sample_names) == set(cluster_pool(node))


def test_the_scope_is_described_as_clusters():
    scope = resolve_scope(Scene([clustered_node()]), None, number=2)
    first, second = describe_scope(scope)
    assert first.startswith("2 clusters and 121 particles from the Clustering node 2")
    assert "not tested" in second


def test_before_any_clustering_there_is_nothing_to_search():
    node = clustered_node()
    node.saved_cluster_state = None
    scope = resolve_scope(Scene([node]), None, number=2)
    assert scope.clusters and not scope.sample_names


def test_data_quality_particle_types_and_composition_tests_are_not_run_on_clusters():
    node = clustered_node()
    ctx = build_context(Scene([node]), None, resolve_scope(Scene([node]), None, number=2))
    called = []

    def run(_ctx, _progress=None):
        called.append(True)
        return []

    for key in CLUSTER_SKIPPED:
        a = DETECTORS[key]
        fake = InsightCategory(a.key, a.label, a.icon, run, a.kind, a.node_types)
        assert run_detector(ctx, fake) == []
    assert not called
    kept = DETECTORS["correlation"]
    run_detector(ctx, InsightCategory(kept.key, kept.label, kept.icon, run, kept.kind,
                                      kept.node_types))
    assert called
    assert {"quality", "time", "types"} <= CLUSTER_SKIPPED


def cluster_table():
    from results.figure_builder.core.expressions import ParticleTable
    rng = np.random.default_rng(4)
    particles = []
    for c, (fe, ni) in enumerate(((50, 5), (20, 20), (5, 60))):
        for rep in (1, 2, 3):
            for _ in range(30):
                particles.append({"source_sample": f"Cluster {c + 1}", "original_sample": f"S_{rep}",
                                  "elements": {"56Fe": float(rng.lognormal(np.log(fe), .3)),
                                               "60Ni": float(rng.lognormal(np.log(ni), .3))}})
    particles.append({"source_sample": "Unclassified", "original_sample": "S_1",
                      "elements": {"56Fe": 3.0}})
    names = ["Cluster 1", "Cluster 2", "Cluster 3", "Unclassified"]
    return ParticleTable.from_input({"type": "multiple_sample_data", "sample_names": names,
                                     "particle_data": particles}, "Counts")


def explained(held_in):
    from results.insights.figures.build import figure_for
    from results.insights.figures.context import context_from
    table = cluster_table()
    ctx = context_from([], ["56Fe", "60Ni"], {}, multi_sample=True, groups=4, table=table)
    ctx.clusters = True
    ctx.focus = held_in
    s = Suggestion(title="56Fe/60Ni", reasoning="", category="stoichiometry", confidence=0.9,
                   node_type="figure_builder", config={}, elements=("56Fe", "60Ni"),
                   explain_key="stoichiometry")
    spec = figure_for(s, ctx)
    return [p for p in spec["panels"] if p["kind"] != "text"]


def test_a_finding_ends_with_one_box_per_cluster_of_its_measure():
    *_story, compare = explained(["Cluster 3"])
    assert compare["kind"] == "box" and compare["group_by"] == "sample"
    assert compare["value"] == "56Fe / 60Ni" and "Unclassified" in compare["hidden_groups"]
    assert "sample ==" not in (compare.get("filter") or "")


def test_a_finding_in_every_cluster_compares_them_all_and_ends_with_the_boxes():
    panels = explained([])
    assert any(p["kind"] == "box" and p.get("value") == "56Fe / 60Ni"
               and p.get("group_by") == "sample" for p in panels)
    assert not any('"Unclassified"' in (p.get("filter") or "") for p in panels)


def test_the_legend_of_a_one_cluster_finding_quotes_that_cluster_only():
    from results.insights.figures.build import figure_for
    from results.insights.figures.context import context_from
    table = cluster_table()
    ctx = context_from([], ["56Fe", "60Ni"], {}, multi_sample=True, groups=4, table=table)
    ctx.clusters, ctx.focus = True, ["Cluster 3"]
    s = Suggestion(title="56Fe/60Ni", reasoning="", category="stoichiometry", confidence=0.9,
                   node_type="figure_builder", config={}, elements=("56Fe", "60Ni"),
                   explain_key="stoichiometry")
    text = next(p["text"] for p in figure_for(s, ctx)["panels"] if p["kind"] == "text")
    assert "over 90 particles" in text and "over 270" not in text
    assert ctx.table is table


def test_differences_between_clusters_are_described_not_checked():
    from results.insights.figures.build import figure_for
    from results.insights.figures.context import context_from
    table = cluster_table()
    ctx = context_from([], ["56Fe", "60Ni"], {}, multi_sample=True, groups=4, table=table)
    ctx.clusters, ctx.focus = True, ["Cluster 3"]
    s = Suggestion(title="56Fe/60Ni", reasoning="", category="stoichiometry", confidence=0.9,
                   node_type="figure_builder", config={}, elements=("56Fe", "60Ni"),
                   explain_key="stoichiometry")
    text = next(p["text"] for p in figure_for(s, ctx)["panels"] if p["kind"] == "text")
    assert "Between groups, median" in text
    assert "differs between groups" not in text


def test_every_cluster_is_drawn_in_the_same_panels():
    panels = explained(["Cluster 3"])
    coloured = [p for p in panels if p.get("group_by") == "sample"]
    assert len(coloured) >= len(panels) - 1
    assert all("Unclassified" in p.get("hidden_groups", []) for p in coloured)
    assert not any('sample == "Cluster' in (p.get("filter") or "") for p in coloured)


def clustered_with(reduction, algorithm="K-Means", tree=False):
    node = clustered_node()
    st = node.saved_cluster_state
    rows = st["particle_indices"]
    st["final_results"] = {algorithm: {"labels": st["final_results"]["K-Means"]["labels"]}}
    st["optimal_algo"] = algorithm
    st["data_matrix"] = np.zeros((len(rows), 3))
    st["reduction"] = reduction
    st["tree"] = {"merges": [[0, 1, 1.0, 2]], "n_leaves": 2, "leaf_labels": [0, 1],
                  "linkage": "ward"} if tree else None
    return node


def card_for(node):
    ctx = build_context(Scene([node]), None, resolve_scope(Scene([node]), None, number=2))
    found = analyse_clusters(ctx)
    return found[0] if found else None


def test_the_clusters_card_says_how_they_were_made():
    pca = {"method": "PCA", "variance": [0.48, 0.19], "loadings": None, "features": None,
           "components": 2, "inputs": 3}
    s = card_for(clustered_with(pca))
    assert s.title == "How the clusters were made: K-Means on PCA"
    assert "2 clusters from 120 particles" in s.reasoning
    assert "keeping 2 of 3 components (PC1 48%, PC2 19%)" in s.reasoning
    assert "same as without PCA" not in s.reasoning
    assert s.config["panels"][0]["kind"] == "pca"


def test_a_pca_keeping_every_component_is_flagged():
    pca = {"method": "PCA", "variance": [0.5, 0.3, 0.2], "loadings": None, "features": None,
           "components": 3, "inputs": 3}
    assert "same as without PCA" in card_for(clustered_with(pca)).reasoning


def test_without_a_reduction_there_is_no_map_and_nothing_is_projected():
    s = card_for(clustered_with(None))
    assert "no map of its own" in s.reasoning
    assert s.config["panels"][0]["kind"] == "bar"


def test_the_clusters_card_figure_draws_the_node_map_and_tree():
    from results.insights.figures.build import figure_for
    from results.insights.figures.context import context_from
    pca = {"method": "PCA", "variance": [0.5, 0.3], "loadings": None, "features": None,
           "components": 2, "inputs": 3}
    s = card_for(clustered_with(pca, algorithm="Hierarchical", tree=True))
    ctx = context_from([], [], {}, multi_sample=True, groups=3, table=cluster_table())
    ctx.clusters = True
    kinds = [p["kind"] for p in figure_for(s, ctx)["panels"]]
    assert kinds[:4] == ["pca", "cluster_tree", "composition", "bar"]


def test_no_clusters_card_outside_a_clustering_node():
    ctx = context_for_stream({"particle_data": [{"source_sample": "S",
                                                 "elements": {"56Fe": float(i + 1)}}
                                                for i in range(10)]})
    assert analyse_clusters(ctx) == []


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
