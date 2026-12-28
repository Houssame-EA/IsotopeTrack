"""The help windows build a page when it is first looked at."""

import pytest
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QLabel, QListWidgetItem, QScrollBar,
                               QTabWidget, QWidget)

from tools import equations_reference, help_dialogs, tutorial
from tools.guide_content import SECTIONS
from ui.lazy_page import LazyPage


@pytest.fixture
def show():
    """Show a window and close it after the test."""
    app = QApplication.instance() or QApplication([])
    windows = []

    def _show(cls):
        window = cls()
        windows.append(window)
        window.show()
        app.processEvents()
        return window

    yield _show
    for window in windows:
        window.close()
        window.deleteLater()


def test_a_page_is_built_once_on_its_first_show():
    """Not before, and not again."""
    app = QApplication.instance() or QApplication([])
    built = []
    tabs = QTabWidget()
    for name in "AB":
        tabs.addTab(LazyPage(lambda n=name: built.append(n) or QLabel(n)), name)
    tabs.show()
    app.processEvents()
    assert built == ["A"] and not tabs.widget(1).is_built()
    for index in (1, 0, 1):
        tabs.setCurrentIndex(index)
        app.processEvents()
    assert built == ["A", "B"] and tabs.widget(1).content().isVisible()
    tabs.deleteLater()


def test_a_page_that_fails_shows_a_message():
    """The window stays usable."""
    page = LazyPage(lambda: 1 / 0)
    assert "could not be loaded" in page.content().text()
    assert page.content() is page.content()
    page.deleteLater()


def test_detection_methods_open_without_the_other_pages(show, monkeypatch):
    """Only the simulator is made at first; the other pages follow on a click."""
    built = []
    for name in ("_tab_simulator", "_tab_integration", "_tab_iterative", "_tab_watershed",
                 "_tab_coincidence", "_tab_drift", "_tab_saturation", "_tab_lut"):
        real = getattr(help_dialogs.DetectionMethodsDialog, name)
        monkeypatch.setattr(help_dialogs.DetectionMethodsDialog, name,
                            lambda self, n=name, f=real: built.append(n) or f(self))
    window = show(help_dialogs.DetectionMethodsDialog)
    assert built == ["_tab_simulator"]
    width = window.width()
    for index in (3, 1, 4, 2, 0, 3, 7):
        window.show_page(index)
        QApplication.processEvents()
        assert window._help_stack.currentIndex() == index
        assert window.width() == width
    assert sorted(built) == sorted({"_tab_simulator", "_tab_integration", "_tab_iterative",
                                    "_tab_watershed", "_tab_coincidence", "_tab_lut"})


def test_equations_are_drawn_page_by_page(show, monkeypatch):
    """The first page draws its own equations, the others wait."""
    drawn = []
    real = equations_reference.render_latex
    monkeypatch.setattr(equations_reference, "render_latex",
                        lambda latex, *a, **k: drawn.append(latex) or real(latex, *a, **k))
    window = show(help_dialogs.CalibrationMethodsDialog)
    wanted = [p for kind, p in equations_reference.TOPICS["sensitivity"] if kind == "eq"]
    assert drawn == wanted
    window.show_page(4)
    assert drawn == wanted + [p for kind, p in equations_reference.TOPICS["clustering"] if kind == "eq"]


def test_the_guide_searches_pages_that_are_not_built(show):
    """Every region can be found, and a click on a result opens its page."""
    window = show(tutorial.UserGuideDialog)
    pages = [window._tabs.widget(i) for i in range(window._tabs.count())]
    lazy = [p for p in pages if isinstance(p, LazyPage)]
    assert len(lazy) == len(SECTIONS) and not any(p.is_built() for p in lazy)
    regions = [(s["title"], p["title"], spot["id"]) for s in SECTIONS
               for p in s["pages"] for spot in p["hotspots"]]
    assert len(window._search_index) == len(regions)
    for entry, (section, page_title, spot_id) in list(zip(window._search_index, regions))[::12]:
        item = QListWidgetItem(entry["display"])
        item.setData(Qt.ItemDataRole.UserRole, entry)
        window._on_result_clicked(item)
        QApplication.processEvents()
        assert window._tabs.tabText(window._tabs.currentIndex()).replace("&&", "&") == section
        page = window._tabs.currentWidget().content()
        if isinstance(page, QTabWidget):
            page = page.currentWidget().content()
        assert page._page["title"] == page_title and page.isVisible()
        assert page._image._selected_id == spot_id


