"""Two populations of particles: their cards, their figures and the right axis of a histogram."""
from __future__ import annotations

import numpy as np
import pytest

from results.insights.figures.build import figure_for
from results.insights.figures.populations import (
    large_enough,
    two_kinds,
    two_ratios,
    two_sizes,
)
from results.insights.search import DETECTORS, run_detector
from results.insights.searches.differences import said_again
from results.insights.suggestion import Suggestion
from tests.figure_checks import render_problems
from tests.test_insights_pairs import AL, FE, TI, loose, samples, views


def mixed(share=0.5, bigger=1.5):
    """Particles with Fe and Ti at one ratio, and particles with Fe alone."""
    def make(rng):
        amount = 100 * rng.lognormal(0, 0.9)
        if rng.random() < share:
            return {FE: bigger * amount, TI: bigger * amount * 0.5 * rng.lognormal(0, 0.1)}
        return {FE: amount}
    return make


def hidden_in_small(rng):
    """One kind of particle; Ti is only detected in the large ones."""
    iron = 100 * rng.lognormal(0, 1.0)
    titanium = iron * 0.1 * rng.lognormal(0, 0.1)
    return {FE: iron, TI: titanium} if titanium > 10 else {FE: iron}


def two_peaks(rng):
    """Small particles with Fe, and large ones that also have Ti."""
    if rng.random() < 0.6:
        return {FE: 100 * rng.lognormal(0, 0.2)}
    iron = 3000 * rng.lognormal(0, 0.2)
    return {FE: iron, TI: iron * 0.3 * rng.lognormal(0, 0.05)}


def iron_in_two_peaks(rng):
    """The same without another isotope."""
    return {FE: two_peaks(rng)[FE]}


def one_peak(rng):
    return {FE: 100 * rng.lognormal(0, 0.4)}


def draw(figure, key, isotopes):
    page = figure_for(Suggestion("t", "r", key, 0.8, "figure_builder", elements=isotopes, explain_key=key), figure)
    assert page is not None and render_problems(page, figure.table) == []
    return page["panels"]


