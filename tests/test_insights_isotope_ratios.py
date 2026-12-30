"""The signal range of an isotope ratio, saturation, and the short figures about isotope ratios."""
from __future__ import annotations

import numpy as np
import pytest

from results.figure_builder.core.isotopes import natural_ratio
from results.insights.figures.build import figure_for
from results.insights.figures.isotope_ratios import against_nature, between_samples
from results.insights.search import DETECTORS, run_detector
from results.insights.searches.isotope_ratios import analyse_isotope_ratios
from results.insights.searches.isotope_saturation import analyse_isotope_saturation
from results.insights.searches.isotope_values import ratio_facts, signal_range
from tests.figure_checks import render_problems
from tests.test_insights_pairs import samples, views

P6, P7, S8, S9 = "206Pb", "207Pb", "28Si", "29Si"


def two_isotopes(major, minor, ratio, middle=1500, least=8.0, limit=None, others=None):
    """Particles with ion-counting noise; the minor isotope is missed below *least*, the major one counted
    less and less above *limit*."""
    def make(rng):
        real = middle * rng.lognormal(0, 1.1)
        one, other = float(rng.poisson(real)), float(rng.poisson(real * ratio))
        if limit and one > limit:
            one = limit * (one / limit) ** 0.4
        found = {major: max(one, 1.0)}
        if other > least:
            found[minor] = other
        return {**found, **(others(rng) if others else {})}
    return make


def ranges(ctx, num, den):
    return signal_range(ctx, num, den)


def test_the_range_starts_where_the_rarer_isotope_is_seen():
    """Below it, only the particles in which 29Si reads high would count."""
    _view, _search, _figure, ctx = views(*samples({"Sa": two_isotopes(S8, S9, 0.0508)}, size=2500))
    found = ranges(ctx, S9, S8)
    assert found.major == S8 and 200 < found.low < 600 and found.high is None
    use = (ctx.matrix[S8] >= found.low) & ctx.det_mask[S9]
    assert ctx.matrix[S9][use].sum() / ctx.matrix[S8][use].sum() == pytest.approx(0.0508, rel=0.02)


@pytest.mark.parametrize("limit", [2000, 5000])
def test_saturation_is_found_near_its_limit(limit):
    _view, _search, _figure, ctx = views(*samples({"Sa": two_isotopes(S8, S9, 0.0508, limit=limit)}, runs=3, size=2500))
    found = ranges(ctx, S9, S8)
    assert 0.8 * limit < found.high < 1.5 * limit and found.change > 0.1
    [card] = analyse_isotope_saturation(ctx)
    assert card.title == "The largest particles have too much 28Si for the detector"
    assert "28Si above" in card.reasoning


def test_no_saturation_when_the_ratio_holds():
    ctx = views(*samples({"Sa": two_isotopes(S8, S9, 0.0508), "Sb": two_isotopes(P6, P7, 0.9)}, size=2500))[3]
    assert analyse_isotope_saturation(ctx) == []


def test_one_card_for_all_isotopes_that_saturate():
    """It used to be one card for every ratio."""
    others = two_isotopes("48Ti", "47Ti", 0.1, limit=3000)
    make = two_isotopes(S8, S9, 0.0508, limit=2500, others=others)
    _view, _search, figure, ctx = views(*samples({"Sa": make, "Sb": make}, size=2500))
    [card] = run_detector(ctx, DETECTORS["isotope_saturation"])
    assert "in 2 isotopes" in card.title and set(card.facts["saturated"]) == {S8, "48Ti"}
    spec = figure_for(card, figure)
    assert [p["kind"] for p in spec["panels"]] == ["scatter", "bar", "text"]
    assert render_problems(spec, figure.table) == []


def test_a_ratio_far_from_nature():
    """An overlap on 29Si, in small and large particles alike."""
    make = two_isotopes(S8, S9, 0.0508 * 1.5)
    view, _search, figure, ctx = views(*samples({"Sa": make, "Sb": make, "Sc": make}, size=1500))
    said = against_nature(view, S9, S8, ratio_facts(ctx, S9, S8)["ratio_cut"])
    assert said.headline == "29Si / 28Si is 50% above the natural ratio in every sample"
    assert "overlap" in said.measured and said.value == natural_ratio(S9, S8)
    [card] = analyse_isotope_ratios(ctx)
    assert card.explain_key == "isotope_abundance" and card.title == said.headline
    spec = figure_for(card, figure)
    assert [p["kind"] for p in spec["panels"]] == ["scatter", "estimate", "text"]
    assert said.measured in spec["panels"][-1]["text"] and render_problems(spec, figure.table) == []


