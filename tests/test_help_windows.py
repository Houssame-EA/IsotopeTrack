"""The help windows build a page when it is first looked at."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QListWidgetItem, QTabWidget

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
    for name in ("_tab_simulator", "_tab_integration", "_tab_iterative", "_tab_watershed", "_tab_lut"):
        real = getattr(help_dialogs.DetectionMethodsDialog, name)
        monkeypatch.setattr(help_dialogs.DetectionMethodsDialog, name,
                            lambda self, n=name, f=real: built.append(n) or f(self))
    window = show(help_dialogs.DetectionMethodsDialog)
    assert built == ["_tab_simulator"]
    width = window.width()
    for index in (3, 1, 4, 2, 0, 3):
        window.show_page(index)
        QApplication.processEvents()
        assert window._help_stack.currentIndex() == index
        assert window.width() == width
    assert sorted(built) == sorted({"_tab_simulator", "_tab_integration", "_tab_iterative",
                                    "_tab_watershed", "_tab_lut"})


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
        assert window._tabs.tabText(window._tabs.currentIndex()) == section
        page = window._tabs.currentWidget().content()
        if isinstance(page, QTabWidget):
            page = page.currentWidget().content()
        assert page._page["title"] == page_title and page.isVisible()
        assert page._image._selected_id == spot_id
