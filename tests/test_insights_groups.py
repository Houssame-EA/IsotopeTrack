"""Pages about the groups of a Clustering node, in Insights and in the Figure Builder."""
from __future__ import annotations

import numpy as np
import pytest

from results.insights.context import build_context
from results.insights.figures.build import figure_for
from results.insights.figures.context import FigureContext
from results.insights.panel.describe import node_units
from results.insights.scope import resolve_scope
from results.insights.search import DETECTORS, run_detector
from results.insights.stories import groups_in, page_about
from tests.figure_checks import render_problems
from tests.test_insights_clusters import Scene

KINDS = ({"120Sn": 80.0, "209Bi": 40.0}, {"56Fe": 200.0}, {"56Fe": 150.0, "27Al": 90.0})


@pytest.fixture(scope="module", autouse=True)
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def node(samples=("A", "B", "C"), runs=2, most="B", tree=True):
    """A Clustering node with three groups; *most* has many more particles with tin and bismuth."""
    from results.cluster.node import ClusteringPlotNode
    rng, particles, labels = np.random.default_rng(1), [], []
    for sample in samples:
        weights = (0.6, 0.2, 0.2) if sample == most else (0.1, 0.5, 0.4)
        for run in range(1, runs + 1):
            for kind in rng.choice(3, 120, p=weights):
                size = rng.lognormal(0, 0.6)
                counts = {name: float(value * size * rng.lognormal(0, 0.1)) for name, value in KINDS[kind].items()}
                particles.append({"source_sample": sample, "original_sample": f"{sample}_{run}", "elements": counts,
                                  "element_mass_fg": {name: value / 100 for name, value in counts.items()}})
                labels.append(int(kind))
    particles.append({"source_sample": samples[0], "original_sample": f"{samples[0]}_1", "elements": {"56Fe": 1.0}})
    made = ClusteringPlotNode()
    made.insights_number = 2
    made.input_data = {"type": "multiple_sample_data", "sample_names": list(samples), "particle_data": particles}
    made.saved_cluster_state = {
        "final_results": {"Hierarchical": {"labels": np.array(labels)}}, "optimal_algo": "Hierarchical",
        "particle_indices": np.arange(len(labels)), "particle_samples": np.array([p["source_sample"] for p in particles[:-1]]),
        "tree": {"merges": [[0, 1, 1.0, 2], [2, 3, 2.0, 3]], "n_leaves": 3, "leaf_labels": [0, 1, 2], "linkage": "ward"} if tree else None}
    return made


def searched(made):
    scope = resolve_scope(Scene([made]), None, number=2)
    ctx = build_context(Scene([made]), None, scope)
    return scope, ctx


def table_of(made):
    from results.figure_builder.core.expressions import ParticleTable
    return ParticleTable.from_input(made.get_output_data(), "Counts")


def test_the_sample_with_more_of_a_group_is_named():
    made = node()
    _scope, ctx = searched(made)
    first, *stories = run_detector(ctx, DETECTORS["clusters"])
    assert first.title == "There are 3 groups of particles"
    tin = next(s for s in stories if "Sn" in s.facts["group"])
    assert tin.title.startswith("B has more") and "in the other samples" in tin.reasoning
    assert "rise together in them" in tin.reasoning


def test_figures_draw_on_what_the_node_sends():
    made = node()
    scope, ctx = searched(made)
    figure = FigureContext({"counts", "mass"}, table=table_of(made), clusters=True)
    for card in run_detector(ctx, DETECTORS["clusters"]):
        spec = figure_for(card, figure)
        assert spec["panels"][0]["kind"] == "cluster_tree"
        assert render_problems(spec, figure.table) == [] and card.title in spec["panels"][-1]["text"]
    assert len(node_units(scope)) >= 3


@pytest.mark.parametrize("samples, runs", [(("A",), 1), (("A",), 3), (("A", "B", "C", "D"), 1)])
def test_any_input(samples, runs):
    made = node(samples, runs, tree=False)
    table = table_of(made)
    names = groups_in(table)
    assert len(names) == 3 and "Unclassified" not in names
    for name in (None, *names):
        spec = page_about(table, name)
        assert render_problems(spec, table) == []
        assert not any(p["kind"] in ("cluster_tree", "pca") for p in spec["panels"])


def test_other_findings_speak_of_groups():
    made = node()
    _scope, ctx = searched(made)
    found = run_detector(ctx, DETECTORS["correlation"])
    figure = FigureContext({"counts", "mass"}, table=table_of(made), clusters=True)
    assert found and not any("sample" in s.title + s.reasoning for s in found)
    for card in found:
        spec = figure_for(card, figure)
        assert spec["panels"][1]["group_by"] == "cluster" and "Unclassified" in spec["panels"][1]["hidden_groups"]
        assert render_problems(spec, figure.table) == []


def test_no_pages_without_a_clustering_node():
    from results.figure_builder.core.expressions import ParticleTable
    table = ParticleTable.from_input({"type": "sample_data", "sample_name": "S", "particle_data": [{"elements": {"56Fe": 1.0}}]}, "Counts")
    assert groups_in(table) == [] and groups_in(None) == []


def test_the_menu_of_the_figure_builder():
    from PySide6.QtTest import QTest

    from results.figure_builder.node import FigureBuilderNode
    from results.figure_builder.ui.window.main import FigureBuilderDialog
    made = FigureBuilderNode(None)
    made.process_data(node().get_output_data())
    window = FigureBuilderDialog(made, None)
    window._fill_stories_menu()
    names = [action.text() for action in window._stories_menu.actions() if action.text()]
    assert names[0] == "All groups" and len(names) == 4
    before = len(window.spec["panels"])
    QTest.qWait(400)
    window.tell_story(next(name for name in names if "Sn" in name))
    assert len(window.spec["panels"]) == 6 and window.spec["panels"][-1]["kind"] == "text"
    QTest.qWait(400)
    window.undo()
    assert len(window.spec["panels"]) == before
    window.close()
