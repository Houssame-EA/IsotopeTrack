"""The short figures about two isotopes in the same particles, and the words of their cards."""
from __future__ import annotations

import numpy as np
import pytest

from results.insights.context import context_for_stream
from results.insights.evidence import table_from
from results.insights.figures.build import figure_for
from results.insights.figures.context import context_from
from results.insights.figures.pairs import (
    fixed_ratio,
    found_together,
    number,
    rising_together,
    split_ratio,
)
from results.insights.figures.view import view_of_search, view_of_table
from results.insights.searches.differences import said_again
from results.insights.suggestion import Suggestion
from results.particle_reader import join_particles
from tests.figure_checks import render_problems

FE, TI, AL = "56Fe", "48Ti", "27Al"


def samples(makers, runs=2, size=150, mass=True):
    """Samples from functions that make one particle: ``{name: function(rng) -> {isotope: counts}}``."""
    rng = np.random.default_rng(8)
    pool, units = {}, []
    for name, make in makers.items():
        members = tuple(f"{name}_{run}" for run in range(1, runs + 1)) if runs > 1 else (name,)
        units.append((name, members))
        for member in members:
            found = [make(rng) for _ in range(size)]
            pool[member] = [{"elements": counts, "start_time": place * 0.01,
                             "element_mass_fg": {k: v / 100 for k, v in counts.items()} if mass else {}}
                            for place, counts in enumerate(found)]
    return pool, units


def linked(ratio, spread=0.1):
    """Particles with Fe and Ti that keep one ratio."""
    def make(rng):
        titanium = 100 * rng.lognormal(0, 0.8)
        return {TI: titanium, FE: titanium * ratio * rng.lognormal(0, spread)}
    return make


def loose(rng):
    """Particles with Fe and Ti that have nothing to do with each other."""
    return {TI: 100 * rng.lognormal(0, 0.8), FE: 100 * rng.lognormal(0, 0.8)}


def views(pool, units):
    """The same particles as the figure and as the search have them."""
    table = table_from(units, pool)
    rows = [{**row, "source_sample": name} for name, members in pool.items() for row in members]
    ctx = context_for_stream({"type": "multiple_sample_data", "sample_names": list(pool), "particle_data": rows})
    figure = context_from(join_particles([pool[m] for _l, members in units for m in members]), [FE, TI], {},
                          multi_sample=len(units) > 1, groups=len(units), table=table)
    return view_of_table(figure), view_of_search(ctx), figure, ctx


def test_rising_together_in_some_samples():
    view, _search, _figure, _ctx = views(*samples({"Sa": linked(2), "Sb": linked(2), "Sc": loose}))
    said = rising_together(view, FE, TI)
    assert said.headline == "56Fe and 48Ti rise together in Sa and Sb" and said.only == ("Sa", "Sb")
    assert "300 particles" not in said.measured and "600 particles have both" in said.measured
    nothing = views(*samples({"Sa": loose, "Sb": loose}))[0]
    assert rising_together(nothing, FE, TI) is None and fixed_ratio(nothing, FE, TI) is None


def test_a_sample_with_another_ratio():
    view = views(*samples({"Sa": linked(2), "Sb": linked(2), "Sc": linked(8), "Sd": linked(2.1)}))[0]
    said = rising_together(view, FE, TI)
    assert said.blue == ("Sc",) and "Sc has another 56Fe / 48Ti: 8" in said.measured and "in every sample" in said.headline
    fixed = fixed_ratio(view, FE, TI)
    assert "not the same" in fixed.headline and "to 8" in fixed.measured


def test_a_fixed_ratio_in_one_sample():
    said = fixed_ratio(views(*samples({"Sa": linked(3), "Sb": loose, "Sc": loose}))[0], FE, TI)
    assert said.headline == "56Fe / 48Ti is nearly fixed in Sa" and said.value == pytest.approx(3, rel=0.05)
    assert said.measured.endswith("In the other samples the ratio is spread wider.")


