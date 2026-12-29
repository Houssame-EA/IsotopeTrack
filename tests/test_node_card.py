"""The card of a node: short, with what is in the node, in the colours of the app."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QGraphicsSceneHoverEvent, QMainWindow

from results.canvas.kinds import NODE_KINDS
from results.canvas.node_card import MOST_CHIPS, WIDTH, CardText, NodeCard, element_part, elements_of
from results.canvas.window import CanvasResultsDialog
from tools.theme import theme


@pytest.fixture
def scene():
    app = QApplication.instance() or QApplication([])
    owner = QMainWindow()
    owner.sample_particle_data = {f"A{a}_{run}": [{"elements": {"56Fe": 1.0}}] * 3 for a in (6, 7) for run in range(1, 11)}
    owner.sample_to_folder_map = dict.fromkeys(owner.sample_particle_data, "")
    window = CanvasResultsDialog(owner)
    yield app, owner, window.canvas.scene
    window.done(0)
    window.deleteLater()
    owner.deleteLater()


def item(scene, kind, **values):
    """A node of a kind on the canvas, with these attributes."""
    _app, owner, canvas = scene
    node = NODE_KINDS[kind](owner)
    for name, value in values.items():
        setattr(node, name, value)
    canvas.add_node(node, QPointF(200, 200))
    return canvas.node_items[node]


def test_isotopes_are_put_together_by_element():
    assert elements_of(["107Ag", "197Au", "109Ag", "my signal"]) == ["Ag 107, 109", "Au 197", "my signal"]
    assert element_part([{"label": "107Ag"}, {"label": "109Ag"}]) == [("1 element, 2 isotopes", ["Ag 107, 109"])]
    assert element_part(None) == []


def test_many_samples(scene):
    names = list(scene[1].sample_particle_data)
    config = {name: {"included": True, "sum_group": name[:2]} for name in names}
    card = item(scene, "multiple_sample_selector", selected_samples=names, sample_config=config).card_text()
    assert card.summary == "2 groups from 20 samples · 60 particles"
    assert card.parts == [("Groups", ["A6 (10)", "A7 (10)"])] and not card.warning
    apart = item(scene, "multiple_sample_selector", selected_samples=names).card_text()
    assert apart.summary == "20 samples · 60 particles" and apart.parts == [("Samples", names)]


def test_one_sample_and_a_sample_that_is_gone(scene):
    one = item(scene, "sample_selector", selected_sample="A6_1", selected_isotopes=[{"label": "56Fe"}]).card_text()
    assert (one.summary, one.parts) == ("3 particles", [("Sample", ["A6_1"]), ("1 element, 1 isotope", ["Fe 56"])])
    gone = item(scene, "sample_selector", selected_sample="old").card_text()
    assert gone.warning == "Not in the project any more: old"


@pytest.mark.parametrize("kind", ["sample_selector", "multiple_sample_selector", "batch_sample_selector", "particle_filter"])
def test_a_new_node_says_what_to_do(scene, kind):
    card = item(scene, kind).card_text()
    assert "yet" in card.summary and card.hint.startswith("Double-click") and not card.parts


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_a_card_stays_small_and_has_the_colours_of_the_app(scene, mode):
    before = theme.palette.name
    theme.set_theme(mode)
    try:
        card = NodeCard()
        card.set_text(CardText("Multi-Sample", "many", [("Samples", [f"a very long name of a sample {i}" * 3 for i in range(90)])]),
                      "#2196F3")
        assert card.width() <= WIDTH and card.height() < 60 + 30 * MOST_CHIPS
        assert card.grab().toImage().pixelColor(card.width() - 12, card.height() // 2) == QColor(theme.palette.bg_secondary)
    finally:
        theme.set_theme(before)


def test_the_card_comes_after_a_moment_and_goes_with_the_mouse(scene):
    node = item(scene, "sample_selector", selected_sample="A6_1")
    node.hoverEnterEvent(QGraphicsSceneHoverEvent(QEvent.GraphicsSceneHoverEnter))
    assert node._card_timer.isActive() and node._card is None
    node.card().show()
    node.hoverLeaveEvent(QGraphicsSceneHoverEvent(QEvent.GraphicsSceneHoverLeave))
    assert not node._card_timer.isActive() and not node._card.isVisible()