def _settle():
    for _ in range(10):
        QApplication.processEvents()


def _scrolled(page):
    """Scroll bars of a page that hide something."""
    return [bar for bar in page.findChildren(QScrollBar) if bar.isVisible() and bar.maximum() > 0]


def test_detection_methods_fit_a_laptop_screen(show):
    """No page makes the window larger, and none needs a scroll bar."""
    window = show(help_dialogs.DetectionMethodsDialog)
    window.resize(1200, 720)
    for index in range(len(window._help_nav)):
        window.show_page(index)
        _settle()
        assert (window.width(), window.height()) == (1200, 720)
        assert _scrolled(window._help_stack.widget(index)) == []
    window.show_page(3)
    window._watershed_vis._mode_combo.setCurrentIndex(1)
    _settle()
    assert _scrolled(window._help_stack.widget(3)) == []


@pytest.mark.parametrize("cls", [help_dialogs.DetectionMethodsDialog,
                                 help_dialogs.CalibrationMethodsDialog,
                                 tutorial.UserGuideDialog])
def test_a_page_opens_no_window_of_its_own(show, cls):
    """A part shown before it is in the page is a window for a moment.

    When it goes away the system brings the main window to the front, over the
    help window the user is reading.
    """
    window = show(cls)
    opened = []

    class Watch(QObject):
        """Notes every other window that opens."""

        def eventFilter(self, obj, event):
            """Look at the show events of windows."""
            if (event.type() == QEvent.Type.Show and isinstance(obj, QWidget)
                    and obj.isWindow() and obj is not window):
                opened.append(type(obj).__name__)
            return False

    watch = Watch()
    QApplication.instance().installEventFilter(watch)
    try:
        for button in getattr(window, "_help_nav", []):
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            _settle()
        for index in range(window._tabs.count() if hasattr(window, "_tabs") else 0):
            window._tabs.setCurrentIndex(index)
            _settle()
    finally:
        QApplication.instance().removeEventFilter(watch)
    assert opened == []


def test_the_simulator_shows_the_settings_of_the_method(show):
    """Alpha and sigma belong to compound Poisson, the number box to Manual."""
    simulator = show(help_dialogs.InteractiveEquationVisualizer)

    def visible():
        return {name for name, row in simulator._method_rows.items() if row.isVisible()}

    assert visible() == {"Method", "Alpha", "Single-ion σ"}
    simulator._method_combo.setCurrentIndex(1)
    simulator._manual_spin.setValue(7.0)
    simulator._run_simulation()
    assert visible() == {"Method", "Manual threshold"}
    assert simulator._threshold == 7.0 and "Threshold 7.0" in simulator._hist_key.text()


def test_sliders_and_number_boxes_move_together(show):
    """Every slider of the simulator sets its box, and follows it."""
    simulator = show(help_dialogs.InteractiveEquationVisualizer)
    simulator._alpha_sl.setValue(40)
    assert simulator._alpha_spin.value() == pytest.approx(1e-4)
    slider = simulator._dwell_spin.parentWidget().findChild(help_dialogs.QSlider)
    slider.setValue(500)
    assert simulator._dwell_spin.value() == 50.0
    simulator._dwell_spin.setValue(5000)
    assert slider.value() == slider.maximum() == 10000
    assert simulator._dwell_spin.value() == 5000


