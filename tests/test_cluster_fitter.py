"""The computing of the clustering, which runs without a window."""

import pickle
from types import SimpleNamespace

import numpy as np
import pytest
from matplotlib.figure import Figure

from core.model import ParticleTable
from results.cluster import eta
from results.cluster.evaluation_figure import fit_k_axis, summary_height
from results.cluster.fitter import Fitter
from results.cluster.look import mix
from results.cluster.names import write_cluster_names
from results.cluster.som import SelfOrganizingMap
from results.cluster.sweep.fit import make_host_som_runner

ELEMENTS = ["27Al", "56Fe", "197Au"]


@pytest.fixture
def fitter(monkeypatch):
    """Sixty particles of each of three kinds, from two samples."""
    monkeypatch.setattr(eta, "_save", lambda: None)
    rng = np.random.default_rng(0)
    particles = [{"elements": {kind: float(rng.lognormal(4, 0.1)), "56Fe": float(rng.lognormal(2, 0.1))},
                  "source_sample": "A" if i % 3 else "B"}
                 for kind in ("27Al", "197Au") for i in range(60)]
    particles += [{"elements": {"56Fe": float(rng.lognormal(5, 0.1))}, "source_sample": "A"}
                  for _ in range(60)]
    data = {"type": "multiple_sample_data", "particle_data": ParticleTable.from_dicts(particles),
            "sample_names": ["A", "B"], "selected_isotopes": [{"label": e} for e in ELEMENTS]}
    config = {"enabled_algorithms": ["K-Means"], "min_clusters": 2, "max_clusters": 4}
    return Fitter(SimpleNamespace(config=config, input_data=data))


def test_a_whole_clustering_without_a_window(fitter):
    fitter.matrix = fitter.prepare(fitter.elements())
    assert fitter.is_multi() and fitter.particle_count() == 180
    scores = fitter.evaluate(fitter.matrix)
    assert scores["K-Means"]["k_values"] == [2, 3, 4]
    assert fitter.pick_per_metric(scores)["Silhouette"] == 3
    labels = fitter.run_algo("K-Means", 3, fitter.matrix)
    described = fitter.describe({"K-Means": {"labels": labels}}, fitter.kept_elements)["K-Means"]
    assert sorted(d["particle_count"] for d in described.values()) == [60, 60, 60]
    write_cluster_names({"K-Means": described}, {"display_min_pct": 20.0})
    assert sorted(d["cluster_type_short"] for d in described.values()) == ["Al", "Au", "Fe"]


def test_changed_settings_prepare_the_data_again(fitter):
    fitter.matrix = fitter.prepare(ELEMENTS)
    fitter.recut_tree(fitter.matrix, 3, fitter.node.config)
    fitter.forget_data()
    assert fitter.matrix is None and fitter.tree is None and fitter.tree_key is None


def test_a_sweep_leaves_the_map_of_the_window(fitter):
    data = fitter.prepare(ELEMENTS)
    fitter.som, fitter.som_labels = "the map", "its labels"
    run = make_host_som_runner(fitter)
    assert len(run(3, data, {"som_rounds": 2})) == 180
    assert set(run.last_quality) == {"qe", "te"}
    assert (fitter.som, fitter.som_labels) == ("the map", "its labels")
    assert make_host_som_runner(None) is None


def test_a_saved_map_keeps_the_name_that_projects_know():
    """Projects of 1.15.0 hold this name, and 1.15.0 looks for it in new projects."""
    saved = pickle.dumps(SelfOrganizingMap.__new__(SelfOrganizingMap))
    assert b"results.cluster.dialog" in saved and b"_SOM" in saved
    assert type(pickle.loads(saved)) is SelfOrganizingMap


def _ticks(ax):
    ax.figure.canvas.draw()
    return [t.get_text() for t in ax.get_xticklabels()]


def test_a_much_larger_k_does_not_squeeze_the_tested_ones():
    ax = Figure().add_subplot()
    ax.plot(range(2, 10), range(8))
    ax.plot([24, 91], [1, 2], "o")
    fit_k_axis(ax, [*range(2, 10), 24, 91], range(2, 10))
    place = lambda k: ax.transAxes.inverted().transform(ax.transData.transform((k, 0)))[0]
    assert _ticks(ax)[-2:] == ["24", "91"] and "8" in _ticks(ax)
    assert 0 < place(2) < place(9) < place(24) < place(91) < 1
    assert place(9) - place(2) > 0.6
    assert ax.lines[1].get_xdata().tolist() == [24, 91]


@pytest.mark.parametrize("k_values, tested", [(range(2, 10), range(2, 10)), ([13], []), ([2, 9], [2])])
def test_the_axis_stays_even_without_a_larger_k(k_values, tested):
    ax = Figure().add_subplot()
    ax.plot(list(k_values), [0] * len(k_values), "o")
    fit_k_axis(ax, k_values, tested)
    assert ax.get_xscale() == "linear"


def test_small_parts_of_the_look():
    assert mix("#000000", "#ffffff", 0.5) == "#808080"
    assert summary_height(3) == 3.0 < summary_height(33) <= 4.6


def test_the_bars_show_what_the_cluster_is_made_of():
    """One particle with much Fe among a hundred of Cu does not turn a cluster of Cu into Fe."""
    from results.cluster.fitter import describe_clusters
    from results.cluster.overview_figure import build_sample_data_from_characterisation, draw_composition_strips

    amounts = {"63Cu": np.full(100, 100.0), "56Fe": np.r_[np.zeros(99), 500.0]}
    values = SimpleNamespace(count=100, column=amounts.get)
    described = describe_clusters(np.zeros(100, int), values, list(amounts), None, None)
    assert described[0]["element_stats"]["56Fe"]["mean"] == 500.0
    axes = Figure().add_subplot()
    draw_composition_strips(axes, described, list(amounts), {"display_min_pct": 0.1})
    assert sorted(bar.get_width() for bar in axes.patches) == pytest.approx([100 / 21, 2000 / 21])
    (row,) = build_sample_data_from_characterisation(described, list(amounts)).values()
    assert row["total_values"] == {"63Cu": [pytest.approx(100.0)], "56Fe": [pytest.approx(5.0)]}
