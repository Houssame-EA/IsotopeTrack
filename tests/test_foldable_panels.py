"""The panels of the main window that a click on their title hides."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ui.widgets.foldable import FOLDED, OPEN, was_folded

pytestmark = pytest.mark.usefixtures("no_errors")

NAMES = ("summary", "detection", "results")


def click(panel):
    """Click on the title of a panel."""
    title = getattr(panel, "_title", None)
    place = QPoint(40, 12)
    QTest.mouseClick(panel if title is None else title, Qt.MouseButton.LeftButton, pos=place)


@pytest.mark.parametrize("name", NAMES)
def test_a_click_on_the_title_hides_the_panel(project_window, name):
    window = project_window
    window.detect_particles()
    window.resize(1500, 1900)
    window.show()
    QApplication.processEvents()
    panel = getattr(window, f"{name}_panel")
    before, plot = panel.height(), window.plot_panel.height()
    click(panel)
    QApplication.processEvents()
    assert was_folded(name) and panel.height() < 60 < before
    assert window.plot_panel.height() > plot + (before - panel.height()) / 2
    window.on_sample_selected(window.sample_table.item(1, 0))
    window.detect_particles()
    QApplication.processEvents()
    assert panel.height() < 60
    click(panel)
    QApplication.processEvents()
    assert not was_folded(name) and abs(panel.height() - before) <= 2


def test_only_a_click_on_the_title_counts(project_window):
    window = project_window
    window.show()
    QApplication.processEvents()
    panel = window.detection_panel
    QTest.mouseClick(panel, Qt.MouseButton.LeftButton, pos=QPoint(panel.width() - 20, 12))
    QTest.mouseClick(panel, Qt.MouseButton.LeftButton, pos=QPoint(6, panel.height() - 6))
    QTest.mouseClick(panel, Qt.MouseButton.RightButton, pos=QPoint(40, 12))
    assert not panel.folded and panel.title().startswith(OPEN)
    click(panel)
    assert panel.folded and panel.title().startswith(FOLDED)


def test_the_tab_of_the_results_stays_while_they_are_hidden(project_window):
    window = project_window
    window.detect_particles()
    window.show()
    results = window.results_panel
    results.particles_tab.click()
    click(results)
    assert results.peaks_table.isHidden() and results.particles_table.isHidden()
    click(results)
    assert results.peaks_table.isHidden() and not results.particles_table.isHidden()


def test_a_new_window_starts_like_the_last_one(new_window, folded_panels):
    folded_panels.update({"panels/folded/summary": True, "panels/folded/results": True})
    window = new_window()
    assert window.summary_panel.folded and not window.detection_panel.folded
    assert window.results_panel.peaks_table.isHidden()
    window.summary_panel.fold(False)
    assert not window.summary_panel.label.isHidden()
