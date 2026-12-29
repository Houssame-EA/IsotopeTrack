"""What changes during a run, from the first run to the last, and runs that do not agree."""
from __future__ import annotations

import numpy as np
import pytest

from results.insights.figures.build import figure_for
from results.insights.figures.runs import along_runs, rate_said, signal_said
from results.insights.figures.view import view_of_search
from results.insights.search import DETECTORS, run_detector
from tests.figure_checks import render_problems
from tests.test_insights_pairs import views

FE, BI = "56Fe", "209Bi"


def pool_of(share, names=("Sa", "Sb"), runs=10, size=400, spread=0.5):
    """Samples with iron in every particle and bismuth in a share of them that depends on the run."""
    rng, pool, units = np.random.default_rng(4), {}, []
    for name in names:
        members = tuple(f"{name}_{run + 1}" for run in range(runs))
        units.append((name, members))
        for place, member in enumerate(members):
            pool[member] = []
            for index in range(size):
                counts = {FE: float(200 * rng.lognormal(0, spread))}
                if rng.random() < share(place):
                    counts[BI] = float(80 * rng.lognormal(0, spread))
                pool[member].append({"elements": counts, "element_mass_fg": {k: v / 100 for k, v in counts.items()},
                                     "start_time": index * 0.01})
    return pool, units


def cards(ctx, figure, key):
    """The cards of a search, with figures that draw and say the same."""
    found = run_detector(ctx, DETECTORS[key])
    for card in found:
        spec = figure_for(card, figure)
        assert spec is not None, card.title
        assert render_problems(spec, figure.table) == [], card.title
        assert card.title in spec["panels"][-1]["text"]
    return found


def test_an_isotope_that_is_washed_out():
    """Ten repeats, and less bismuth from one to the next."""
    _view, _search, figure, ctx = views(*pool_of(lambda run: 0.30 - 0.018 * run))
    [card] = cards(ctx, figure, "run_order")
    assert card.title == "209Bi is found less often from the first run to the last in every sample"
    assert "repeats of one sample" in card.reasoning and card.elements == (BI,)


def test_runs_without_an_order_say_nothing():
    _view, _search, _figure, ctx = views(*pool_of(lambda run: 0.2 + 0.05 * (run % 2)))
    assert run_detector(ctx, DETECTORS["run_order"]) == []
    few = views(*pool_of(lambda run: 0.3 - 0.1 * run, runs=3))[3]
    assert along_runs(view_of_search(few), BI) is None


def test_runs_are_in_the_order_of_their_numbers():
    """Run 10 comes after run 9, and not after run 1."""
    ctx = views(*pool_of(lambda run: 0.10 + 0.03 * run, names=("Sa",)))[3]
    said = along_runs(view_of_search(ctx), BI)
    assert said.headline == "209Bi is found more often from the first run to the last"


def test_a_run_that_is_not_like_the_others():
    pool, units = pool_of(lambda run: 0.3, runs=4)
    for row in pool["Sa_3"]:
        row["elements"][FE] *= 3
    _view, _search, figure, ctx = views(pool, units)
    odd, agree = cards(ctx, figure, "replicate")
    assert odd.title == "Sa_3 is not like the other runs of Sa" and "56Fe signal by 3" in odd.reasoning
    assert agree.explain_key == "replicate_agree" and agree.title == "The runs of Sb agree"


def test_two_runs_that_differ_are_not_blamed():
    pool, units = pool_of(lambda run: 0.3, names=("Sa",), runs=2)
    for row in pool["Sa_2"]:
        row["elements"][FE] *= 3
    _view, _search, figure, ctx = views(pool, units)
    [card] = cards(ctx, figure, "replicate")
    assert card.title == "The two runs of Sa do not agree"


def test_bursts_of_several_runs_share_a_card():
    pool, units = pool_of(lambda run: 0.3, names=("Sa",), runs=4, size=600)
    for member in ("Sa_1", "Sa_2", "Sa_3", "Sa_4"):
        for index, row in enumerate(pool[member]):
            row["start_time"] = (index % 200) * 0.0005 + 20 * (index // 200)
    _view, _search, figure, ctx = views(pool, units)
    [card] = [c for c in cards(ctx, figure, "time") if c.explain_key == "time_rate"]
    assert card.title == "Particles arrive in bursts in 4 runs"


def test_a_signal_that_falls_during_a_run():
    pool, units = pool_of(lambda run: 0.9, names=("Sa",), runs=3, size=1500)
    for index, row in enumerate(pool["Sa_2"]):
        row["elements"] = {name: value * (1 - 0.6 * index / 1500) for name, value in row["elements"].items()}
    _view, _search, figure, ctx = views(pool, units)
    [card] = cards(ctx, figure, "time")
    assert card.title == "The signal of 209Bi and 56Fe falls during Sa_2" and "sensitivity" in card.reasoning


@pytest.mark.parametrize("runs, words", [({}, None), ({"A": ("falls", 1.8)}, "The particle rate falls during A"),
                                         ({"A": ("falls", 1.8), "B": ("rises", 1.5)}, "The particle rate changes during A and B"),
                                         ({"A": ("bursts", 9.0)}, "Particles arrive in bursts in A")])
def test_words_about_the_rate(runs, words):
    said = rate_said(runs)
    assert (said.headline if said else None) == words


def test_words_about_one_element():
    said = signal_said("A", {"27Al": 0.6})
    assert said.headline == "The 27Al signal falls during A" and "particles themselves change" in said.measured
    assert signal_said("A", {}) is None