@pytest.mark.parametrize("runs", [1, 3])
@pytest.mark.parametrize("count", [1, 2, 16])
def test_two_kinds_in_every_sample(count, runs):
    makers = {f"S{place}": mixed() for place in range(1, count + 1)}
    table, search, figure, _ctx = views(*samples(makers, runs, 400 // runs))
    said = two_kinds(table, FE, TI)
    assert said == two_kinds(search, FE, TI)
    assert said.headline == f"There are two kinds of 56Fe particles{' in every sample' if count > 1 else ''}: with 48Ti and without"
    assert "Those with 48Ti have more 56Fe" in said.measured and said.only == ()
    panels = draw(figure, "two_kinds", (FE, TI))
    assert [panel["kind"] for panel in panels] == ["histogram", "density", *(["bar"] if count > 1 else []), "text"]
    assert panels[0]["y2"] == TI and said.headline in panels[-1]["text"]


def test_two_kinds_only_in_some_samples():
    view, _search, figure, _ctx = views(*samples({"Sa": mixed(), "Sb": mixed(), "Sc": one_peak}, 1, 400))
    said = two_kinds(view, FE, TI)
    assert "in Sa and Sb" in said.headline and said.only == said.blue == ("Sa", "Sb")
    assert "Sc" not in draw(figure, "two_kinds", (FE, TI))[0]["filter"]


def test_a_sample_just_below_the_limit_is_not_called_different():
    view = views(*samples({"Sa": mixed(0.7), "Sb": mixed(0.86)}, 1, 800))[0]
    assert "in every sample" in two_kinds(view, FE, TI).headline


def test_particles_too_small_to_show_it_are_not_another_kind():
    """Below the detection limit is not the same as without."""
    view = views(*samples({"Sa": hidden_in_small, "Sb": hidden_in_small}, 1, 800))[0]
    held = view.has(TI)
    assert 0.2 < held.mean() < 0.8
    assert two_kinds(view, FE, TI) is None
    iron, titanium = view.amount(FE), view.amount(TI)
    assert held[large_enough(iron, titanium)].mean() > 0.9


def test_isotopes_without_a_link_are_not_two_kinds():
    view = views(*samples({"Sa": loose, "Sb": one_peak}, 1, 400))[0]
    assert two_kinds(view, FE, TI) is None and two_kinds(view, FE, AL) is None


def test_two_sizes_names_what_only_one_has():
    table, search, figure, _ctx = views(*samples({"Sa": two_peaks, "Sb": two_peaks}, 2, 300))
    said = two_sizes(table, FE)
    assert said == two_sizes(search, FE)
    assert said.headline == "There are two populations of 56Fe particles in every sample"
    assert "100% of the larger ones also have 48Ti, of the smaller ones 0%" in said.measured
    assert "rise together (r = 0.9" in said.measured and said.partner == TI
    panels = draw(figure, "distribution_two", (FE,))
    assert [panel["kind"] for panel in panels] == ["histogram", "scatter", "bar", "text"] and panels[0]["y2"] == TI


def test_two_sizes_in_one_of_three_samples():
    view = views(*samples({"Sa": iron_in_two_peaks, "Sb": one_peak, "Sc": one_peak}, 1, 400))[0]
    said = two_sizes(view, FE)
    assert said.headline.endswith("in Sa") and said.only == ("Sa",) and said.partner == ""
    assert two_sizes(views(*samples({"Sa": one_peak}, 1, 400))[0], FE) is None


def test_the_search_finds_two_kinds_once():
    _table, _search, _figure, ctx = views(*samples({"Sa": mixed(), "Sb": mixed()}, 1, 500))
    found = run_detector(ctx, DETECTORS["two_kinds"])
    assert [s.elements for s in found] == [(FE, TI)]
    assert found[0].title.startswith("There are two kinds of 56Fe particles") and not found[0].samples


def test_card_and_figure_of_two_sizes_say_the_same():
    _table, _search, figure, ctx = views(*samples({"Sa": two_peaks, "Sb": two_peaks}, 1, 400))
    card, = said_again(ctx, [Suggestion("t", "r", "distribution", 0.8, "histogram_plot", elements=(FE,),
                                        explain_key="distribution_two")])
    text = draw(figure, "distribution_two", (FE,))[-1]["text"]
    assert text == f"**{card.title}.** {card.reasoning}"


def two_lines(rng):
    """Two kinds with another Fe / Ti, and Al only in one of them."""
    titanium = 100 * rng.lognormal(0, 0.8)
    if rng.random() < 0.4:
        return {TI: titanium, FE: titanium * 10 * rng.lognormal(0, 0.2), AL: 30.0}
    return {TI: titanium, FE: titanium * 1.5 * rng.lognormal(0, 0.2)}


def test_two_ratios_with_what_only_one_kind_has():
    table, search, figure, ctx = views(*samples({"Sa": two_lines, "Sb": two_lines}, 2, 300))
    said = two_ratios(table, FE, TI)
    assert said == two_ratios(search, FE, TI)
    assert said.headline.startswith("56Fe / 48Ti has two values in every sample") and 1.5 < said.cut < 10
    assert "100% of those with the higher ratio also have 27Al, of the others 0%" in said.measured
    card, = said_again(ctx, [Suggestion("t", "r", "correlation", 0.8, "correlation_plot", elements=(FE, TI),
                                        explain_key="correlation")])
    panels = draw(figure, "correlation", (FE, TI))
    assert panels[-1]["text"] == f"**{card.title}.** {card.reasoning}" and panels[1]["y2"] == AL


def test_two_ratios_in_a_minority_of_the_samples_are_not_the_conclusion():
    from tests.test_insights_pairs import linked
    view = views(*samples({"Sa": two_lines, "Sb": linked(1.5), "Sc": linked(1.5)}, 1, 400))[0]
    assert two_ratios(view, FE, TI) is None


def test_samples_with_another_ratio_each_are_not_two_kinds_in_a_sample():
    from tests.test_insights_pairs import linked
    view = views(*samples({"Sa": linked(1.5), "Sb": linked(10)}, 1, 500))[0]
    assert two_ratios(view, FE, TI) is None


def _drawn(figure, **settings):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from results.figure_builder.core.engine import render
    from results.figure_builder.core.spec import default_spec, make_panel
    page = default_spec()
    page["panels"] = [make_panel(kind="histogram", id="p", value=FE, bins=20, log_x=True, **settings)]
    paper = Figure()
    FigureCanvasAgg(paper)
    report = render(paper, page, figure.table)
    assert not report.errors
    return report.artists["p"].get("ax2")


def test_histogram_with_a_right_axis():
    figure = views(*samples({"Sa": two_peaks, "Sb": two_peaks}, 1, 400))[2]
    assert _drawn(figure) is None
    right = _drawn(figure, y2=TI)
    share = right.lines[0].get_ydata()
    assert share[0] == 0 and share[-1] == 100 and right.get_ylim() == (0, 100)
    assert "48" in right.get_ylabel() and right.spines["right"].get_visible()
    middle = _drawn(figure, y2=TI, y2_mode="median", y2_label="Ti", y2_color="#ff0000")
    points = middle.lines[0].get_ydata()
    assert len(points) < len(share) and np.all(np.diff(points[[0, -1]]) > 0) and middle.get_ylabel() == "Ti"
