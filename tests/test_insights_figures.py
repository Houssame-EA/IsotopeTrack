"""Tests for the explanations and explained figures behind each Insights finding.

Every explanation key a detector can emit must have an explanation and a
figure design, and every design must draw without errors on realistic data.
"""
from __future__ import annotations

import ast
import math
import pathlib
import random

import pytest
from PySide6.QtWidgets import QApplication

from core.model import Calibration
from results.figure_builder.core.limits import detection_limits
from results.insights.context import invalidate_context_cache
from results.insights.explain import EXPLANATIONS, explanation_for
from results.insights.figures.build import figure_for
from results.insights.figures.context import (
    FigureContext,
    context_from,
    limit_line,
    limits_sentence,
)
from results.insights.figures.correlation import interference_story
from results.insights.figures.designs import DESIGNS
from results.insights.figures.layout import MAX_PANELS, story_layout
from results.insights.figures.panels import significance_sentence, significance_settings
from results.insights.figures.particles import (
    composition_story,
    distribution_story,
    outlier_story,
    rare_story,
)
from results.insights.figures.samples import (
    comparison_story,
    replicates_story,
    signature_story,
)
from results.insights.panel.card import FindingCard
from results.insights.panel.describe import card_key
from results.insights.panel.main import InsightsPanel
from results.insights.panel.toggle import insights_button
from results.insights.panel.widgets import RefreshButton
from results.insights.suggestion import Suggestion, shows_in
from tests.figure_checks import render_problems, table_for

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app():
    """Return the running QApplication, creating one if needed."""
    return QApplication.instance() or QApplication([])


