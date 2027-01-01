"""An isotope that was removed in the main window is gone from the nodes and the figures of the canvas too."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox

from core.model import isotopes_of
from results.canvas.kinds import NODE_KINDS
from results.figures.base.particles import about_removed, isotopes
from results.figures.ternary.settings import TernarySettings
from widget.windows import release_window

GOLD = "197Au"


@pytest.fixture
def canvas(project_window, monkeypatch):
    """The canvas of a project with Ti, Fe and Au, and a function that puts a sample node with a figure on it."""
    monkeypatch.setattr("ui.results_canvas.maybe_prompt_dilution", lambda window: None)
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: None))
    window = project_window
    window.detect_particles()
    window.show_results()
    scene = window.canvas_results_dialog.canvas.scene

    def add(kind, chosen, figure="correlation_plot"):
        source = NODE_KINDS[kind](window)
        source.selected_sample, source.selected_samples = window.samples.names()[0], window.samples.names()
        source.selected_isotopes = [{"label": isotope.name, "symbol": isotope.element, "mass": isotope.mass}
                                    for isotope in isotopes_of(window.selected_isotopes) if isotope.name in chosen]
        scene.add_node(source, QPointF(0, 0))
        shown = NODE_KINDS[figure](window)
        scene.add_node(shown, QPointF(300, 0))
        scene.add_link(source, "output", shown, "input")
        return source, shown

    return window, scene, add


def choose(window, *names):
    """Choose the isotopes of the project, as in the periodic table, and wait for the canvas."""
    chosen = {}
    for isotope in isotopes_of({"Ti": [47.947947], "Fe": [55.934942], "Au": [196.966569]}):
        if isotope.name in names:
            chosen.setdefault(isotope.element, []).append(isotope.mass)
    window.handle_isotopes_selected(chosen)
    QTest.qWait(600)


@pytest.mark.parametrize("kind", ["sample_selector", "multiple_sample_selector"])
def test_the_figures_no_longer_offer_it(canvas, kind):
    """The card and every figure still had it, without any particle."""
    window, scene, add = canvas
    source, figure = add(kind, ("48Ti", "56Fe", GOLD))
    assert isotopes(figure.input_data) == ["48Ti", "56Fe", GOLD]
    choose(window, "48Ti", "56Fe")
    assert isotopes(figure.input_data) == ["48Ti", "56Fe"]
    assert "¹⁹⁷Au" not in scene.node_items[source].card_text().lines[-1]
    choose(window, "48Ti", "56Fe", GOLD)
    assert isotopes(figure.input_data) == ["48Ti", "56Fe", GOLD]


@pytest.mark.parametrize("kind", ["sample_selector", "multiple_sample_selector"])
def test_no_particles_are_left_when_all_its_isotopes_are_gone(canvas, kind):
    """A Multi-Sample node sent nothing then, and its figures went on showing the old particles."""
    window, scene, add = canvas
    source, figure = add(kind, (GOLD,))
    assert len(figure.input_data["particle_data"])
    choose(window, "48Ti", "56Fe")
    assert len(figure.input_data["particle_data"]) == 0 and isotopes(figure.input_data) == []
    assert "¹⁹⁷Au" in scene.node_items[source].card_text().warning


def test_an_open_canvas_hears_when_nothing_is_left(canvas):
    """With the last isotope that had particles the canvas was not told."""
    window, _scene, add = canvas
    _source, figure = add("sample_selector", ())
    choose(window)
    assert len(figure.input_data["particle_data"]) == 0


def test_a_ternary_does_not_offer_it_for_a_corner(canvas):
    """It stayed in the list because it was chosen before."""
    window, _scene, add = canvas
    _source, figure = add("sample_selector", ("48Ti", "56Fe", GOLD), "triangle_plot")

    def offered():
        settings = TernarySettings(figure.config, figure.input_data)
        found = {box.itemText(row) for box in settings.findChildren(QComboBox) for row in range(box.count())}
        release_window(settings)
        return found

    assert GOLD in figure.config.values() and GOLD in offered()
    choose(window, "48Ti", "56Fe")
    assert GOLD not in offered() and "56Fe" in offered()
    assert GOLD in about_removed(figure.input_data, ("48Ti", GOLD))