def test_a_ratio_that_no_sample_shows_alone():
    """Many samples with few particles: the whole search used to end here."""
    many = {f"S{i}": two_isotopes(S8, S9, 0.026, middle=6000) for i in range(30)}
    view, _search, _figure, ctx = views(*samples(many, size=5))
    said = against_nature(view, S9, S8, ratio_facts(ctx, S9, S8)["ratio_cut"])
    assert said.headline.endswith("below the natural ratio in all samples together") and said.only == ()


def test_a_natural_ratio_says_nothing():
    """Also with a few percent of mass bias."""
    ctx = views(*samples({"Sa": two_isotopes(S8, S9, 0.0508 * 1.05), "Sb": two_isotopes(S8, S9, 0.0508 * 1.05)}, size=1500))[3]
    assert analyse_isotope_ratios(ctx) == []


@pytest.mark.parametrize("runs", [1, 3])
def test_lead_that_is_different_in_one_sample(runs):
    lead, other = two_isotopes(P7, P6, 1.15), two_isotopes(P7, P6, 1.22)
    view, _search, figure, ctx = views(*samples({"Sa": lead, "Sb": other, "Sc": lead, "Sd": lead}, runs=runs, size=900))
    window = ratio_facts(ctx, P6, P7)["ratio_cut"]
    said = between_samples(view, P6, P7, window)
    assert said.headline == "206Pb / 207Pb is different in Sb" and said.blue == ("Sb",)
    assert "The Pb itself is different" in said.measured
    card = next(c for c in analyse_isotope_ratios(ctx) if c.explain_key == "isotope_groups")
    spec = figure_for(card, figure)
    assert spec["panels"][0]["group_colors"]["Sb"] != spec["panels"][0]["group_colors"]["Sa"]
    assert render_problems(spec, figure.table) == []


def test_lead_that_is_the_same_is_said_too():
    """For lead this is a result; for other elements it is what everybody expects."""
    lead = two_isotopes(P7, P6, 1.15)
    ctx = views(*samples({"Sa": lead, "Sb": lead, "Sc": lead}, size=900))[3]
    [card] = analyse_isotope_ratios(ctx)
    assert card.title == "No sample has a clearly different 206Pb / 207Pb" and card.explain_key == "isotope"


def test_two_values_in_one_sample():
    def make(rng):
        return two_isotopes(P7, P6, 1.4 if rng.random() < 0.4 else 1.0, middle=60000)(rng)
    _view, _search, figure, ctx = views(*samples({"Sa": make, "Sb": two_isotopes(P7, P6, 1.0, middle=60000)}, size=900))
    card = next(c for c in analyse_isotope_ratios(ctx) if c.explain_key == "isotope_two")
    assert card.title == "206Pb / 207Pb has two values in Sa"
    spec = figure_for(card, figure)
    assert [p["kind"] for p in spec["panels"]] == ["histogram", "scatter", "bar", "text"]
    assert render_problems(spec, figure.table) == []


def test_mass_bias_reaches_the_numbers_and_the_panels():
    """With a reference in an Isotopic Ratio node, the ratio is corrected in the text and in the panels."""
    lead = two_isotopes(P7, P6, 1.10)
    _view, _search, figure, ctx = views(*samples({"Sa": lead, "Sb": lead}, size=900))
    card = analyse_isotope_ratios(ctx)[0]
    plain = figure_for(card, figure)
    figure.mass_bias = {"ref_num": "205Tl", "ref_den": "203Tl", "certified": 2.3871, "measured": 2.31}
    fixed = figure_for(card, figure)
    assert "Corrected for mass bias" in fixed["panels"][-1]["text"] and "Corrected" not in plain["panels"][-1]["text"]
    assert "* " in fixed["panels"][0]["value"] and render_problems(fixed, figure.table) == []


@pytest.mark.parametrize("count", [1, 2, 16])
def test_any_number_of_samples(count):
    names = {f"S{place:02d}": two_isotopes(P7, P6, 1.15) for place in range(count)}
    _view, _search, figure, ctx = views(*samples(names, runs=1, size=300, mass=count == 2))
    for card in analyse_isotope_ratios(ctx):
        assert render_problems(figure_for(card, figure), figure.table) == []


def test_a_few_particles_do_not_fail():
    ctx = views(*samples({"Sa": two_isotopes(P7, P6, 1.15)}, runs=1, size=25))[3]
    analyse_isotope_ratios(ctx)
    analyse_isotope_saturation(ctx)
    empty = np.zeros(ctx.n, dtype=bool)
    assert ranges(ctx, P6, P7) is not None and not empty.any()
