"""Lead isotope ratios that are another one in the particles with more of a different element."""
from __future__ import annotations

import numpy as np
import pytest

from results.insights.context import context_for_stream
from results.insights.evidence import table_from
from results.insights.figures.build import figure_for
from results.insights.figures.context import context_from
from results.insights.figures.third_element import ratio_with
from results.insights.figures.view import view_of_search, view_of_table
from results.insights.search import DETECTORS, category_keys, run_detector
from results.particle_reader import join_particles
from tests.figure_checks import render_problems

P6, P7, FE = "206Pb", "207Pb", "56Fe"


def lead(rng, ratio, size=300.0, spread=0.8):
    """Counts of both isotopes in one particle, with counting noise."""
    total = size * rng.lognormal(0, spread)
    return {P6: float(rng.poisson(total * ratio)), P7: float(rng.poisson(total))}


def with_iron(low=1.05, high=1.15, size=1.0):
    """Particles with a lot of Fe have the low ratio; they can also be larger."""
    def make(rng):
        if rng.random() < 0.5:
            return {**lead(rng, low, 300 * size), FE: 2000 * rng.lognormal(0, 0.5)}
        return {**lead(rng, high), FE: 50 * rng.lognormal(0, 0.5)}
    return make


def one_ratio(iron):
    """One lead, with a typical amount of Fe."""
    def make(rng, ratio=1.1):
        return {**lead(rng, ratio), FE: iron * rng.lognormal(0, 0.8)}
    return make


def scene(makers, size=700, rename=None):
    """The same particles as the figure and as the search have them."""
    rng = np.random.default_rng(4)
    pool = {}
    for name, make in makers.items():
        rows = [{(rename or {}).get(k, k): v for k, v in make(rng).items() if v > 0} for _ in range(size)]
        pool[name] = [{"elements": row, "start_time": place * 0.01} for place, row in enumerate(rows)]
    units = [(name, (name,)) for name in pool]
    rows = [{**row, "source_sample": name} for name, found in pool.items() for row in found]
    ctx = context_for_stream({"type": "multiple_sample_data", "sample_names": list(pool), "particle_data": rows})
    figure = context_from(join_particles(list(pool.values())), [P6, P7, FE], {}, multi_sample=len(units) > 1,
                          groups=len(units), table=table_from(units, pool))
    return view_of_table(figure), view_of_search(ctx), figure, ctx


@pytest.mark.parametrize("count", [1, 2, 12])
def test_a_ratio_that_falls_with_iron(count):
    table, search, figure, ctx = scene({f"S{place}": with_iron() for place in range(count)})
    said = ratio_with(table, P6, P7, FE)
    assert said == ratio_with(search, P6, P7, FE)
    assert said.headline == "206Pb / 207Pb is lower in particles with more 56Fe" + (", in every sample" if count > 1 else "")
    assert "% lower (±" in said.measured and said.errors > 4
    card, = run_detector(ctx, DETECTORS["third_element"])
    assert card.elements == (P6, P7, FE) and card.title == said.headline
    page = figure_for(card, figure)
    assert [panel["kind"] for panel in page["panels"]] == ["histogram", "estimate", "text"]
    assert page["panels"][-1]["text"] == f"**{card.title}.** {card.reasoning}"
    assert len(page["panels"][1]["rules"]) == 2 * min(count, 8)
    assert render_problems(page, figure.table) == []


def test_larger_particles_with_one_ratio_say_nothing():
    view = scene({"Sa": with_iron(1.1, 1.1, size=4), "Sb": with_iron(1.1, 1.1, size=4)})[0]
    assert ratio_with(view, P6, P7, FE) is None


def test_a_sample_with_another_ratio_and_more_iron_is_not_a_change_inside_the_samples():
    """The samples differ, but in none of them does the ratio go with Fe."""
    def other(rng):
        return one_ratio(2000)(rng, 1.0)
    view = scene({"Sa": one_ratio(50), "Sb": other})[0]
    assert ratio_with(view, P6, P7, FE) is None


def test_only_the_samples_that_have_it_are_named():
    view = scene({"Sa": with_iron(), "Sb": with_iron(), "Sc": with_iron(), "Sd": with_iron(1.1, 1.1)})[0]
    said = ratio_with(view, P6, P7, FE)
    assert said.headline.endswith(", in Sa, Sb and Sc") and said.blue == ("Sa", "Sb", "Sc")


@pytest.mark.parametrize("names", [{P6: "57Fe", P7: "56Fe", FE: "120Sn"}, {P6: "29Si", P7: "28Si", FE: "27Al"}])
def test_other_elements_are_never_called_different_in_origin(names):
    """Their ratio is the same everywhere, so a change is not presented as a property of the particles."""
    ctx = scene({"Sa": with_iron(), "Sb": with_iron()}, rename=names)[3]
    found = [s for key in category_keys() if key.startswith(("isotope", "third")) for s in run_detector(ctx, DETECTORS[key])]
    assert not [s for s in found if s.explain_key in ("isotope_track", "isotope_combo")]
    assert not [s for s in found if "source" in s.reasoning or "signature" in s.reasoning]


def test_too_few_particles_say_nothing():
    assert ratio_with(scene({"Sa": with_iron()}, size=60)[0], P6, P7, FE) is None
