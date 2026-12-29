"""The list of findings beside the canvas: heights, folding, and what fits on a card."""
from __future__ import annotations

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow

from results.insights.panel.card import FindingCard
from results.insights.panel.describe import describe_samples
from results.insights.panel.main import InsightsPanel
from results.insights.panel.widgets import IsotopeTile, SectionHeading
from results.insights.replicates import resolve_groups
from results.insights.scope import AnalysisScope
from results.insights.suggestion import NODE_TYPE_META, Suggestion

TEXT = "Arrivals in this sample scatter more than a steady stream would. " * 4


def finding(number, category="correlation", **own):
    """A finding with details and the usual amount of text."""
    return Suggestion(**{
        "title": f"Finding {number} about 56Fe and 48Ti", "reasoning": TEXT, "category": category,
        "confidence": 0.8, "node_type": "correlation_plot", "elements": (("56Fe", "55Mn", "63Cu", "66Zn", "60Ni", "59Co", "52Cr", "51V")[number % 8], "48Ti"),
        "details": [("Slope", "1.02")], **own})


@pytest.fixture
def panel():
    """The panel on an empty canvas, on screen."""
    from results.canvas.scene import CanvasScene
    app = QApplication.instance() or QApplication([])
    owner = QMainWindow()
    owner.sample_particle_data = {}
    shown = InsightsPanel(CanvasScene(owner), owner)
    shown._poll.stop()
    shown.resize(shown.DEFAULT_WIDTH, 700)
    shown.show()
    shown._set_filter(None)
    app.processEvents()
    yield shown
    shown._teardown()
    shown.close()
    shown.deleteLater()


def show(panel, findings):
    """List findings as if a search had found them."""
    panel._found = list(findings)
    panel._ran = {"x"}
    panel._render(force=True)
    QTest.qWait(30)
    return list(panel._cards.values())


def test_details_are_not_cut_after_the_list_was_laid_out_again(panel):
    """A card that was put back in the list kept its first height for good."""
    findings = [finding(n, "correlation" if n < 2 else "stoichiometry") for n in range(4)]
    show(panel, findings[:2])
    cards = show(panel, findings)
    for card in cards:
        card._toggle_details()
    QTest.qWait(60)
    assert len(cards) == 4 and cards[0]._details.isVisible()
    assert [card.height() for card in cards] == [card.heightForWidth(card.width()) for card in cards]


def test_a_click_on_a_heading_folds_its_cards_and_new_ones_follow(panel):
    """Data quality stays open next to it."""
    first = [finding(1), finding(2, "time", elements=(), node_type="figure_builder")]
    show(panel, first)
    headings = {h.text(): h for h in panel.findChildren(SectionHeading)}
    assert list(headings) == ["Data quality", "Correlations"]
    headings["Correlations"].click()
    cards = show(panel, [*first, finding(3)])
    assert {card.finding.title[8:9]: card.isHidden() for card in cards} == {"1": True, "2": False, "3": True}
    next(h for h in panel.findChildren(SectionHeading) if h.text() == "Correlations"
         and h.parent() is not None).click()
    assert not any(card.isHidden() for card in cards)


@pytest.mark.parametrize("node_type", NODE_TYPE_META)
def test_the_buttons_fit_the_narrowest_panel(panel, node_type):
    """Also with details, an explained figure and evidence."""
    show(panel, [finding(1, node_type=node_type)])
    card = FindingCard(finding(1, node_type=node_type), print, "sample", on_figure=print)
    card.setStyleSheet(panel.styleSheet())
    card.ensurePolished()
    margins = panel._card_layout.contentsMargins()
    assert card.minimumSizeHint().width() <= panel.MIN_WIDTH - margins.left() - margins.right()


def test_a_button_says_added_for_a_moment(panel):
    added = []
    card = FindingCard(finding(1), added.append, on_figure=added.append)
    card._add_btn.click()
    assert added == [card.finding] and card._add_btn.text() == "✓ Added"
    assert not card._add_btn.isEnabled()
    QTest.qWait(1500)
    assert card._add_btn.text() == "+ Correlation" and card._add_btn.isEnabled()


def test_a_tile_has_the_colour_of_its_kind_in_the_periodic_table(panel):
    from widget.colors import CATEGORY_COLORS
    assert IsotopeTile("140Ce")._color == CATEGORY_COLORS["lanthanide"][0]
    assert IsotopeTile("56Fe")._color == CATEGORY_COLORS["transition"][0]
    assert IsotopeTile("sum")._color == CATEGORY_COLORS["other"][0]


def test_every_sample_is_said_in_two_words():
    names = tuple("ABCDEF")
    scope = AnalysisScope(names, "all", (9,) * 6, tuple(range(6)), tuple(resolve_groups(names)))
    assert describe_samples(finding(1), scope) == "All 6 samples"
    assert describe_samples(finding(1, samples=("A", "B")), scope) == "A, B"


@pytest.mark.parametrize("category", ["correlation", "types", "time"])
def test_nothing_is_cut_in_a_narrow_panel(panel, category):
    """Long names of samples go on to the next line, and the buttons get shorter texts."""
    name = "LiqQuant_34kyrBP_TGN161DB_N136_4_2022-12-13_17h13m12s"
    about = finding(1, category, title=f"Drift in {name}", reasoning=f"Seen in {name}.", samples=(name,),
                    elements=tuple(f"{mass}Pb" for mass in range(201, 209)), node_type="concentration_comparison")
    card, = show(panel, [about])
    card._toggle_details()
    panel.resize(panel.MIN_WIDTH, 700)
    QTest.qWait(60)
    assert card.minimumSizeHint().width() <= panel._scroll.viewport().width() - 16
    assert panel._card_w.width() == panel._scroll.viewport().width()
    for button in card._texts:
        assert button.sizeHint().width() <= button.width()
    panel.resize(600, 700)
    QTest.qWait(60)
    assert card._figure_btn.text() == "Explained figure" if hasattr(card, "_figure_btn") else True
