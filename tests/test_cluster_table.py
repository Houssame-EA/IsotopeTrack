"""Clustering gives the same answer whether particles are dictionaries or a table."""

from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core.model import ParticleTable
from results import particle_reader as reader
from results.cluster import dialog as D
from results.cluster.live import build_view
from results.cluster.output import UNCLASSIFIED, cluster_output
from results.cluster.tools import Preprocessor
from utils.unit import ExportUnits, convert_particle, convert_table

ELEMENTS = ["27Al", "48Ti", "56Fe", "63Cu"]


def _particles(count=300, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(count):
        mine = rng.choice([*ELEMENTS, "208Pb"], rng.integers(0, 5), replace=False).tolist()
        p = {key: dict(zip(mine, rng.lognormal(2, 1, len(mine)).tolist()))
             for key in set(D.DATA_KEY_MAP.values())}
        p["source_sample"] = "AB"[i % 2]
        if i % 3:
            p["original_sample"] = f"{'AB'[i % 2]}_{i % 3}"
        p["totals"] = {"total_element_mass_fg": float(i)}
        out.append(p)
    return out


def _inputs(particles):
    for source in (particles, ParticleTable.from_dicts(particles)):
        yield {"type": "multiple_sample_data", "sample_names": ["B", "A"],
               "particle_data": source,
               "selected_isotopes": [{"label": e} for e in ELEMENTS]}


@pytest.mark.parametrize("data_type", ["Counts", "Element Mass (fg)", "Particle Mole %"])
def test_same_matrix_everywhere(data_type):
    """② Cluster, the live view and the sweep read the same values from a table."""
    config = {"data_type_display": data_type, "min_particle_type_count": 3}
    seen = []
    for data in _inputs(_particles()):
        host = SimpleNamespace(node=SimpleNamespace(config=config, input_data=data))
        scaled, samples, kept, raw, _ = D.ClusteringDisplayDialog._scaled_matrix(host, ELEMENTS)
        view = build_view(data, config, ELEMENTS)
        sweep = Preprocessor(data["particle_data"], ELEMENTS, min_type_count=3)
        seen.append([scaled, samples, kept, raw, view["raw"], view["samples"],
                     view["kept_index"], sweep.keep_mask, sweep.raw_matrix(data_type)])
    assert len(seen[0][0])
    for a, b in zip(*seen):
        assert np.array_equal(a, b)


@pytest.mark.parametrize("names", ["composition", "number"])
@pytest.mark.parametrize("unclassified", [True, False])
def test_same_clusters_sent_on(names, unclassified):
    """The particles sent on keep how they are stored, with the same cluster names."""
    particles = _particles()
    rows = np.arange(0, 300, 2)
    labels = np.random.default_rng(1).integers(-1, 4, len(rows))
    state = {"final_results": {"K-Means": {"labels": labels}}, "particle_indices": rows,
             "particle_samples": np.array([particles[i]["source_sample"] for i in rows])}
    config = {"output_names": names, "output_unclassified": unclassified}
    from_dicts, from_table = (cluster_output(data, state, config) for data in _inputs(particles))
    sent = from_table.pop("particle_data")
    assert isinstance(sent, ParticleTable)
    assert sent.to_dicts() == from_dicts.pop("particle_data")
    assert from_table == from_dicts
    assert (UNCLASSIFIED in from_dicts["cluster_source"]["names"]) == unclassified
    assert "cluster" not in particles[0]


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_window(monkeypatch, qapp):
    """Opens clustering windows, and closes them after the test."""
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(D.QMessageBox, name, lambda *a, **k: None)
    monkeypatch.setattr(D.eta, "_save", lambda: None)
    opened = []

    def make(data):
        node = D.ClusteringPlotNode(None)
        node.config.update(enabled_algorithms=["K-Means", "Hierarchical"], dim_reduction="None")
        node.process_data(data)
        opened.append(D.ClusteringDisplayDialog(node, None))
        return opened[-1]

    yield make
    import gc

    import shiboken6
    for window in opened:
        window._bar_timer.stop()
        window.close()
        shiboken6.delete(window)
    gc.collect()


def test_the_cluster_button_gives_the_same_clusters(make_window, qapp):
    """A whole run in the window: labels, cluster descriptions and what is sent on."""
    results = []
    for data in _inputs(_particles(600)):
        window = make_window(data)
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
    """A table changes unit like dictionaries do, also with values that are not plain numbers."""
    units = ExportUnits(mass_unit="ag", moles_unit="amol")
    for particles in (_particles(40), [{"element_mass_fg": {"56Fe": 2.0}, "totals": None},
                                       {"element_mass_fg": {"56Fe": None}}]):
        table = ParticleTable.from_dicts(particles)
        assert convert_table(table, units).to_dicts() == [
            convert_particle(p, units) for p in particles]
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
