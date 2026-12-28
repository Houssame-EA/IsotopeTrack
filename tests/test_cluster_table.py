"""Clustering reads its values from a table, and sends one on."""

from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.model import ParticleTable
from results import particle_reader as reader
from results.cluster import eta
from results.cluster.fitter import Fitter
from results.cluster.live import build_view
from results.cluster.node import ClusteringPlotNode
from results.cluster.options import DATA_KEY_MAP
from results.cluster.output import UNCLASSIFIED, cluster_output
from results.cluster.sweep.fit import Preprocessor
from results.cluster.window.main import ClusteringDisplayDialog
from tests import one_by_one
from utils.unit import ExportUnits, convert_table

ELEMENTS = ["27Al", "48Ti", "56Fe", "63Cu"]


def _particles(count=300, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(count):
        mine = rng.choice([*ELEMENTS, "208Pb"], rng.integers(0, 5), replace=False).tolist()
        p = {key: dict(zip(mine, rng.lognormal(2, 1, len(mine)).tolist()))
             for key in set(DATA_KEY_MAP.values())}
        p["source_sample"] = "AB"[i % 2]
        if i % 3:
            p["original_sample"] = f"{'AB'[i % 2]}_{i % 3}"
        p["totals"] = {"total_element_mass_fg": float(i)}
        out.append(p)
    return out


def _input(particles):
    return {"type": "multiple_sample_data", "sample_names": ["B", "A"],
            "particle_data": ParticleTable.from_dicts(particles),
            "selected_isotopes": [{"label": e} for e in ELEMENTS]}


@pytest.mark.parametrize("data_type", ["Counts", "Element Mass (fg)", "Particle Mole %"])
def test_same_matrix_everywhere(data_type):
    """② Cluster, the live view and the sweep read the values the particles hold."""
    config = {"data_type_display": data_type, "min_particle_type_count": 3}
    particles = _particles()
    data = _input(particles)
    host = Fitter(SimpleNamespace(config=config, input_data=data))
    _, samples, kept, raw, _ = host.scaled_matrix(ELEMENTS)
    view = build_view(data, config, ELEMENTS)
    sweep = Preprocessor(data["particle_data"], ELEMENTS, min_type_count=3)
    held = one_by_one.values(particles, DATA_KEY_MAP[data_type])
    expected = np.array([[held[i].get(e, 0) for e in ELEMENTS] for i in kept])
    if data_type.endswith("%"):
        expected *= 100 / expected.sum(axis=1, keepdims=True)
    assert len(expected) > 50
    for found in (raw, view["raw"], sweep.raw_matrix(data_type)):
        assert np.allclose(found, expected, rtol=1e-12)
    assert list(view["kept_index"]) == list(kept) == np.flatnonzero(sweep.keep_mask).tolist()
    assert list(samples) == list(view["samples"]) == [particles[i]["source_sample"] for i in kept]


@pytest.mark.parametrize("names", ["composition", "number"])
@pytest.mark.parametrize("unclassified", [True, False])
def test_clusters_sent_on(names, unclassified):
    """The particles sent on are the ones clustered, each with the name of its cluster."""
    particles = _particles()
    rows = np.arange(0, 300, 2)
    labels = np.random.default_rng(1).integers(-1, 4, len(rows))
    state = {"final_results": {"K-Means": {"labels": labels}}, "particle_indices": rows,
             "particle_samples": np.array([particles[i]["source_sample"] for i in rows])}
    out = cluster_output(_input(particles), state,
                         {"output_names": names, "output_unclassified": unclassified})
    sent, shown = out["particle_data"].to_dicts(), out["cluster_source"]["names"]
    assert (UNCLASSIFIED in shown) == unclassified
    of = dict(zip(rows.tolist(), labels.tolist()))
    wanted = [i for i in range(300) if unclassified or of.get(i, -1) >= 0]
    assert [p["elements"] for p in sent] == [particles[i]["elements"] for i in wanted]
    named = {}
    for i, p in zip(wanted, sent):
        named.setdefault(of.get(i, -1), set()).add(p["cluster"])
    assert all(len(found) == 1 for found in named.values())
    assert {name for found in named.values() for name in found} == set(shown)


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_window(monkeypatch, qapp):
    """Opens clustering windows, and closes them after the test."""
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **k: None)
    monkeypatch.setattr(eta, "_save", lambda: None)
    opened = []

    def make(data):
        node = ClusteringPlotNode(None)
        node.config.update(enabled_algorithms=["K-Means", "Hierarchical"], dim_reduction="None")
        node.process_data(data)
        opened.append(ClusteringDisplayDialog(node, None))
        return opened[-1]

    yield make
    import gc

    import shiboken6
    for window in opened:
        window._bar_timer.stop()
        window.close()
        shiboken6.delete(window)
    gc.collect()


def test_the_cluster_button_twice_gives_the_same_clusters(make_window, qapp):
    """A whole run in the window: labels, cluster descriptions and what is sent on."""
    results = []
    for _ in range(2):
        window = make_window(_input(_particles(600)))
        window.k_combo.setCurrentText("4")
        window._run_clustering()
        for _ in range(400):
            qapp.processEvents()
            if window._cluster_worker is None or window._cluster_worker.isFinished():
                break
            window._cluster_worker.wait(25)
        for _ in range(20):
            qapp.processEvents()
        out = window.node.get_output_data()
        results.append(({a: r["labels"].tolist() for a, r in window.final_results.items()},
                        window.characterisation, out["sample_names"], out["cluster_source"]["groups"]))
    assert set(results[0][0]) == {"K-Means", "Hierarchical"}
    assert repr(results[0]) == repr(results[1])


def test_units_of_a_table():
    """Masses and moles change unit, and the first table stays as it was."""
    units = ExportUnits(mass_unit="ag", moles_unit="amol")
    particles = _particles(40)
    table = ParticleTable.from_dicts(particles)
    assert convert_table(table, units).to_dicts() == [
        one_by_one.in_units(p, units) for p in particles]
    assert table.to_dicts() == particles


def test_adding_values_to_a_table():
    """New keys are added, old ones replaced, and the original stays as it was."""
    table = ParticleTable.from_dicts([{"start_time": 1.0, "a": "x"}, {"start_time": 2.0}])
    new = reader.with_values(table, {"start_time": ["p", "q"], "b": [None, 3]})
    assert new.to_dicts() == [{"start_time": "p", "a": "x", "b": None},
                              {"start_time": "q", "b": 3}]
    assert table.to_dicts() == [{"start_time": 1.0, "a": "x"}, {"start_time": 2.0}]
    with pytest.raises(ValueError):
        table.with_values({"b": [1]})
