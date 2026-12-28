"""The series card: which names form a series, when it appears and what it builds."""
from __future__ import annotations

import random

import pytest

from results.insights.figures.build import figure_for
from results.insights.figures.context import context_from
from results.insights.search import _NODE_TYPE_CARD_LIMITS, best_findings, category_keys
from results.insights.series import analyse_series, series_order
from results.insights.suggestion import Suggestion
from tests.test_insights_discovery import context
from tests.test_insights_figures import render_problems


def pool(shares, replicates=3, n=150, name="Stage{p}_{r}"):
    """Samples whose share of particles holding Ag follows *shares* along the series."""
    rng = random.Random(7)
    out = {}
    for p, share in enumerate(shares, 1):
        for r in range(1, replicates + 1):
            sample = name.format(p=p, r=r)
            out[sample] = [
                {"elements": {"107Ag": 5.0} if rng.random() < share else {"56Fe": 5.0},
                 "source_sample": sample}
                for _ in range(n)]
    return out


@pytest.mark.parametrize("names, expected", [
    (["S10", "S2", "S1", "S3"], ["S1", "S2", "S3", "S10"]),
    (["IMP2K_50x", "IMP1K_50x", "IMP11K_50x", "IMP3K_50x"],
     ["IMP1K_50x", "IMP2K_50x", "IMP3K_50x", "IMP11K_50x"]),
    (["S1", "S2", "S3"], None),
    (["liver", "kidney", "gill", "muscle"], None),
    (["A1_x1", "A2_x2", "A3_x3", "A4_x4"], None),
    (["S1", "S2", "S3", "Blank"], None),
])
def test_series_order_needs_one_varying_number(names, expected):
    assert series_order(names) == expected


def test_a_changing_series_is_proposed_with_its_replicates():
    ctx = context(pool([0.1, 0.3, 0.6, 0.9]))
    [card] = analyse_series(ctx)
    assert card.node_type == "figure_builder" and card.category == "series"
    assert card.facts["order"] == ["Stage1", "Stage2", "Stage3", "Stage4"]
    assert len(card.samples) == 12 and card.sample_groups["Stage2_3"] == "Stage2"
    assert card.confidence > 0.8
    assert [p["kind"] for p in card.config["panels"]] == ["bar", "bar", "ordered_map"]


def test_a_flat_series_stays_quiet():
    assert analyse_series(context(pool([0.4, 0.4, 0.4, 0.4]))) == []


def test_unnumbered_samples_stay_quiet():
    data = pool([0.1, 0.3, 0.6, 0.9], replicates=1, name="Stage{p}")
    renamed = dict(zip(["liver", "kidney", "gill", "muscle"], data.values()))
    assert analyse_series(context(renamed)) == []


def test_without_replicates_the_card_says_it_cannot_test():
    [card] = analyse_series(context(pool([0.1, 0.3, 0.6, 0.9], replicates=1, name="Core {p} cm")))
    assert "cannot be tested" in card.reasoning
    assert card.confidence < 0.8


def test_the_figure_is_three_panels_with_their_legend():
    data = pool([0.1, 0.3, 0.6, 0.9])
    ctx = context(data)
    [card] = analyse_series(ctx)
    parts = [dict(p, source_sample=s.split("_")[0], original_sample=s)
             for s, items in data.items() for p in items]
    from tests.test_figure_builder_ordered import ParticleTable
    table = ParticleTable(parts, "counts", ["56Fe", "107Ag"], card.facts["order"])
    spec = figure_for(card, context_from(parts, card.elements, multi_sample=True, groups=4,
                                         table=table))
    assert [p["kind"] for p in spec["panels"]] == ["bar", "bar", "ordered_map", "text"]
    assert render_problems(spec, table) == []


def test_the_detector_is_registered():
    assert "series" in category_keys()


ISOTOPES = ("56Fe", "55Mn", "63Cu", "66Zn", "60Ni", "59Co", "52Cr", "51V", "48Ti", "27Al")


def _card(title, category, confidence, **extra):
    return Suggestion(title, "r", category, confidence, "figure_builder", **extra)


def test_every_kind_of_finding_keeps_a_place():
    splits = [_card(f"split {i}", "ratio_split", 0.9, elements=(ISOTOPES[i],)) for i in range(10)]
    others = [_card("series", "series", 0.5), _card("types", "types", 0.4),
              _card("types 2", "types", 0.3)]
    kept = [s.title for s in best_findings(splits + others)]
    assert "series" in kept and "types" in kept and "types 2" not in kept
    assert len(kept) == _NODE_TYPE_CARD_LIMITS["figure_builder"] + 2


def test_data_warnings_are_never_cut():
    bursts = [_card(f"bursts {i}", "time", 0.2) for i in range(6)]
    flag = _card("disagree", "replicate", 0.1, explain_key="replicate_flag")
    splits = [_card(f"split {i}", "ratio_split", 0.9, elements=(ISOTOPES[i],)) for i in range(10)]
    kept = best_findings(splits + bursts + [flag])
    assert all(s in kept for s in bursts + [flag])
    assert sum(s.category == "ratio_split" for s in kept) == _NODE_TYPE_CARD_LIMITS["figure_builder"]
