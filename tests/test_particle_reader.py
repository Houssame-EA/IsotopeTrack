"""Figures get the same values whether particles are dictionaries or a table."""

import random

import numpy as np
import pytest

from core.model import ParticleTable
from results import particle_reader as reader
from results.results_correlation import CorrelationPlotNode
from results.results_isotope import IsotopicRatioPlotNode
from results.results_matrix import CorrelationMatrixNode
from results.results_network import NetworkDiagramNode
from results.shared_plot_utils import build_element_matrix
from tools.particle_classifier_relabel import RAW_KEY

LABELS = ["56Fe", "57Fe", "63Cu", "60Ni", "48Ti", "208Pb"]
FIELDS = ["elements", "element_mass_fg"]


def _particles(seed, count=60):
    """Particles with missing keys, zeros, negative and unusual values."""
    r = random.Random(seed)
    out = []
    for _ in range(count):
        held = r.sample(LABELS, r.randint(0, 4))
        p = {f: {e: r.choice([0, -2.5, 7, float("inf"), r.random(), r.random() * 90])
                 for e in held if r.random() < 0.9}
             for f in FIELDS if f == "elements" or r.random() < 0.95}
        if r.random() < 0.95:
            p["source_sample"] = r.choice("AB")
        if r.random() < 0.5:
            p["original_sample"] = r.choice(["A1", "A2"])
        p["start_time"] = r.random()
        out.append(p)
    return out


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("seed", range(10))
def test_isotope_values(seed, field):
    """Columns, held values and labels agree, also for an unknown isotope."""
    particles = _particles(seed)
    table = ParticleTable.from_dicts(particles)
    wanted = LABELS[::-1] + ["99Xx"]
    a = reader.isotope_values(particles, field, wanted)
    b = reader.isotope_values(table, field, wanted)
    assert a.count == b.count and a.labels == b.labels
    assert np.array_equal(a.matrix(), b.matrix())
    every = reader.isotope_values(particles, field, None)
    assert set(every.labels) == reader.isotope_labels(particles, field)
    order = sorted(every.labels)
    assert np.array_equal(every.matrix(order), reader.isotope_values(table, field, order).matrix())
    for label in wanted:
        assert a.held(label).tolist() == b.held(label).tolist()
    assert reader.isotope_labels(particles, field) == reader.isotope_labels(table, field)


@pytest.mark.parametrize("seed", range(10))
def test_names_and_samples(seed):
    """Sample names, single values and the split per sample agree."""
    particles = _particles(seed)
    table = ParticleTable.from_dicts(particles)
    assert reader.sample_names(table, "?") == reader.sample_names(particles, "?")
    for name in ("start_time", "source_sample", "not_there"):
        assert reader.particle_values(table, name, -1) == [p.get(name, -1) for p in particles]
    a, b = reader.split_by_sample(particles), reader.split_by_sample(table)
    assert list(a) == list(b)
    assert all(b[name].to_dicts() == a[name] for name in a)


def test_missing_field_and_no_particles():
    """A quantity nobody has reads as 0, and no particles give nothing."""
    particles = [{"elements": {"56Fe": 3}}]
    for source in (particles, ParticleTable.from_dicts(particles)):
        assert reader.isotope_values(source, "element_mass_fg", ["56Fe"]).matrix().tolist() == [[0]]
        assert reader.isotope_labels(source, "element_mass_fg") == set()
    for source in ([], ParticleTable.from_dicts([])):
        assert reader.isotope_labels(source) == set()
        assert build_element_matrix(source, "elements") is None


def test_real_isotopes_behind_a_classifier():
    """``raw`` reads the isotopes the classifier replaced by a group."""
    particles = [{"elements": {"Group": 5}, RAW_KEY: {"elements": {"56Fe": 3, "63Cu": 2}}}]
    for source in (particles, ParticleTable.from_dicts(particles)):
        assert reader.isotope_labels(source) == {"Group"}
        assert reader.isotope_labels(source, raw=True) == {"56Fe", "63Cu"}
        values = reader.isotope_values(source, "elements", ["56Fe", "63Cu"], raw=True)
        assert values.matrix().tolist() == [[3, 2]]


@pytest.mark.filterwarnings("ignore")
@pytest.mark.parametrize("kind", ["sample_data", "multiple_sample_data"])
@pytest.mark.parametrize("make, extract", [
    (CorrelationPlotNode, "extract_plot_data"),
    (IsotopicRatioPlotNode, "extract_plot_data"),
    (NetworkDiagramNode, "extract_network_data"),
    (CorrelationMatrixNode, "extract_matrix_data"),
])
def test_figures_accept_a_table(make, extract, kind):
    """Each converted figure gives the same data from a table as from dictionaries."""
    particles = [{**p, "elements": {e: abs(v) + 1 for e, v in p["elements"].items()
                                    if np.isfinite(v)}} for p in _particles(3, 300)]
    results = []
    for source in (particles, ParticleTable.from_dicts(particles)):
        node = make()
        node.input_data = {"type": kind, "sample_name": "A", "sample_names": ["A", "B", "C"],
                           "particle_data": source,
                           "selected_isotopes": [{"label": e} for e in LABELS]}
        results.append(getattr(node, extract)())
    assert results[0]
    _assert_same(*results)


def _assert_same(a, b):
    assert type(a) is type(b)
    if isinstance(a, dict):
        assert list(a) == list(b)
        for key in a:
            _assert_same(a[key], b[key])
    elif hasattr(a, "columns"):
        assert a.equals(b)
    elif isinstance(a, np.ndarray):
        assert np.array_equal(a, b, equal_nan=True)
    else:
        assert a == b
