"""Amounts cut by the detection limit, particles that hold most of the total, rare kinds, and interferences."""
from __future__ import annotations

import pytest

from results.insights.figures.amounts import few_hold_most, near_limit
from results.insights.figures.interference import made_by
from results.insights.figures.kinds import rare_kind
from results.insights.search import DETECTORS, best_findings, run_detector
from results.insights.suggestion import Suggestion
from tests.test_insights_pairs import samples, views
from tests.test_insights_runs import cards

FE, TI, CA, SI = "56Fe", "48Ti", "44Ca", "28Si"


def cut_iron(rng):
    """The larger part of a population; the rest is below 60 counts."""
    while True:
        iron = 30 * rng.lognormal(0, 0.6)
        if iron > 60:
            return {FE: iron, TI: 5000 * rng.lognormal(0, 0.4)}


def test_an_isotope_cut_by_the_detection_limit():
    view, _search, figure, ctx = views(*samples({"Sa": cut_iron, "Sb": cut_iron}, size=400))
    assert [name for name, _share, _cut in near_limit(view).shares] == [FE]
    [card] = cards(ctx, figure, "quality")
    assert card.title == "Small particles of 56Fe are missed"


def test_a_few_particles_with_most_of_the_iron():
    def make(rng):
        return {FE: 100 * rng.lognormal(0, 0.5) * (2000 if rng.random() < 0.004 else 1), TI: 50 * rng.lognormal(0, 0.5)}
    view, _search, figure, ctx = views(*samples({"Sa": make, "Sb": make}, size=2000))
    assert few_hold_most(view).shares[0][0] == FE
    [card] = cards(ctx, figure, "outlier")
    assert card.title == "A few large particles hold most of 56Fe" and "medians" in card.reasoning


def test_ordinary_amounts_say_nothing():
    ctx = views(*samples({"Sa": lambda rng: {FE: 100 * rng.lognormal(0, 1.0)}}, size=2000))[3]
    assert run_detector(ctx, DETECTORS["outlier"]) == [] and run_detector(ctx, DETECTORS["quality"]) == []


def rare(company):
    def make(rng):
        found = {FE: 100 * rng.lognormal(0, 0.5)} if rng.random() < 0.7 else {TI: 100 * rng.lognormal(0, 0.5)}
        if rng.random() < 0.004:
            found = {"238U": 20.0, **({"232Th": 15.0} if company else found)}
        return found
    return make


def test_rare_particles_are_a_kind_when_they_have_the_same_company():
    view, _search, figure, ctx = views(*samples({"Sa": rare(True), "Sb": lambda rng: {FE: 100 * rng.lognormal(0, 0.5)}}, size=2500))
    said = rare_kind(view, "238U")
    assert said.headline.startswith("A rare kind of particle has 238U") and said.headline.endswith("all in Sa")
    assert cards(ctx, figure, "rare")
    alone = views(*samples({"Sa": rare(False)}, size=5000))[0]
    assert rare_kind(alone, "238U") is None


def oxide(real):
    """Calcium that is a fixed part of silicon, or calcium of its own."""
    def make(rng):
        silicon = 1500 * rng.lognormal(0, 0.8)
        found = {SI: silicon}
        calcium = 20 * rng.lognormal(0, 1.2) if real else 0.012 * silicon * rng.lognormal(0, 0.1)
        if real and rng.random() < 0.3 or not real and calcium > 14:
            found[CA] = calcium
        return found
    return make


def test_only_the_samples_with_the_interference_are_shown():
    """With real calcium in another sample, all samples together would show no fixed ratio."""
    view = views(*samples({"Sa": oxide(False), "Sb": oxide(False), "Sc": oxide(True)}, size=700))[0]
    said = made_by(view, SI, CA, "SiO⁺")
    assert said.only == ("Sa", "Sb") and said.value == pytest.approx(1.2, rel=0.1)
    assert made_by(views(*samples({"Sa": oxide(True)}, size=700))[0], SI, CA, "SiO⁺") is None


def test_the_interference_card_and_its_figure():
    _view, _search, figure, ctx = views(*samples({"Sa": oxide(False), "Sb": oxide(True)}, size=1200))
    [card] = cards(ctx, figure, "interference")
    assert "44Ca" in card.title and "SiO" in card.title and "Seen in Sa" in card.reasoning


def test_rare_particles_made_by_an_interference_are_left_out():
    def card(key, elements):
        return Suggestion("t", "r", key, 0.6, "heatmap_plot", elements=elements, explain_key=key)
    kept = best_findings([card("interference", ("29Si", "45Sc")), card("rare", ("45Sc",)), card("rare", ("238U",))])
    assert [s.elements for s in kept if s.explain_key == "rare"] == [("238U",)]