def with_iron(together, alone):
    """Half of the particles have Ti; Fe is in *together* of them and in *alone* of the others."""
    def make(rng):
        titanium = rng.random() < 0.5
        found = {TI: 50.0} if titanium else {AL: 50.0}
        if rng.random() < (together if titanium else alone):
            found[FE] = 50.0
        return found
    return make


def test_found_together_with_one_sample_that_is_different():
    view = views(*samples({"Sa": with_iron(.9, .1), "Sb": with_iron(.85, .1), "Sc": with_iron(.3, .1), "Sd": with_iron(.9, .1)}))[0]
    said = found_together(view, TI, FE)
    assert said.headline == "56Fe comes with 48Ti in every sample" and said.blue == ("Sc",)
    assert "Sc is different" in said.measured


def test_rarely_together():
    view = views(*samples({"Sa": with_iron(.02, .8), "Sb": with_iron(.03, .7)}))[0]
    assert found_together(view, TI, FE).headline == "48Ti and 56Fe are rarely in one particle in every sample"
    assert found_together(views(*samples({"Sa": with_iron(.4, .4)}))[0], TI, FE) is None


def split(rng):
    """Particles with a ten times higher Fe / Ti when they have Al."""
    aluminium = rng.random() < 0.5
    found = {TI: 100 * rng.lognormal(0, 0.3)}
    found[FE] = found[TI] * (10 if aluminium else 1) * rng.lognormal(0, 0.3)
    return {**found, AL: 40.0} if aluminium else found


def test_a_ratio_that_splits():
    view = views(*samples({"Sa": split, "Sb": split}))[0]
    said = split_ratio(view, FE, TI, AL)
    assert said.headline == "56Fe / 48Ti is higher when the particle also has 27Al" and "in every sample" in said.measured
    assert split_ratio(views(*samples({"Sa": linked(2)}))[0], FE, TI, AL) is None


CASES = [("correlation", (FE, TI), linked(2)), ("stoichiometry", (FE, TI), linked(2)),
         ("cooccurrence_with", (TI, FE), with_iron(.9, .1)), ("cooccurrence_avoid", (TI, FE), with_iron(.02, .8)),
         ("ratio_split", (FE, TI, AL), split)]


@pytest.mark.parametrize("names, runs", [(["Sa"], 1), (["Sa", "Sb"], 2), ([f"S{n:02d}" for n in range(16)], 1)])
@pytest.mark.parametrize("mass", [True, False])
@pytest.mark.parametrize("key, elements, make", CASES)
def test_the_figure_draws_for_any_data_and_the_card_says_the_same(key, elements, make, names, runs, mass):
    pool, units = samples(dict.fromkeys(names, make), runs, 120, mass)
    _view, _search, figure, ctx = views(pool, units)
    s = Suggestion("t", "r", key, 0.8, "x", elements=elements, explain_key=key)
    spec = figure_for(s, figure)
    text = spec["panels"][-1]["text"]
    assert len(spec["panels"]) in (3, 4) if key != "ratio_split" or len(names) > 1 else len(spec["panels"]) == 2
    assert render_problems(spec, figure.table) == []
    (card,) = said_again(ctx, [s])
    assert text == f"**{card.title}.** {card.reasoning}" and card.samples == ()
    assert not any(word in text for word in ("phase", "source", "natural", "engineered"))


def test_a_card_without_a_conclusion_is_left_out():
    ctx = views(*samples({"Sa": loose, "Sb": loose}))[3]
    s = Suggestion("t", "r", "correlation", 0.8, "x", elements=(FE, TI), explain_key="correlation")
    other = Suggestion("t", "r", "composition", 0.8, "x", explain_key="composition")
    assert said_again(ctx, [s, other]) == [other]


def test_numbers_are_short():
    assert [number(v) for v in (0.128, 2.83, 12.4, 1234)] == ["0.13", "2.8", "12", "1,200"]
