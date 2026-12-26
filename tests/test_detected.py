"""Values above 0 are counted, grouped and summed the same from dictionaries and from a table."""

import random

import numpy as np
import pytest

from core.model import ParticleTable
from results.detected import detected
from results.figures.bar_chart.node import ElementBarChartPlotNode
from results.figures.histogram.node import HistogramPlotNode
from results.figures.box_plot.node import BoxPlotNode
from results.figures.heatmap.node import HeatmapPlotNode
from results.figures.composition.node import ElementCompositionPlotNode
from results.figures.pie_chart.node import PieChartPlotNode

LABELS = ["56Fe", "57Fe", "63Cu", "60Ni", "48Ti"]
GROUPS = {"56Fe": "Iron", "57Fe": "Iron"}


def _particles(seed, count=80):
    r = random.Random(seed)
    odd = [0, -2.5, 7, float("nan"), float("inf")]
    return [{"elements": {e: r.choice(odd + [r.random() * 90] * 8)
                          for e in r.sample(LABELS, r.randint(0, 4))},
             "source_sample": r.choice("AB")} for _ in range(count)]


def _both(particles):
    return [detected(particles, "elements"),
            detected(ParticleTable.from_dicts(particles), "elements")]


@pytest.mark.parametrize("seed", range(10))
def test_values_and_counts(seed):
    """Each isotope lists its values above 0, in the order isotopes are first met."""
    particles = _particles(seed)
    expected = {}
    for p in particles:
        for label, v in p["elements"].items():
            if v > 0:
                expected.setdefault(label, []).append(v)
    for found in _both(particles):
        assert list(found.by_isotope().items()) == list(expected.items())
        assert found.particles_per_isotope() == {k: len(v) for k, v in expected.items()}
        assert found.count == len(particles)


@pytest.mark.parametrize("seed", range(10))
def test_groups_are_added_up_per_particle(seed):
    """A particle with both iron isotopes gives one value for the group."""
    particles = _particles(seed)
    expected = {}
    for p in particles:
        sums = {}
        for label, v in p["elements"].items():
            if v > 0:
                if label in GROUPS:
                    sums[GROUPS[label]] = sums.get(GROUPS[label], 0.0) + v
                else:
                    expected.setdefault(label, []).append(v)
        for name, total in sums.items():
            expected.setdefault(name, []).append(total)
    for found in _both(particles):
        assert list(found.grouped(GROUPS).items()) == list(expected.items())


@pytest.mark.parametrize("seed", range(10))
def test_combinations(seed):
    """Particles are grouped by exactly the isotopes they hold."""
    particles = _particles(seed)
    expected = {}
    for p in particles:
        held = {k: v for k, v in p["elements"].items() if v > 0}
        if held:
            entry = expected.setdefault(frozenset(held), [0, {}])
            entry[0] += 1
            for label, v in held.items():
                entry[1].setdefault(label, []).append(v)
    for found in _both(particles):
        result = found.combinations()
        assert [frozenset(c.labels) for c in result] == list(expected)
        for c in result:
            count, values = expected[frozenset(c.labels)]
            assert c.count == count and c.values == values
            assert c.sums == {k: pytest.approx(sum(v)) for k, v in values.items()}
            assert c.total == pytest.approx(sum(sum(v) for v in values.values()))


def test_nothing_detected():
    """No particles, or only values of 0, give empty answers."""
    for particles in ([], [{"elements": {"56Fe": 0}}, {}]):
        for found in _both(particles):
            assert found.by_isotope() == {} == found.particles_per_isotope()
            assert found.grouped(GROUPS) == {} and found.combinations() == []


@pytest.mark.parametrize("groups", [[], [{"name": "Iron", "elements": ["56Fe", "57Fe"]}]])
@pytest.mark.parametrize("kind", ["sample_data", "multiple_sample_data"])
@pytest.mark.parametrize("make", [
    BoxPlotNode, HistogramPlotNode, ElementBarChartPlotNode, PieChartPlotNode,
    ElementCompositionPlotNode, HeatmapPlotNode])
def test_figures_accept_a_table(make, kind, groups):
    """Each figure gives the same data from a table as from dictionaries."""
    particles = [{**p, "elements": {k: v for k, v in p["elements"].items() if np.isfinite(v)}}
                 for p in _particles(3, 300)]
    results = []
    for source in (particles, ParticleTable.from_dicts(particles)):
        node = make()
        node.config["element_groups"] = groups
        node.input_data = {"type": kind, "sample_name": "A", "sample_names": ["A", "B", "C"],
                           "particle_data": source,
                           "selected_isotopes": [{"label": e} for e in LABELS]}
        results.append(node.extract_plot_data())
    assert results[0] and repr(results[0]) == repr(results[1])
