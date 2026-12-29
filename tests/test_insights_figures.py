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
from results.insights.figures.context import (
    FigureContext,
    limit_line,
)
from results.insights.figures.designs import DESIGNS
from results.insights.panel.card import FindingCard
from results.insights.panel.describe import card_key
from results.insights.panel.main import InsightsPanel
from results.insights.panel.toggle import insights_button
from results.insights.panel.widgets import RefreshButton
from results.insights.searches.isotope_ratios import QUESTIONS
from results.insights.suggestion import Suggestion, shows_in
from tests.figure_checks import table_for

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
    """A kind of finding needs its text and its figure, and there are no texts or figures without one."""
    keys = emitted_explain_keys() | {"isotope", *(key for key, _question, _weight in QUESTIONS)}
    assert keys <= set(DESIGNS) and set(DESIGNS) == set(EXPLANATIONS)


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


def test_limit_line_uses_the_highest_when_samples_differ():
    """Samples sharing a limit get its mean; differing samples get the highest and a range."""
    ctx = FigureContext(limits={("mass", "56Fe"): {"A": 0.020, "B": 0.021},
                                ("d", "56Fe"): {"A": 15.0, "B": 25.0}})
    assert limit_line(ctx, "mass", "56Fe") == {"dl_value": "0.0205", "dl_label": "MDL"}
    assert limit_line(ctx, "d", "56Fe") == {"dl_value": "25", "dl_label": "SDL (highest sample)"}
    assert limit_line(ctx, "counts", "56Fe") == {}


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


def test_counting_band_needs_an_isotope_ratio_of_counts_on_y():
    """The ±2σ band needs Y = isotope ratio in counts; X can be anything."""
    from results.figure_builder.charts.overlays import counting_band_fits
    assert counting_band_fits({"x": "206Pb", "y": "207Pb / 206Pb"})
    assert counting_band_fits({"x": "counts:206Pb", "y": "counts:207Pb/counts:206Pb"})
    assert counting_band_fits({"x": "56Fe", "y": "207Pb / 206Pb"})
    assert counting_band_fits({"x": "mass:206Pb", "y": "207Pb / 206Pb"})
    assert not counting_band_fits({"x": "206Pb", "y": "207Pb"})
    assert not counting_band_fits({"x": "206Pb", "y": "mass:207Pb / mass:206Pb"})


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