def emitted_explain_keys() -> set[str]:
    """Every literal explain key written by a search."""
    keys = set()
    for path in sorted((ROOT / "results/insights/searches").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "explain_key":
                if isinstance(node.value, ast.Constant):
                    keys.add(node.value.value)
                elif isinstance(node.value, ast.JoinedStr):
                    keys.update({"cooccurrence_with", "cooccurrence_avoid"})
    return keys


def test_every_finding_has_an_explanation_and_a_figure():
    """No detector can emit a finding without both."""
    keys = emitted_explain_keys()
    assert {"interference", "isotope_groups", "replicate_flag", "time_rate"} <= keys
    for key in keys:
        assert key in EXPLANATIONS, key
        assert key in DESIGNS, key


def test_explanations_have_three_filled_paragraphs():
    """Each explanation says how it was found, how to read it, what to check."""
    for key, e in EXPLANATIONS.items():
        assert len(e.found) > 40 and e.meaning and e.check, key
    assert explanation_for("missing", "comparison") is EXPLANATIONS["comparison"]


def particles(seed=1, r67=1.18, sample=""):
    """Particles with Pb isotopes, Ce with a CeO+ shadow, Fe/Ti and all quantities."""
    rng = random.Random(seed)
    out = []
    for i in range(500):
        e = {}
        pb207 = math.exp(rng.gauss(4, 0.7))
        pb206 = pb207 * r67 * math.exp(rng.gauss(0, 0.03))
        if rng.random() < 0.7:
            e.update({"206Pb": pb206, "207Pb": pb207})
        if rng.random() < 0.5:
            ce = math.exp(rng.gauss(4, 0.9))
            e["140Ce"] = ce
            if ce * 0.02 > 1:
                e["156Gd"] = ce * 0.02
            e["139La"] = ce * 0.5
        if rng.random() < 0.6:
            fe = math.exp(rng.gauss(3, 0.7))
            e["56Fe"] = fe
            e["48Ti"] = fe * 0.5
        if not e:
            e["27Al"] = 2.0
        out.append({"elements": e,
                    "element_mass_fg": {k: v * 0.01 for k, v in e.items()},
                    "element_diameter_nm": {k: 20 * v ** (1 / 3) for k, v in e.items()},
                    "element_moles_fmol": {k: v * 0.001 for k, v in e.items()},
                    "start_time": i * 0.02, "end_time": i * 0.02 + 0.001,
                    "source_sample": sample})
    return out


@pytest.fixture(scope="module")
def stream():
    """Two samples as one canvas stream, and its particle table."""
    parts = particles(1, 1.18, "S1") + particles(2, 1.15, "S2")
    data = {"type": "multiple_sample_data", "sample_names": ["S1", "S2"],
            "particle_data": parts}
    return parts, table_for(data, "Counts")


ELEMENTS = {
    "interference": ("140Ce", "156Gd"), "isotope": ("206Pb", "207Pb"),
    "isotope_abundance": ("206Pb", "207Pb"), "isotope_two": ("206Pb", "207Pb"),
    "isotope_track": ("206Pb", "207Pb", "56Fe"), "isotope_groups": ("206Pb", "207Pb"),
    "isotope_combo": ("206Pb", "207Pb", "56Fe"),
    "isotope_saturation": ("206Pb", "207Pb"),
    "comparison": ("56Fe",), "replicate_flag": ("56Fe", "48Ti"), "replicate_agree": ("56Fe",),
    "signature": ("140Ce",), "stoichiometry": ("56Fe", "48Ti"),
    "ratio_split": ("56Fe", "48Ti", "140Ce"), "two_kinds": ("56Fe", "48Ti"),
    "correlation": ("56Fe", "140Ce"), "cooccurrence_with": ("156Gd", "140Ce"),
    "cooccurrence_avoid": ("56Fe", "140Ce"), "rare": ("156Gd", "140Ce"), "quality": ("56Fe",),
    "distribution_two": ("56Fe",), "distribution_spread": ("56Fe",), "size": (),
    "series": (), "time_rate": (), "time_signal": (), "composition": ("56Fe", "48Ti", "140Ce"),
    "network": ("56Fe", "48Ti", "140Ce", "139La"), "outlier": ("56Fe", "140Ce"),
    "clusters": (),
}


TYPE_KEYS = ("types_overview", "particle_type")
"""Stories drawn from a type card's own definition, tested in test_insights_types."""

@pytest.mark.parametrize("key", sorted(k for k in DESIGNS
                                       if k not in TYPE_KEYS))
def test_every_design_draws(app, stream, key):
    """Each story draws without a panel error and ends with its legend."""
    from results.insights.searches.common import figure_spec
    parts, table = stream
    config = {}
    if key == "size":
        config = figure_spec("Element Mass (fg)", kind="scatter", x="total",
                             y="mass:56Fe / total")
    elif key.startswith("time"):
        config = figure_spec("Counts", kind="timeline", time_mode="signal", value="56Fe")
    facts = {}
    if key == "isotope_combo":
        facts = {"combinations": [{"name": "Pb + Fe", "when": "206Pb > 0 and 207Pb > 0 and 56Fe > 0"},
                                  {"name": "Pb only", "when": "206Pb > 0 and 207Pb > 0 and 56Fe == 0"}],
                 "combo_low": "Pb only", "combo_high": "Pb + Fe", "combo_gap": 0.02}
    if key == "isotope_saturation":
        facts = {"ratio_cut": ("206Pb", 1.0, 20.0), "ratio_top_shift": -0.04,
                 "saturation_classes": [{"name": "low", "when": "206Pb > 0 and 206Pb < 20"},
                                        {"name": "high", "when": "206Pb >= 20"}]}
    s = Suggestion("t", "r", key.split("_")[0], 0.5, "x", config=config,
                   elements=ELEMENTS[key], explain_key=key, facts=facts)
    ctx = context_from(parts, s.elements,
                       {"56Fe": {"counts": {"S1": 2.0, "S2": 2.1},
                                 "mass": {"S1": 0.02, "S2": 0.021},
                                 "d": {"S1": 17.0, "S2": 17.2}}},
                       multi_sample=True)
    spec = figure_for(s, ctx)
    assert spec is not None
    plots, caption = spec["panels"][:-1], spec["panels"][-1]
    assert (1 if key == "series" else 2) <= len(plots) <= MAX_PANELS
    assert caption["kind"] == "text" and caption["caption"]
    assert caption["text"].count("(") >= len(plots)
    assert caption["text"].startswith("**t.** r\n")
    assert "\n**(a" in caption["text"]
    assert spec["figure"]["panel_letters"]
    assert render_problems(spec, table) == []


def test_context_records_quantities_and_smallest_values():
    """The figure context sees counts, mass and size and the smallest detected values."""
    parts = particles(3, 1.18, "S")
    ctx = context_from(parts, ["56Fe"], {"56Fe": {"counts": {"S": 2.5}}})
    assert {"counts", "mass", "d"} <= ctx.quantities
    smallest = min(p["element_mass_fg"]["56Fe"] for p in parts if "56Fe" in p["element_mass_fg"])
    assert ctx.smallest[("mass", "56Fe")] == pytest.approx(smallest)
    assert limit_line(ctx, "counts", "56Fe") == {"dl_value": "2.5", "dl_label": "LOD"}
    assert limit_line(ctx, "mass", "56Fe")["dl_label"] == "Smallest detected"
    note = limits_sentence(ctx)
    assert "56Fe: LOD 2.5 net counts" in note and "smallest particle detected" in note


def test_limit_line_uses_the_highest_when_samples_differ():
    """Samples sharing a limit get its mean; differing samples get the highest and a range."""
    ctx = FigureContext(limits={("mass", "56Fe"): {"A": 0.020, "B": 0.021},
                                ("d", "56Fe"): {"A": 15.0, "B": 25.0}})
    assert limit_line(ctx, "mass", "56Fe") == {"dl_value": "0.0205", "dl_label": "MDL"}
    assert limit_line(ctx, "d", "56Fe") == {"dl_value": "25", "dl_label": "SDL (highest sample)"}
    note = limits_sentence(ctx)
    assert "MDL 0.0205 fg" in note and "SDL 15–25 nm across samples" in note
    assert "Smallest" not in note


class _Window:
    """Main-window stand-in with thresholds, a calibration and stored limits."""

    selected_isotopes = {"Fe": [55.9349], "Gd": [155.9221]}
    element_thresholds = {
        "A": {"56Fe": {"threshold": [9.0, 11.0], "background": 4.0, "LOD_MDL": [5.0, 7.0]},
              "156Gd": {"threshold": 3.0, "background": 1.0}},
        "B": {"56Fe": {"threshold": 12.0, "background": 4.0, "LOD_MDL": 8.0}},
    }
    element_limits = {"A": {"156Gd": {"MDL": 0.5}}}
    calibration = Calibration(
        {"Ionic Calibration": {"56Fe": {"zero": {"slope": 2000.0}}}}, transport_rate=0.01)

    class periodic_table_info:
        """Element densities in g/cm³."""

        @staticmethod
        def get_density_by_element(symbol):
            """Density of the pure element."""
            return {"Fe": 7.874, "Gd": 7.90}.get(symbol)

    @staticmethod
    def mass_to_diameter(mass_fg, density):
        """Sphere diameter in nm, as the main window computes it."""
        import math
        return ((6 * mass_fg * 1e-15) / (math.pi * density)) ** (1 / 3) * 1e7


def test_detection_limits_follow_the_calibration_per_sample():
    """Net LOD per sample, MDL through the calibration factor, SDL from the element density."""
    out = detection_limits(_Window(), ["A", "B"], ["56Fe", "156Gd", "207Pb"])
    fe = out["56Fe"]
    assert fe["counts"] == {"A": pytest.approx(6.0), "B": pytest.approx(8.0)}
    assert fe["mass"] == {"A": pytest.approx(6.0 / 200), "B": pytest.approx(8.0 / 200)}
    assert fe["d"]["A"] == pytest.approx(_Window.mass_to_diameter(0.03, 7.874))
    gd = out["156Gd"]
    assert gd["counts"] == {"A": pytest.approx(2.0)}
    assert gd["mass"] == {"A": pytest.approx(0.5)}
    assert "207Pb" not in out
    assert detection_limits(object(), ["A"], ["56Fe"]) == {}


def test_card_shows_details_and_figure_action(app):
    """A card with numbers and an explanation offers details and the figure."""
    s = Suggestion("156Gd looks like CeO⁺ from 140Ce", "r", "interference", 0.9,
                   "correlation_plot", elements=("140Ce", "156Gd"),
                   explain_key="interference", details=[("Particles with both", "481")])
    added = []
    card = FindingCard(s, on_add=lambda *_: None, on_figure=added.append)
    assert card._details is not None and card._details.isHidden()
    card._toggle_details()
    assert not card._details.isHidden()
    card._figure_btn.click()
    assert added == [s]


def test_story_captions_explain_without_headings():
    """Captions are plain explanations carrying the finding's numbers, with no headings."""
    s = Suggestion("156Gd looks like CeO⁺ from 140Ce", "r", "interference", 0.9,
                   "correlation_plot", elements=("140Ce", "156Gd"), explain_key="interference",
                   details=[("Median suspect/parent", "2.0 %"), ("Likely species", "CeO⁺")])
    story = interference_story(s, FigureContext())
    for _panel, caption in story:
        assert not caption.startswith(("What Insights", "How it was", "How to read", "Check"))
        assert caption[0].isupper() or caption[0].isdigit()
    assert "2.0 %" in story[1][1]


@pytest.mark.parametrize("groups, test, extra", [
    (2, "welch", {"p_format": "p"}),
    (3, "welch", {"correction": "holm", "p_format": "stars"}),
    (6, "anova", {}),
])
def test_comparison_panels_carry_a_significance_test(groups, test, extra):
    """Boxes comparing samples get Welch's t-test, Holm-corrected pairs, or ANOVA."""
    s = Suggestion("t", "r", "comparison", 0.8, "box_plot", elements=("56Fe",),
                   explain_key="comparison", details=[("Fold difference in median", "3×")])
    ctx = FigureContext(quantities={"counts", "mass"}, multi_sample=True, groups=groups)
    story = comparison_story(s, ctx)
    boxes = [p for p, _c in story if p["kind"] == "box"]
    assert len(boxes) == 1
    for box in boxes:
        assert box["test"] == test and box["test_log"]
        for key, value in extra.items():
            assert box[key] == value
    assert "log10 mass (fg)" in story[0][1]


def test_amount_panels_use_mass_only():
    """With mass calibrated, no panel reads counts or size; without it, counts stand in."""
    s = Suggestion("t", "r", "comparison", 0.8, "box_plot", elements=("56Fe",),
                   explain_key="comparison")
    full = FigureContext(quantities={"counts", "mass", "d"}, multi_sample=True, groups=2)
    for design in (comparison_story, distribution_story, outlier_story, rare_story, replicates_story):
        for panel, _c in design(s, full):
            value = str(panel.get("value") or "")
            if value and panel["kind"] not in ("bar", "combinations"):
                assert value.startswith("mass:"), (design.__name__, panel)
            assert "d:" not in value and "size (nm)" not in panel.get("title", "")
    bare = FigureContext(quantities={"counts"}, multi_sample=True, groups=2)
    box = next(p for p, _c in comparison_story(s, bare) if p["kind"] == "box")
    assert box["value"] == "56Fe" and "counts" in box["title"]


def test_single_group_has_no_test():
    """One sample has nothing to compare, so no test is attached."""
    assert significance_settings(1) == {}
    assert significance_sentence(1, "counts") == ""


def test_run_tests_on_log_values():
    """With test_log the test sees log10 of the positive values and says so."""
    import numpy as np

    from results.figure_builder.core.stats import run_tests
    rng = np.random.default_rng(1)
    a = 10 ** rng.normal(1.0, 0.2, 300)
    b = 10 ** rng.normal(1.3, 0.2, 300)
    pairs, lines = run_tests([("A", np.append(a, 0.0)), ("B", b)],
                             {"test": "welch", "test_log": True})
    assert pairs and pairs[0][2] < 1e-10
    assert "on log10 values" in lines[0] and "(n=300)" in lines[0]


def test_story_layout_fits_six_panels_and_the_legend():
    """Six panels sit in three columns above a legend sized to its text."""
    rects, caption, width, height = story_layout(6, "x" * 400)
    assert len(rects) == 6 and width > 15
    assert caption[1] == pytest.approx(rects[-1][1] + rects[-1][3])
    assert caption[1] + caption[3] == pytest.approx(1.0)


def test_caption_panel_has_no_letter(app, stream):
    """The legend is not lettered, so the plots keep a to f."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from results.figure_builder.core.engine import render
    parts, table = stream
    s = Suggestion("t", "r", "quality", 0.5, "x", elements=("56Fe",), explain_key="quality")
    spec = figure_for(s, context_from(parts, s.elements))
    fig = Figure()
    FigureCanvasAgg(fig)
    render(fig, spec, table)
    letters = sorted(t.get_text() for t in fig.texts
                     if getattr(t, "_fb_element", ("", ""))[1] == "letters")
    assert letters == [chr(ord("a") + i) for i in range(len(spec["panels"]) - 1)]


class _Scene:
    """Bare canvas scene for the panel."""

    workflow_nodes = []
    node_items = {}

    def selectedItems(self):
        """Return no selection."""
        return []


def _finished_panel(app, pool):
    """Run a panel to the end of its search over *pool*."""
    import time

    class Window:
        sample_particle_data = pool

    invalidate_context_cache()
    panel = InsightsPanel(_Scene(), Window())
    panel._set_filter(None)
    panel.show()
    end = time.time() + 60
    while time.time() < end and not (panel._worker is None and panel._ran):
        app.processEvents()
        time.sleep(0.01)
    return panel


def test_filter_shows_exactly_the_picked_type(app):
    """Picking a plot type shows that type; picking all brings everything back."""
    pool = {"liver_1": particles(1, 1.18, ""), "liver_2": particles(2, 1.18, ""),
            "kidney_1": particles(3, 1.15, ""), "kidney_2": particles(4, 1.15, "")}
    panel = _finished_panel(app, pool)
    everything = len(panel._suggestions)
    types = {s.node_type for s in panel._suggestions}
    assert len(types) > 2
    for node_type in types:
        panel._type_actions[node_type].trigger()
        assert {s.node_type for s in panel._suggestions} == {node_type}
        assert panel.current_filter() == node_type
    panel._all_action.trigger()
    assert len(panel._suggestions) == everything
    assert all(a.isEnabled() == bool(len([s for s in panel._found if shows_in(s, k)]))
               for k, a in panel._type_actions.items())
    panel._teardown()


def test_new_findings_wait_while_the_pointer_is_over_the_list(app, monkeypatch):
    """Cards do not move under the pointer; new ones wait behind a bar."""
    pool = {"S1": particles(5, 1.18, ""), "S2": particles(6, 1.15, "")}
    panel = _finished_panel(app, pool)
    shown = dict(panel._cards)
    extra = Suggestion("New finding", "r", "rare", 0.99, "heatmap_plot", elements=("56Fe",))
    monkeypatch.setattr(panel, "_pointer_over_list", lambda: True)
    panel._found.append(extra)
    panel._render(searching=True)
    assert panel._held and not panel._new_bar.isHidden()
    assert panel._cards == shown
    panel._release_held()
    assert not panel._held
    assert card_key(extra) in panel._cards
    assert all(panel._cards[k] is card for k, card in shown.items() if k in panel._cards)
    panel._teardown()


def _splitter_with_panel(total_width):
    """A splitter like the canvas dialog's: palette, canvas, then the panel."""
    from types import SimpleNamespace

    from PySide6.QtWidgets import QSplitter, QWidget

    class Panel(QWidget):
        """Stand-in carrying the panel's width settings."""
        MIN_WIDTH = InsightsPanel.MIN_WIDTH
        DEFAULT_WIDTH = InsightsPanel.DEFAULT_WIDTH
        MIN_CANVAS = InsightsPanel.MIN_CANVAS

    splitter = QSplitter()
    palette = QWidget()
    palette.setFixedWidth(240)
    splitter.addWidget(palette)
    splitter.addWidget(QWidget())
    panel = Panel()
    panel.setVisible(False)
    splitter.addWidget(panel)
    splitter.resize(total_width, 600)
    splitter.show()
    splitter.setSizes([240, total_width - 240, 0])
    dialog = SimpleNamespace(insights_panel=panel)
    return splitter, panel, insights_button(dialog, splitter), dialog


@pytest.mark.parametrize("total", [1400, 900])
def test_insights_panel_opens_at_a_usable_width(app, total):
    """The panel opens wide enough to read and leaves the canvas room."""
    splitter, panel, btn, _d = _splitter_with_panel(total)
    btn.click()
    app.processEvents()
    sizes = splitter.sizes()
    assert panel.isVisible()
    assert sizes[-1] >= panel.MIN_WIDTH
    if total >= 240 + panel.DEFAULT_WIDTH + panel.MIN_CANVAS:
        assert sizes[-1] == pytest.approx(panel.DEFAULT_WIDTH, abs=3)
    assert sizes[1] >= min(panel.MIN_CANVAS, total - 240 - panel.MIN_WIDTH) - 3
    splitter.close()


def test_insights_panel_reopens_at_its_last_width(app):
    """A width the user dragged to is restored; a sliver is not."""
    splitter, panel, btn, dialog = _splitter_with_panel(1400)
    btn.click()
    app.processEvents()
    splitter.setSizes([240, 700, 460])
    btn.click()
    assert dialog._insights_prev_w == pytest.approx(460, abs=6)
    btn.click()
    app.processEvents()
    assert splitter.sizes()[-1] == pytest.approx(460, abs=6)
    splitter.close()


def test_refresh_button_draws_without_a_font_glyph(app):
    """The refresh button has no text and paints its own arrow."""
    from PySide6.QtGui import QImage
    btn = RefreshButton()
    btn.setFixedSize(28, 28)
    assert btn.text() == ""
    image = QImage(28, 28, QImage.Format_ARGB32)
    image.fill(0)
    btn.render(image)
    painted = sum(1 for x in range(28) for y in range(28) if image.pixelColor(x, y).alpha())
    assert painted > 20


def test_new_panels_join_the_stories_when_the_data_allows(app, stream):
    """Detectability, bubble strips, sunbursts and mineral ternaries appear only with the data they need."""
    parts, table = stream
    sig = Suggestion("t", "r", "signature", 0.8, "x", elements=("140Ce",), explain_key="signature")
    plain = context_from(parts, ["140Ce"], {}, multi_sample=True)
    kinds = [p["kind"] for p, _c in signature_story(sig, plain)]
    assert not any(p.get("ptl_minor") for p, _c in signature_story(sig, plain))
    limits = {"140Ce": {"mass": {"S1": 0.02, "S2": 0.02}}}
    ctx = context_from(parts, ["140Ce"], limits, multi_sample=True)
    assert ctx.main in ("206Pb", "207Pb", "56Fe")
    story = signature_story(sig, ctx)
    checks = [p for p, _c in story if p.get("ptl_minor")]
    assert checks and checks[0]["ptl_minor"] == "140Ce" and len(story) == len(kinds) + 1
    comp = Suggestion("t", "r", "comparison", 0.8, "x", elements=("56Fe",), explain_key="comparison")
    assert any(p["kind"] == "strip" for p, _c in comparison_story(comp, ctx))
    mix = Suggestion("t", "r", "composition", 0.8, "x", elements=("56Fe", "48Ti", "140Ce"),
                     explain_key="composition")
    pies = [p for p, _c in composition_story(mix, ctx) if p["kind"] == "pie"]
    assert pies[0]["pie_mode"] == "sunburst"
    tern = [p for p, _c in composition_story(mix, ctx) if p["kind"] == "ternary"]
    assert tern[0]["a"] == "moles:56Fe" and "ilmenite" in tern[0]["tern_refs"]
    spec = figure_for(sig, ctx)
    table.detection_limits = {"140Ce": {"mass": {"S1": 0.02, "S2": 0.02}}}
    table.sample_members = {"S1": ["S1"], "S2": ["S2"]}
    assert render_problems(spec, table) == []


def test_counting_band_needs_an_isotope_ratio_of_counts_on_y():
    """The ±2σ band needs Y = isotope ratio in counts; X can be anything."""
    from results.figure_builder.charts.overlays import counting_band_fits
    assert counting_band_fits({"x": "206Pb", "y": "207Pb / 206Pb"})
    assert counting_band_fits({"x": "counts:206Pb", "y": "counts:207Pb/counts:206Pb"})
    assert counting_band_fits({"x": "56Fe", "y": "207Pb / 206Pb"})
    assert counting_band_fits({"x": "mass:206Pb", "y": "207Pb / 206Pb"})
    assert not counting_band_fits({"x": "206Pb", "y": "207Pb"})
    assert not counting_band_fits({"x": "206Pb", "y": "mass:207Pb / mass:206Pb"})


@pytest.mark.parametrize("key, elements", [
    ("isotope", ("207Pb", "206Pb")),
    ("isotope_two", ("207Pb", "206Pb")),
    ("isotope_track", ("207Pb", "206Pb", "56Fe")),
    ("isotope_groups", ("207Pb", "206Pb")),
])
def test_isotope_stories_put_the_band_where_it_means_something(app, stream, key, elements):
    """No isotope-against-isotope scatter; every band sits on ratio against denominator counts."""
    from results.figure_builder.charts.overlays import counting_band_fits
    parts, table = stream
    s = Suggestion("t", "r", "isotope", 0.8, "isotopic_ratio_plot", elements=elements,
                   explain_key=key, facts={"ratio_cut": ("206Pb", 40.0)})
    ctx = context_from(parts, list(elements), {}, multi_sample=True, groups=2)
    story = DESIGNS[key](s, ctx, 0.9146)
    scatters = [p for p, _c in story if p["kind"] == "scatter"]
    assert scatters
    for panel in scatters:
        assert "/" in panel["y"], panel
        if panel.get("poisson_band"):
            assert counting_band_fits(panel, table), panel
    assert any(p.get("poisson_band") for p in scatters)
    ratio_panels = [p for p, _c in story if p.get("value") == "207Pb / 206Pb"]
    assert ratio_panels and all("206Pb >= 40" in p["filter"] for p in ratio_panels)
    assert render_problems(figure_for(s, ctx), table) == []


def test_band_on_wrong_axes_is_left_out_with_a_note(app, stream):
    """A band asked for on isotope-against-isotope axes is skipped and explained."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from results.figure_builder.core.engine import render
    from results.figure_builder.core.spec import (
        default_spec,
        make_panel,
        normalise_spec,
    )
    _parts, table = stream
    spec = default_spec()
    spec["panels"] = [make_panel(kind="scatter", x="206Pb", y="207Pb", poisson_band=2.0,
                                 log_x=True, log_y=True, rect=[0, 0, 1, 1])]
    spec = normalise_spec(spec)
    fig = Figure()
    FigureCanvasAgg(fig)
    report = render(fig, spec, table)
    assert not report.errors
    assert any("band left out" in line for line in report.stats)


def _legend_story(stream, key="correlation", title="56Fe mass: S1 vs S2",
                  reasoning="The median 56Fe mass is 1.09x apart."):
    """A story figure over the two-sample stream, with its measured checks."""
    parts, table = stream
    s = Suggestion(title, reasoning, key.split("_")[0], 0.5, "x", elements=ELEMENTS[key],
                   explain_key=key)
    ctx = context_from(parts, s.elements, {"56Fe": {"mass": {"S1": 0.02, "S2": 0.021}}},
                       multi_sample=True, table=table)
    return figure_for(s, ctx), table


def test_legend_opens_with_the_conclusion_then_checks_then_panels(app, stream):
    """The reader meets what was found first, the verdict next, the panel notes last."""
    spec, _table = _legend_story(stream)
    paragraphs = spec["panels"][-1]["text"].split("\n")
    assert paragraphs[0] == "**56Fe mass: S1 vs S2.** The median 56Fe mass is 1.09x apart."
    assert paragraphs[1].startswith("**Checks: ") and " passed" in paragraphs[1]
    marks = [p[0] for p in paragraphs[2:] if p[:1] in "✓✗–"]
    first_panel = next(i for i, p in enumerate(paragraphs) if p.startswith("**(a"))
    assert marks and first_panel == 2 + len(marks)
    assert marks == sorted(marks, key="✗–✓".index)
    assert paragraphs[-1].startswith("**Notes.** ")


def test_legend_without_checks_goes_straight_to_the_panels(app, stream):
    """A figure that ran no check has no verdict heading."""
    parts, _table = stream
    s = Suggestion("t", "r", "quality", 0.5, "x", elements=("56Fe",), explain_key="quality")
    text = figure_for(s, context_from(parts, s.elements))["panels"][-1]["text"]
    assert "Checks" not in text and text.split("\n")[1].startswith("**(a)** ")


@pytest.mark.parametrize("key", ["cooccurrence_with", "correlation", "isotope", "stoichiometry"])
def test_legend_stays_inside_its_panel(app, stream, key):
    """Every legend line ends before the figure's edge and above its bottom."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from results.figure_builder.core.engine import render
    spec, table = _legend_story(stream, key, reasoning="What was found, in a sentence. " * 6)
    fig = Figure()
    canvas = FigureCanvasAgg(fig)
    render(fig, spec, table)
    canvas.draw()
    ax = fig.axes[-1]
    box = ax.get_window_extent()
    assert ax.texts
    for t in ax.texts:
        extent = t.get_window_extent()
        assert extent.x1 <= box.x1 + 1 and extent.y0 >= box.y0 - 1, t.get_text()


def test_check_summary_counts_each_outcome():
    """The verdict heading says how many checks passed, failed and stayed open."""
    from results.insights.evidence import Checks
    c = Checks()
    assert c.summary() == "" and c.block() == ""
    c.add(True, "holds in every replicate")
    assert c.summary() == "passed"
    c.add(True, "above the limit")
    assert c.summary() == "all 2 passed"
    c.add(None, "samples not replicated")
    c.add(False, "the interval reaches 1")
    assert c.summary() == "2 of 4 passed, 1 to read with care, 1 undecided"
    assert c.block().split("\n") == [
        "**Checks: 2 of 4 passed, 1 to read with care, 1 undecided.**",
        "✗ The interval reaches 1", "– Samples not replicated",
        "✓ Holds in every replicate", "✓ Above the limit"]
    assert c.line().startswith("Checks: ✓ holds in every replicate; ")

