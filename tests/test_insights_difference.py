"""The short figure that says which sample is different, for any data."""
from __future__ import annotations

import re

import numpy as np
import pytest

from results.insights.evidence import table_from
from results.insights.figures.build import about_all_samples, figure_for
from results.insights.figures.context import context_from
from results.insights.figures.difference import find_difference
from results.insights.figures.short import BLUE, MOST_NAMED, NO_NAME
from results.insights.suggestion import Suggestion
from results.particle_reader import join_particles
from tests.figure_checks import render_problems


def data(shares, runs=3, size=300, amounts=None, mass=True, together=None):
    """Samples of Fe particles, some with Ti.

    Args:
        shares: Sample -> percentage of its particles with Ti.
        runs: Runs of each sample.
        size: Particles of each run.
        amounts: Sample -> how much Ti is in a particle, 1 when not given.
        mass: Whether the particles have a mass.
        together: Sample -> percentage of its Ti particles that also have Fe.
    """
    rng = np.random.default_rng(3)
    pool, units = {}, []
    for name, share in shares.items():
        members = [f"{name}_{run}" for run in range(1, runs + 1)]
        units.append((name, tuple(members)))
        for member in members:
            rows = []
            titanium = int(round(size * share / 100)) + int(rng.integers(-2, 3))
            for place in range(size):
                counts = {}
                if place < titanium:
                    counts["48Ti"] = 100 * (amounts or {}).get(name, 1.0) * rng.lognormal(0, 0.2)
                    if rng.random() * 100 < (together or {}).get(name, 0):
                        counts["56Fe"] = 50.0
                else:
                    counts["56Fe"] = 80 * rng.lognormal(0, 0.3)
                rows.append({"elements": counts, "start_time": place * 0.01,
                             "element_mass_fg": {k: v / 100 for k, v in counts.items()} if mass else {}})
            pool[member] = rows
    return pool, units


def page(shares, key="signature", **more):
    pool, units = data(shares, **more)
    table = table_from(units, pool)
    particles = join_particles([pool[m] for _label, members in units for m in members])
    s = Suggestion("t", "r", key, 0.8, "box_plot", elements=("48Ti",), explain_key=key)
    ctx = context_from(particles, ["48Ti"], {}, multi_sample=len(units) > 1, groups=len(units), table=table)
    spec = figure_for(s, ctx)
    assert render_problems(spec, table) == []
    return spec


def text(spec):
    return spec["panels"][-1]["text"]


def blue(spec):
    return {name for name, color in spec["panels"][0]["group_colors"].items() if color == BLUE}


def test_one_sample_is_different():
    spec = page({"A": 20, "B": 60, "C": 25, "D": 22}, together={"A": 90, "C": 90, "D": 90})
    assert len(spec["panels"]) == 4 and blue(spec) == {"B"}
    assert re.match(r"\*\*B is different in 48Ti: (59|60|61)% of its particles have 48Ti, in the other samples \d+ to \d+%\.\*\*", text(spec))
    assert "also have 56Fe" in text(spec) or "have no other element" in text(spec)


def test_two_samples_together_and_one_that_has_less():
    assert blue(page({"A": 60, "B": 58, "C": 10, "D": 12, "E": 11})) == {"A", "B"}
    less = page({"A": 60, "B": 58, "C": 61, "D": 12})
    assert blue(less) == {"D"} and "D is different in 48Ti" in text(less)


def test_runs_that_overlap_are_not_different():
    spec = page({"A": 30, "B": 30.4, "C": 30})
    assert text(spec).startswith("**No sample is clearly different in 48Ti.**") and not blue(spec)


def test_one_run_each_asks_for_repeats():
    said = text(page({"Before": 42, "After": 24}, runs=1))
    assert "Before is different" in said and "in After" in said and "measure repeats" in said


@pytest.mark.parametrize("mass, unit", [(True, "fg"), (False, "counts")])
def test_how_much_is_in_one_particle(mass, unit):
    spec = page({"A": 40, "B": 40, "C": 40}, "comparison", amounts={"B": 4.0}, mass=mass)
    assert blue(spec) == {"B"} and spec["panels"][0]["agg"] == "median"
    assert re.search(rf"B is different in 48Ti: its median 48Ti particle has [\d.]+ {unit}, in the other samples", text(spec))


def test_with_many_samples_only_the_different_ones_are_named():
    shares = {f"S{place:02d}": 20 for place in range(30)}
    spec = page({**shares, "S07": 70}, runs=2, size=120)
    names = spec["panels"][0]["group_labels"]
    assert len(shares) > MOST_NAMED and blue(spec) == {"S07"}
    assert "S07" not in names and set(names.values()) == {NO_NAME} and not spec["panels"][0]["horizontal"]


def test_nothing_is_said_about_where_particles_come_from():
    said = text(page({"Blank": 5, "B": 60, "C": 25})).lower()
    assert not any(word in said for word in ("natural", "engineered", "source", "contamination"))


def test_one_sample_has_no_difference_and_keeps_the_design_of_before():
    assert find_difference({"A": np.array([1.0])}) is None
    assert find_difference({}) is None
    assert page({"A": 40})["panels"][0]["kind"] == "bar"


def test_the_card_says_the_same_as_the_figure():
    """The search looks at two samples; the card and the figure at all of them."""
    from results.insights.context import context_for_stream
    from results.insights.search import DETECTORS, run_detector
    pool, _units = data({"Sa": 20, "Sb": 62, "Sc": 25, "Sd": 22})
    rows = [{**row, "source_sample": name} for name, members in pool.items() for row in members]
    stream = {"type": "multiple_sample_data", "sample_names": list(pool), "particle_data": rows}
    cards = [s for s in run_detector(context_for_stream(stream), DETECTORS["signature"]) if s.elements == ("48Ti",)]
    assert [card.title for card in cards] == ["Sb is different in 48Ti"]
    said = text(page({"Sa": 20, "Sb": 62, "Sc": 25, "Sd": 22}))
    assert cards[0].reasoning.lower().rstrip(".") in said.lower() and cards[0].samples == ()


def test_which_findings_compare_all_samples():
    def of(key):
        return about_all_samples(Suggestion("t", "r", key, 0.5, "x"))
    assert of("comparison") and of("signature") and of("correlation") and not of("composition")
