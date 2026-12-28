"""Figures read from a table the values that each particle holds."""

import random

import numpy as np
import pytest

from core.model import RAW_KEY, ParticleTable
from results import particle_reader as reader
from results.figures.correlation.node import CorrelationPlotNode
from results.figures.isotope_ratio.node import IsotopicRatioPlotNode
from results.figures.matrix.node import CorrelationMatrixNode
from results.figures.network.node import NetworkDiagramNode
from results.figures.base.values import table_of_values
from tests import one_by_one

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
    each = one_by_one.values(particles, field)
    wanted = LABELS[::-1] + ["99Xx"]
    for source in (particles, table):
        found = reader.isotope_values(source, field, wanted)
        assert found.count == len(particles) and found.labels == tuple(wanted)
        assert found.matrix().tolist() == [[v.get(e, 0) for e in wanted] for v in each]
        for label in wanted:
            assert found.held(label).tolist() == [v[label] for v in each if label in v]
        every = set().union(*each)
        assert reader.isotope_labels(source, field) == every
        assert set(reader.isotope_values(source, field, None).labels) == every
        assert set(reader.labels_in_order(source, field)) == every
        if field == "elements":
            assert reader.labels_in_order(source) == list(dict.fromkeys(e for v in each for e in v))
        assert reader.sum_per_particle(source, field).tolist() == pytest.approx(
            [sum(v.values()) for v in each])
        sets, which = reader.isotope_sets(source, field)
        assert [set(sets[i]) for i in which] == [set(v) for v in each]


@pytest.mark.parametrize("seed", range(10))
def test_names_and_samples(seed):
    """Sample names, single values and the split per sample agree."""
    particles = _particles(seed)
    table = ParticleTable.from_dicts(particles)
    shown = [p.get("source_sample", "?") for p in particles]
    assert reader.sample_names(table, "?") == (
        shown, [p.get("original_sample", s) for p, s in zip(particles, shown)])
    for name in ("start_time", "source_sample", "not_there"):
        assert reader.particle_values(table, name, -1) == [p.get(name, -1) for p in particles]
    split = {name: mine.to_dicts() for name, mine in reader.split_by_sample(table).items()}
    assert list(split) == list(dict.fromkeys(p.get("source_sample") for p in particles))
    assert split == {name: [p for p in particles if p.get("source_sample") == name]
                     for name in split}


def test_missing_field_and_no_particles():
    """A quantity nobody has reads as 0, and no particles give nothing."""
    particles = [{"elements": {"56Fe": 3}}]
    for source in (particles, ParticleTable.from_dicts(particles)):
        assert reader.isotope_values(source, "element_mass_fg", ["56Fe"]).matrix().tolist() == [[0]]
        assert reader.isotope_labels(source, "element_mass_fg") == set()
    for source in ([], ParticleTable.from_dicts([])):
        assert reader.isotope_labels(source) == set()
        assert table_of_values(source, "elements") is None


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
    (NetworkDiagramNode, "extract_plot_data"),
    (CorrelationMatrixNode, "extract_plot_data"),
])
def test_figures_accept_a_table_or_a_list(make, extract, kind):
    """Each figure gets data to show from either."""
    particles = [{**p, "elements": {e: abs(v) + 1 for e, v in p["elements"].items()
                                    if np.isfinite(v)}} for p in _particles(3, 300)]
    for source in (particles, ParticleTable.from_dicts(particles)):
        node = make()
        node.process_data({"type": kind, "sample_name": "A", "sample_names": ["A", "B", "C"],
                           "particle_data": source,
                           "selected_isotopes": [{"label": e} for e in LABELS]})
        assert getattr(node, extract)()


def test_a_quantity_that_is_not_one_number_per_isotope():
    """Reading it says so, instead of showing zeros."""
    table = ParticleTable.from_dicts([{"elements": {"56Fe": "a lot"}}])
    with pytest.raises(TypeError):
        reader.isotope_values(table, "elements", ["56Fe"])


def test_values_of_older_projects():
    """A number inside an array of one is that number, and None is no value."""
    table = ParticleTable.from_dicts([
        {"start_time": np.array([0.5]), "elements": {"56Fe": np.array([4.0]), "48Ti": None}},
        {"start_time": np.array([0.7]), "elements": None, "totals": {"t": None}}])
    assert table.to_dicts() == [{"start_time": 0.5, "elements": {"56Fe": 4.0}},
                                {"start_time": 0.7, "totals": {}}]
    assert table.scalar("start_time").tolist() == [0.5, 0.7]
