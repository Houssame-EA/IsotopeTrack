"""Triangle, ratio, single/multiple, concentration and wheel read a table like dictionaries."""

import random

import pytest

from core.model import ParticleTable
from results import particle_reader as reader
from results.results_composition_wheel import CompositionWheelPlotNode
from results.results_concentration import ConcentrationComparisonNode
from results.results_molar_ratio import MolarRatioPlotNode
from results.results_single_multiple import (
    SingleMultipleElementHelper, SingleMultipleElementPlotNode,
)
from results.results_triangle import TrianglePlotNode

LABELS = ["56Fe", "63Cu", "60Ni", "48Ti"]
A, B, C = LABELS[:3]
MASS = "total_element_mass_fg"


def _particles(seed, count=200):
    r = random.Random(seed)
    out = []
    for _ in range(count):
        held = r.sample(LABELS, r.randint(0, 4))
        p = {field: {e: r.choice([0, -2.5, 7, r.random() * 90]) for e in held}
             for field in ("elements", "element_mass_fg", "element_moles_fmol")}
        p["source_sample"] = r.choice("AB")
        if r.random() < 0.9:
            p["totals"] = {MASS: r.random() * 50}
        out.append(p)
    return out


def _both(node_class, particles, **config):
    for source in (particles, ParticleTable.from_dicts(particles)):
        node = node_class()
        node.config.update(config)
        node.input_data = {
            "type": "multiple_sample_data", "sample_names": ["A", "B", "Empty"],
            "particle_data": source, "selected_isotopes": [{"label": e} for e in LABELS]}
        yield node


@pytest.mark.parametrize("quantity", ["total_counts", MASS])
@pytest.mark.parametrize("mode", ["partial", "exact", "any_one"])
@pytest.mark.parametrize("seed", range(5))
def test_triangle(seed, mode, quantity):
    """The points, their share of the particle and their colour follow the rules."""
    particles = _particles(seed)
    expected = {}
    for p in particles:
        d = p["elements"]
        a, b, c = (d.get(e, 0) for e in (A, B, C))
        total = a + b + c
        if min(a, b, c) < 0 or total <= 0 or (mode != "any_one" and min(a, b, c) <= 0):
            continue
        if mode == "exact" and d.get("48Ti", 0) > 0:
            continue
        expected.setdefault(p["source_sample"], []).append({
            "a": a / total, "b": b / total, "c": c / total, "total": total,
            "coverage_fraction": total / sum(v for v in d.values() if v > 0),
            "color_val": sum(d.values()) if quantity == "total_counts"
            else p.get("totals", {}).get(MASS, 0)})
    for node in _both(TrianglePlotNode, particles, element_a=A, element_b=B, element_c=C,
                      element_filter_mode=mode, color_particle_quantity=quantity,
                      plot_type="Scatter Plot", color_source="particle_quantity",
                      min_total=0, max_particles=10 ** 6):
        found = node.extract_plot_data() or {}
        assert set(found) == set(expected)
        for name, points in expected.items():
            assert found[name] == [pytest.approx(point) for point in points]


@pytest.mark.parametrize("seed", range(5))
def test_molar_ratio(seed):
    """Only particles with both isotopes above 0 give a ratio."""
    particles = _particles(seed)
    for node in _both(MolarRatioPlotNode, particles, numerator_element=A,
                      denominator_element=B, filter_outliers=False,
                      data_type_display="Element Moles (fmol)"):
        found = node.extract_plot_data()
        for name in "AB":
            pairs = [(p["element_moles_fmol"].get(A, 0), p["element_moles_fmol"].get(B, 0))
                     for p in particles if p["source_sample"] == name]
            assert found[name].tolist() == [a / b for a, b in pairs if a > 0 and b > 0]


@pytest.mark.parametrize("seed", range(5))
def test_single_multiple(seed):
    """Each combination has its number of particles and their mass."""
    particles = _particles(seed)
    expected = {}
    for p in particles:
        name = ", ".join(sorted(e for e, v in p["elements"].items() if v > 0))
        if name:
            entry = expected.setdefault(name, [0, 0.0])
            entry[0] += 1
            entry[1] += sum(v for v in p["element_mass_fg"].values() if v > 0)
    for source in (particles, ParticleTable.from_dicts(particles)):
        found = SingleMultipleElementHelper.analyze_particles(source, 0, 0)
        combos = found["single_combinations"] + found["multiple_combinations"]
        assert {name: [d["count"], d["mass_fg"]] for name, d, _ in combos} == {
            name: [n, pytest.approx(mass)] for name, (n, mass) in expected.items()}


@pytest.mark.parametrize("node_class, extract", [
    (SingleMultipleElementPlotNode, "extract_analysis_data"),
    (ConcentrationComparisonNode, "extract_concentration_data"),
    (CompositionWheelPlotNode, "_matrices"),
    (CompositionWheelPlotNode, "available_elements")])
def test_same_from_a_table(node_class, extract):
    """The figure's data does not depend on how the particles are stored."""
    a, b = (getattr(node, extract)() for node in _both(node_class, _particles(7)))
    assert a and repr(a) == repr(b)


def test_totals_that_are_missing_or_not_numbers():
    """A sum that is not known reads as 0."""
    for particles in ([{"totals": {MASS: 2.5}}, {}, {"totals": {}}],
                      [{"totals": {MASS: 2.5}}, {"totals": None}, {"totals": {MASS: None}}]):
        for source in (particles, ParticleTable.from_dicts(particles)):
            assert reader.particle_totals(source, MASS).tolist() == [2.5, 0, 0]
            assert reader.particle_totals(source, "other").tolist() == [0, 0, 0]
