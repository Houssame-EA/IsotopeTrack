"""The sidebar: closing it, dragging it wider, its buttons, and its place in a merged title bar."""
from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tools import window_glass
from ui import sidebar as sidebar_module
from ui.sidebar import MAX_WIDTH, MIN_WIDTH


@pytest.fixture
def new_window(tmp_path, monkeypatch):
    """Makes main windows that are on screen, with settings of their own."""
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    path = str(tmp_path / "settings.ini")
    monkeypatch.setattr(sidebar_module, "_settings", lambda: QSettings(path, QSettings.Format.IniFormat))
    windows = []

    def make():
        windows.append(MainWindow())
        windows[-1].resize(1200, 800)
        windows[-1].show()
        app.processEvents()
        return windows[-1]

    yield make
    for window in windows:
        window.unsaved_changes = False
        window.close()


@pytest.fixture
def window(new_window):
    return new_window()


def happens(condition):
    """Whether something becomes true within three seconds."""
    end = time.monotonic() + 3
    while not condition() and time.monotonic() < end:
        QTest.qWait(10)
    return condition()


def slide(window, start):
    """Do something that opens or closes the sidebar, and wait until it has done so."""
    done = []
    window.sidebar.sliding.connect(done.append)
    start()
    assert done == [True] and not window.plot_widget.updatesEnabled()
    assert happens(lambda: done == [True, False])
    assert window.plot_widget.updatesEnabled()
    window.sidebar.sliding.disconnect(done.append)


def drag(sidebar, by):
    """Drag the edge of the sidebar to the right."""
    grip = sidebar._grip
    start = QPoint(0, 100)
    QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(grip, start + QPoint(by, 0))
    QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=start)
    QApplication.processEvents()


def test_it_closes_opens_and_stays_as_it_was_for_the_next_window(window, new_window):
    sidebar = window.sidebar
    slide(window, sidebar.toggle_button.click)
    assert not sidebar.is_open
    assert not sidebar.body.isVisible() and not sidebar.toggle_button.isVisible()
    assert sidebar._strip.isVisible() and not sidebar._grip.isVisible()
    other = new_window()
    assert happens(lambda: not other.sidebar.is_open and not other.sidebar.body.isVisible())
    slide(window, lambda: QTest.mouseClick(sidebar._strip, Qt.MouseButton.LeftButton))
    assert sidebar.is_open and sidebar.body.isVisible() and sidebar.body.width() == sidebar.open_width
    assert sidebar._grip.isVisible() and not sidebar._strip.isVisible()
    assert new_window().sidebar.is_open


def test_turning_round_half_way(window):
    sidebar = window.sidebar
    sidebar.toggle()
    assert happens(lambda: 0 < sidebar.body.width() < sidebar.open_width)
    slide_ends = []
    sidebar.sliding.connect(slide_ends.append)
    sidebar.toggle()
    assert happens(lambda: False in slide_ends)
    assert sidebar.is_open and sidebar.body.isVisible() and sidebar.body.width() == sidebar.open_width


def test_its_edge_is_dragged_within_limits_and_the_width_is_remembered(window, new_window):
    sidebar = window.sidebar
    before = sidebar.open_width
    drag(sidebar, 70)
    assert sidebar.open_width == sidebar.body.width() == before + 70
    assert new_window().sidebar.open_width == before + 70
    drag(sidebar, 900)
    assert sidebar.open_width == MAX_WIDTH
    drag(sidebar, -900)
    assert sidebar.open_width == sidebar.body.width() == MIN_WIDTH
    slide(window, sidebar.toggle)
    slide(window, sidebar.toggle)
    assert sidebar.body.width() == MIN_WIDTH


def test_a_width_that_is_no_number_is_not_used(new_window):
    sidebar_module._settings().setValue("ui/sidebar_width", "wide")
    assert new_window().sidebar.open_width == sidebar_module.USUAL_WIDTH


def test_opening_a_project_leaves_the_sidebar_as_it_is(window, tmp_path):
    """It took the width and the state of the project, but did not show them.

    With a closed sidebar the next click did nothing then, and the width jumped
    when the window got another size.
    """
    from save_export.fast_project_io import save_project_v2
    window.data_by_sample["A"] = {}
    save_project_v2(tmp_path / "wide_and_open.itproj", window)
    drag(window.sidebar, 60)
    width = window.sidebar.open_width
    slide(window, window.sidebar.toggle)
    assert window.project_manager.load_project(str(tmp_path / "wide_and_open.itproj"))
    assert not window.sidebar.is_open and not window.sidebar.body.isVisible()
    slide(window, window.sidebar.toggle)
    window.resize(1100, 700)
    QApplication.processEvents()
    assert window.sidebar.body.isVisible() and window.sidebar.body.width() == width


def test_the_results_button_stands_out_until_the_results_are_opened(window):
    button = window.sidebar.buttons["Results"]
    window.results_canvas.mark()
    assert not button.styleSheet() and not window.results_canvas.is_outdated
    window.sample_detected_peaks["A"] = {"56Fe": [{}]}
    window.results_canvas.mark(["A"])
    assert "background" in button.styleSheet() and "update" in button.toolTip()
    window.apply_theme()
    assert "background" in button.styleSheet()
    assert window.results_canvas.take_changed() == {"A"}
    assert not button.styleSheet() and not button.toolTip()


def test_the_button_moves_into_a_merged_title_bar(new_window, monkeypatch):
    """As on macOS: it lies next to the buttons of the window, also while the sidebar is closed."""
    def glass(window, _dark):
        window._glass_unified = True
        return True

    monkeypatch.setattr(window_glass, "apply", glass)
    monkeypatch.setattr(window_glass, "window_buttons_geometry", lambda _window: (69.0, 14.0))
    window = new_window()
    assert happens(lambda: window._title is not None)
    sidebar, button = window.sidebar, window.sidebar.toggle_button
    assert button.parent() is window.centralWidget() and button.pos() == QPoint(81, 0)
    assert not sidebar._header.isVisible()
    assert window._title.text() == window.windowTitle()
    window.take_project_file("/projects/Soil.itproj")
    assert "Soil" in window._title.text()
    slide(window, sidebar.toggle)
    assert button.isVisible() and not sidebar.body.isVisible()
    slide(window, button.click)
    assert sidebar.body.isVisible()


def test_plain_widgets_keep_their_style_sheets(window):
    """A signal that is connected to a method of a plain widget takes the background from all of them."""
    slide(window, window.sidebar.toggle)
    drag(window.sidebar, 10)
    plain = QWidget()
    plain.setStyleSheet("QWidget { background-color: red; }")
    plain.ensurePolished()
    assert plain.testAttribute(Qt.WidgetAttribute.WA_StyledBackground)