def test_the_log_histogram_has_real_counts(show):
    """The bars end at the logarithm of the counts, not at a power of ten of them."""
    simulator = show(help_dialogs.InteractiveEquationVisualizer)

    def bars():
        return next(i for i in simulator._hist_plot.getPlotItem().items
                    if isinstance(i, help_dialogs.pg.BarGraphItem)).opts["y1"]

    counts = bars()
    simulator._log_chk.setChecked(True)
    low, high = simulator._hist_plot.getPlotItem().viewRange()[1]
    assert bars().max() == pytest.approx(help_dialogs.np.log10(counts.max()))
    assert low < 0 < bars().max() < high < 4


def test_plot_text_stays_small_after_a_theme_change(show):
    """The main window's large axis text does not come back."""
    from tools.help_plot import LABEL_FONT, HelpPlot
    from tools.theme import theme
    plot = show(HelpPlot)
    plot.setLabel("left", "Counts")
    dark = theme.is_dark
    try:
        theme.toggle()
        assert theme.is_dark != dark
        for name in ("left", "bottom"):
            axis = plot.getPlotItem().getAxis(name)
            assert axis.labelStyle["font"] == LABEL_FONT and LABEL_FONT in axis.labelString()
        assert "Counts" in plot.getPlotItem().getAxis("left").labelString()
    finally:
        theme.toggle()


@pytest.mark.parametrize("method", help_dialogs.PeakIntegrationVisualizer.METHODS)
def test_the_coloured_area_follows_the_signal(show, method):
    """It starts and ends where the signal crosses the level, and never leaves the line."""
    np = help_dialogs.np
    page = show(help_dialogs.PeakIntegrationVisualizer)
    page._method_combo.setCurrentText(method)
    fill, = [i for i in page.plot.getPlotItem().items
             if isinstance(i, help_dialogs.pg.FillBetweenItem)]
    (xs, top), (_, bottom) = fill.curves[0].getData(), fill.curves[1].getData()
    signal = page._make_event(2.0, 600, "heavy")
    x = np.arange(len(signal)) * page.DWELL_US * 1e-3
    level = bottom[0]
    assert (bottom == level).all()
    assert top[0] == top[-1] == level
    np.testing.assert_allclose(top, np.maximum(np.interp(xs, x, signal), level), atol=1e-9)


@pytest.mark.parametrize("method", help_dialogs.PeakIntegrationVisualizer.METHODS)
def test_a_background_with_waves_can_be_shown(show, method):
    """The real counts are known: Background comes close, the others leave counts out, and the old way adds some."""
    from tools.help_waves import WITHOUT, wavy_event
    page = show(help_dialogs.PeakIntegrationVisualizer)
    page._method_combo.setCurrentText(method)
    page._waves_combo.setCurrentIndex(1)
    assert "really 4,000" in page._res_head.text() and WITHOUT in page._rows[-1][0].text()
    assert not page._before_card.isHidden() and not page._bg_spin.isEnabled() and not page._bg_spin.linked.isEnabled()
    errors = wavy_event().errors
    assert abs(errors["Background"]) < 0.03 < 0.1 < errors[WITHOUT]
    assert errors["Threshold"] < errors["Midpoint"] < -0.3
    page._waves_combo.setCurrentIndex(0)
    assert page._before_card.isHidden() and page._bg_spin.isEnabled() and not page._rows[-1][0].text() and "really" not in page._res_head.text()


def test_the_area_meets_the_level_between_two_dwells():
    """The crossings, a dip below the level inside the event, and the ends of the trace."""
    np = help_dialogs.np
    x = np.arange(7.0)
    xs, ys = help_dialogs._area_above(x, np.array([0, 4, 8, 0, 6, 2, 0.0]), 1, 4, 2.0)
    np.testing.assert_allclose(xs, [0, 0.5, 1, 2, 2.75, 3, 3 + 1 / 3, 4, 5, 5])
    np.testing.assert_allclose(ys, [2, 2, 4, 8, 2, 2, 2, 6, 2, 2])
    xs, ys = help_dialogs._area_above(x[:3], np.array([5, 9, 5.0]), 0, 2, 2.0)
    assert xs.tolist() == [0, 1, 2] and ys.tolist() == [5, 9, 5]
