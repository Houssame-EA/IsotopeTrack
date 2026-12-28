"""The line below the plot of the main window, which makes the plot higher or lower."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ui.page import CHOSEN, LEAST, MOST, Page

pytestmark = pytest.mark.usefixtures("no_errors")


def page_of(window):
    """The page with the plot, on screen."""
    window.resize(1300, 1000)
    window.show()
    QApplication.processEvents()
    return window.findChild(Page)


def drag(page, way):
    """Drag the line below the plot by some pixels."""
    grip = page._grip
    middle = grip.rect().center()
    QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=middle)
    QTest.mouseMove(grip, middle + QPoint(0, way))
    QApplication.processEvents()
    QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=grip.rect().center())
    QApplication.processEvents()


@pytest.mark.parametrize("way", (150, -120))
def test_the_plot_is_dragged_higher_and_lower(project_window, folded_panels, way):
    page, plot = page_of(project_window), project_window.plot_panel
    before = plot.height()
    drag(page, way)
    assert plot.height() == page.chosen == folded_panels[CHOSEN] == before + way
    assert project_window.plot_widget.height() < plot.height()
    assert abs(page._grip.geometry().center().y() - plot.geometry().bottom()) < 8


def test_the_height_has_limits(project_window):
    page, plot = page_of(project_window), project_window.plot_panel
    drag(page, -3000)
    assert plot.height() == LEAST
    drag(page, 9000)
    assert plot.height() == MOST


def test_a_double_click_goes_back(project_window, folded_panels):
    page, plot = page_of(project_window), project_window.plot_panel
    before = plot.height()
    drag(page, 200)
    QTest.mouseDClick(page._grip, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert plot.height() == before and folded_panels[CHOSEN] == 0


def test_the_height_stays_when_panels_views_and_samples_change(project_window):
    window = project_window
    page = page_of(window)
    drag(page, 100)
    high = window.plot_panel.height()
    window.summary_panel.fold(True)
    window.plot_panel.show_view("count")
    window.on_sample_selected(window.sample_table.item(1, 0))
    window.resize(1100, 800)
    QApplication.processEvents()
    assert window.plot_panel.height() == high


def test_a_new_window_has_the_height_of_the_last_one(new_window, folded_panels):
    folded_panels[CHOSEN] = 333
    window = new_window()
    page_of(window)
    assert window.plot_panel.height() == 333
