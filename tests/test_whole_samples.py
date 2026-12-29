"""Which samples are alike, enough particles, number and mass, and two samples compared."""
from __future__ import annotations

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from results.figure_builder.core import whole_samples as W
from results.figure_builder.core.engine import make_panel, render
from results.figure_builder.core.expressions import ParticleTable
from results.insights.context import context_for_stream
from results.insights.figures.build import figure_for
from results.insights.figures.context import context_from
from results.insights.search import DETECTORS, run_detector
from tests.figure_checks import render_problems

SHARES = {"Lake": (0.6, 0.3, 0.05), "Pond": (0.58, 0.33, 0.05), "Road": (0.1, 0.2, 0.7)}
ISOTOPES = ("56Fe", "28Si", "120Sn")
MASS = {"56Fe": 1.0, "28Si": 30.0, "120Sn": 2.0}


@pytest.fixture(scope="module", autouse=True)
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def stream(shares=None, runs=3, size=250, mass=True, seed=1):
    """Particles with some of three isotopes; *shares* says how many particles of each sample have each."""
    rng, rows, names = np.random.default_rng(seed), [], []
    for sample, parts in (shares or SHARES).items():
        for run in range(1, runs + 1):
            names.append(f"{sample}_{run}")
            for _ in range(size):
                here = [name for name, part in zip(ISOTOPES, parts) if rng.random() < part] or [ISOTOPES[int(np.argmax(parts))]]
                amount = {name: float(MASS[name] * rng.lognormal(0, 0.4)) for name in here}
                row = {"elements": {name: 100.0 * value for name, value in amount.items()}, "source_sample": names[-1]}
                if mass:
                    row["element_mass_fg"] = amount
                rows.append(row)
    return {"type": "multiple_sample_data", "sample_names": names, "particle_data": rows, "selected_isotopes": [{"label": name} for name in ISOTOPES]}


def cards(data, key):
    return run_detector(context_for_stream(data), DETECTORS[key])


def page(data, card):
    from results.insights.evidence import table_from
    from results.insights.replicates import resolve_groups
    pool = {name: [row for row in data["particle_data"] if row["source_sample"] == name] for name in data["sample_names"]}
    table = table_from([(group.name, group.members) for group in resolve_groups(data["sample_names"])], pool)
    spec = figure_for(card, context_from(data["particle_data"], {}, table))
    assert render_problems(spec, table) == []
    return spec


def draw(table, **settings):
    fig = Figure(figsize=(6, 4))
    FigureCanvasAgg(fig)
    panel = make_panel(rect=[0, 0, 1, 1], **settings)
    report = render(fig, {"panels": [panel]}, table)
    return fig, report, report.errors.get(panel["id"])


def test_kinds_are_counted():
    present = np.array([[1, 0, 0], [1, 0, 0], [1, 1, 0], [0, 0, 0]], dtype=bool)
    assert sorted(W.kinds_of(present)) == [1, 2]
    assert W.kinds_of(np.zeros((3, 2), dtype=bool)).size == 0
    many = np.random.default_rng(0).random((500, 20)) < 0.2
    assert W.kinds_of(many).sum() == many.any(axis=1).sum()
    assert len(W.kinds_of(many)) == len({tuple(row) for row in many if row.any()})


def test_known_share_is_what_drawing_particles_gives():
    """The formula against drawing particles again and again."""
    counts = np.array([400, 200, 100, 50, 20, 10, 5, 3, 2, 1, 1, 1])
    kinds, rng = np.repeat(np.arange(len(counts)), counts), np.random.default_rng(3)
    for size in (30, 200, 600):
        drawn = []
        for _ in range(3000):
            chosen = rng.permutation(len(kinds))[:size + 1]
            drawn.append(kinds[chosen[-1]] in kinds[chosen[:-1]])
        assert W.known_share(counts, size) == pytest.approx(100 * np.mean(drawn), abs=2.5)
    assert W.known_share(np.array([50, 50])) == 100.0
    assert W.known_share(np.ones(40, dtype=int)) < 5


def test_particles_needed_is_the_first_that_is_enough():
    counts = np.array([400, 200, 100, 50, 20, 10, 5, 3, 2, 1, 1, 1])
    needed = W.particles_needed(counts, 95)
    assert W.known_share(counts, needed) >= 95 > W.known_share(counts, needed - 1)
    assert W.particles_needed(np.ones(40, dtype=int)) is None


def test_two_isotopes_of_an_element_count_once():
    assert W.one_per_element(["56Fe", "57Fe", "28Si", "197Au"], [10, 4, 20, 0]) == ["28Si", "56Fe"]


def test_range_covers_the_true_ratio():
    """The 95 % range from the runs has the real factor in about 95 of 100 tries."""
    rng, hit = np.random.default_rng(5), 0
    for _ in range(400):
        first, second = (rng.binomial(400, share, size=(4, 1)) for share in (0.1, 0.2))
        [one] = W.changes((first, [400] * 4), (second, [400] * 4))
        hit += abs(one.fold - 1.0) <= one.half
    assert 0.93 <= hit / 400 <= 1.0


def test_an_element_that_one_sample_does_not_have():
    [one] = W.changes(([np.array([0])], [500]), ([np.array([100])], [500]))
    assert one.clear and np.isfinite(one.fold) and one.fold > 5
    [same] = W.changes(([np.array([100])], [500]), ([np.array([104])], [500]))
    assert not same.clear


