"""The card of a node: short, with what is in the node, in the colours of the app."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QGraphicsSceneHoverEvent, QMainWindow

from results.canvas.kinds import NODE_KINDS
from results.canvas.node_card import (
    WIDTH,
    CardText,
    NodeCard,
    different_parts,
    isotope_names,
)
from results.canvas.selector_items import runs_together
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


def test_isotopes_are_in_order_of_mass():
    assert isotope_names([{"label": "197Au"}, {"label": "56Fe"}, {"label": "107Ag"}]) == ["⁵⁶Fe", "¹⁰⁷Ag", "¹⁹⁷Au"]
    many = ["208Pb", "my signal", "109Ag", "48Ti", "107Ag", "56Fe", "47Ti"]
    assert isotope_names(many) == ["Ti", "Fe", "Ag", "Pb", "my signal"]
    assert isotope_names(None) == []


@pytest.mark.parametrize("names, short", [
    (["MTL22_MIL_30A", "MTL22_MIL_26A_FB", "MTL22_MIL_9A"], ["9A", "26A_FB", "30A"]),
    (["A10_25X", "A6_25X"], ["A6", "A10"]),
    (["snow", "snow_2"], ["snow", "snow_2"]),
    (["only_one_name"], ["only_one_name"]),
    ([], []),
])
def test_only_the_different_part_of_the_names(names, short):
    assert different_parts(names) == short


def test_many_samples(scene):
    names = list(scene[1].sample_particle_data)
    config = {name: {"included": True, "sum_group": f"{name[:2]}_25X"} for name in names}
    card = item(scene, "multiple_sample_selector", selected_samples=names, sample_config=config).card_text()
    assert (card.count, card.lines[:2], card.warning) == ("2 groups", [["A6", "A7"], "20 runs · 60 particles"], "")
    apart = item(scene, "multiple_sample_selector", selected_samples=names).card_text()
    assert apart.count == "20 samples" and apart.lines[:2] == [["A6 ×10", "A7 ×10"], "60 particles"]
    assert runs_together(["x_30A(1)", "x_9B", "x_30A(2)"]) == ["9B", "30A ×2"]


def test_one_sample_its_runs_and_a_sample_that_is_gone(scene):
    one = item(scene, "sample_selector", selected_sample="A6_1", selected_isotopes=[{"label": "56Fe"}]).card_text()
    assert (one.count, one.lines) == ("", [["A6_1"], "3 particles", ["⁵⁶Fe"]])
    runs = item(scene, "sample_selector", sum_replicates=True, replicate_samples=["A6_1", "A6_2"]).card_text()
    assert (runs.count, runs.lines[:2]) == ("2 runs", [["A6"], "6 particles"])
    assert item(scene, "sample_selector", selected_sample="old").card_text().warning == "Gone from the project: old"


@pytest.mark.parametrize("kind", ["sample_selector", "multiple_sample_selector", "batch_sample_selector", "particle_filter"])
def test_an_empty_node(scene, kind):
    card = item(scene, kind).card_text()
    assert len(card.lines) == 1 and card.lines[0].startswith("No ") and card.lines[0].endswith("yet")


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_a_card_stays_small_and_has_the_colours_of_the_app(scene, mode):
    before = theme.palette.name
    theme.set_theme(mode)
    try:
        card = NodeCard()
        names = [f"S{place}" for place in range(90)]
        card.set_text(CardText("Multi-Sample", "90 samples", [names, "a long text " * 20, ["Fe"] * 60], "gone " * 40), "#2196F3")
        assert card.width() <= WIDTH + 2 and card.height() < 100
        assert card.rows()[0].startswith("S0, S1, S2") and " +" in card.rows()[0]
        assert card.grab().toImage().pixelColor(card.width() - 5, card.height() // 2) == QColor(theme.palette.bg_secondary)
        card.set_text(CardText("Single Sample", "", [["a very long name of one sample that does not fit " * 3]]), "#2196F3")
        assert "…" in card.rows()[0] and card.width() <= WIDTH + 2
    finally:
        theme.set_theme(before)


def test_the_card_comes_after_a_moment_and_goes_with_the_mouse(scene):
    node = item(scene, "sample_selector", selected_sample="A6_1")
    node.hoverEnterEvent(QGraphicsSceneHoverEvent(QEvent.GraphicsSceneHoverEnter))
    assert node._card_timer.isActive() and node._card is None
    node.card().show()
    node.hoverLeaveEvent(QGraphicsSceneHoverEvent(QEvent.GraphicsSceneHoverLeave))
    assert not node._card_timer.isActive() and not node._card.isVisible()