def test_the_tree_joins_the_runs_of_a_sample():
    tree = W.tree_of([[60, 30], [58, 32], [10, 70], [12, 69]], ["A", "A", "C", "C"], list("1234"))
    assert tree.together and [tree.samples[leaf] for leaf in tree.order] in (["A", "A", "C", "C"], ["C", "C", "A", "A"])
    mixed = W.tree_of([[60, 30], [10, 70], [59, 31], [12, 69]], ["A", "A", "C", "C"], list("1234"))
    assert mixed.broken == ["A", "C"]
    assert W.tree_of([[1, 2]], ["A"], ["1"]) is None


def test_the_sample_that_is_apart():
    data = stream()
    [card] = cards(data, "alike")
    assert card.title == "Road is apart from the other samples"
    assert "120Sn" in card.reasoning and "The runs of Lake and Pond are mixed" in card.reasoning
    [clear] = cards(stream({**SHARES, "Pond": (0.45, 0.5, 0.05)}, size=900), "alike")
    assert "All runs of a sample are together." in clear.reasoning
    spec = page(data, card)
    assert [panel["kind"] for panel in spec["panels"]] == ["sample_tree", "heatmap", "text"]
    assert spec["panels"][0]["group_colors"]["Road"] != spec["panels"][0]["group_colors"]["Lake"]


def test_two_groups_of_samples():
    data = stream({**SHARES, "Soil": (0.12, 0.2, 0.68)})
    [card] = cards(data, "alike")
    assert card.title == "The samples are in two groups"
    assert "Lake and Pond" in card.reasoning and "Road and Soil" in card.reasoning


def test_no_card_when_all_samples_are_as_far_from_each_other():
    assert cards(stream({"Lake": (0.7, 0.1, 0.1), "Pond": (0.1, 0.7, 0.1), "Road": (0.1, 0.1, 0.7)}), "alike") == []
    assert cards(stream({"Lake": (0.7, 0.1, 0.1), "Pond": (0.1, 0.7, 0.1)}), "alike") == []


def test_enough_particles_or_not():
    data = stream()
    [card] = cards(data, "enough")
    assert card.title == "Every sample has enough particles" and card.explain_key == "enough"
    assert page(data, card)["panels"][1]["cover_mode"] == "needed"
    rng, rows = np.random.default_rng(2), []
    labels = [f"{40 + at}{symbol}" for at, symbol in enumerate(("Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu"))]
    for _ in range(60):
        rows.append({"elements": {name: 50.0 for name in labels if rng.random() < 0.5} or {labels[0]: 50.0}, "source_sample": "A"})
    few = {"type": "sample_data", "sample_names": ["A"], "particle_data": rows, "selected_isotopes": [{"label": name} for name in labels]}
    [card] = cards(few, "enough")
    assert card.explain_key == "enough_not" and card.title == "A has too few particles to know all kinds in it"


def test_number_and_mass():
    data = stream()
    [card] = cards(data, "number_mass")
    assert "28Si is in 28% of the particles but is" in card.title or "28Si" in card.title
    kinds = [panel["kind"] for panel in page(data, card)["panels"]]
    assert kinds == ["number_mass", "number_mass", "text"]
    assert cards(stream(mass=False), "number_mass") == []


def test_two_samples_compared():
    data = stream()
    [card] = cards(data, "two_samples")
    assert card.title.startswith("Road has more particles with 120Sn and fewer with 56Fe") and "most different samples" in card.reasoning
    spec = page(data, card)
    assert spec["panels"][0]["kind"] == "change" and len(spec["panels"][0]["hidden_groups"]) == 1
    [same] = cards(stream({"Lake": SHARES["Lake"], "Pond": SHARES["Lake"]}, runs=4, size=600), "two_samples")
    assert same.title == "Lake and Pond are the same in every element"


def test_the_charts_say_what_is_missing():
    table = ParticleTable.from_input(stream(mass=False))
    for settings, words in (({"kind": "sample_tree"}, "By sample"), ({"kind": "change"}, "By sample"), ({"kind": "number_mass"}, "calibration")):
        assert words in draw(table, **settings)[2]


@pytest.mark.parametrize("settings", [{"kind": "sample_tree"}, {"kind": "sample_tree", "tree_runs": False}, {"kind": "enough"},
                                      {"kind": "enough", "cover_mode": "needed"}, {"kind": "number_mass"},
                                      {"kind": "number_mass", "nm_rows": "groups", "value": "28Si"}, {"kind": "change"},
                                      {"kind": "change", "isotopes": "56Fe, 120Sn"}])
def test_the_charts_draw_from_the_menus(settings):
    fig, report, error = draw(ParticleTable.from_input(stream()), group_by="sample", **settings)
    assert error is None and report.stats and next(iter(report.counts.values())) > 0
    assert fig.axes[0].has_data()


def test_a_ratio_outside_the_axis_is_an_arrow():
    rows = [{"elements": {"56Fe": 9.0, **({"28Si": 9.0} if sample == "B" else {})}, "source_sample": sample} for sample in "AB" for _ in range(900)]
    table = ParticleTable.from_input({"type": "multiple_sample_data", "sample_names": ["A", "B"], "particle_data": rows,
                                      "selected_isotopes": [{"label": "56Fe"}, {"label": "28Si"}]})
    fig, _report, error = draw(table, kind="change", group_by="sample")
    assert error is None and ">" in [line.get_marker() for line in fig.axes[0].get_lines()]
