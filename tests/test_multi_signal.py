"""Signals of several isotopes and samples on one plot, and the window in which they are chosen."""
from __future__ import annotations

import pyqtgraph as pg
import pytest
from nu_run import write_run
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QColorDialog

from core.model import Isotope
from ui.dialogs.multi_signal import MultiSignalDialog
from ui.widgets.choice_list import ChoiceList
from ui.widgets.overlay import overlays, tone

TI, FE, AU = Isotope(47.94795, "Ti"), Isotope(55.93494, "Fe"), Isotope(196.96655, "Au")


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def box(app):
    """A list on screen with three entries, the second one chosen."""
    shown = ChoiceList("Isotopes", "Search…")
    shown.fill([("48Ti", "#111111", False), ("56Fe", "#222222", True), ("197Au", "#333333", False)])
    shown.resize(320, 300)
    shown.show()
    app.processEvents()
    yield shown
    shown.close()


@pytest.fixture
def window(app, tmp_path):
    from ui.main_window import MainWindow
    win = MainWindow()
    win.show()
    win.import_samples([write_run(tmp_path, name, every=60, seed=seed)
                        for seed, name in enumerate(("A", "B"))])
    win.handle_isotopes_selected({"Ti": [TI.mass], "Fe": [FE.mass], "Au": [AU.mass]})
    win.isotope_chooser.table.hide()
    win.detect_particles()
    yield win
    win.unsaved_changes = False
    win.close()


def click(box, row, from_right=None):
    """Click on a row, on its name or at a distance from its right edge."""
    place = box.list.visualItemRect(box.list.item(row))
    x = place.left() + 60 if from_right is None else place.right() - from_right
    QTest.mouseClick(box.list.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(x, place.center().y()))


def names(box):
    return [name for name, _ in box.chosen()]


def test_a_click_chooses_and_unchooses(box):
    click(box, 0)
    assert names(box) == ["48Ti", "56Fe"]
    click(box, 1)
    assert names(box) == ["48Ti"]
    box.list.setCurrentRow(2)
    QTest.keyClick(box.list, Qt.Key.Key_Space)
    assert names(box) == ["48Ti", "197Au"]


def test_a_chosen_row_has_a_tick(box, app):
    """The state is a number for the delegate, and was once compared with a name."""
    def colored(row):
        place = box.list.visualItemRect(box.list.item(row))
        image = box.list.viewport().grab(place).toImage()
        from tools.theme import theme
        accent = QColor(theme.palette.accent)
        scale = image.width() / place.width()
        return sum(abs(image.pixelColor(int(x * scale), int(place.height() / 2 * scale)).hue()
                       - accent.hue()) < 8 for x in range(11, 26))
    assert colored(1) > 3 > colored(0)


def test_the_search_leaves_rows_and_all_means_what_is_shown(box):
    """In the old window every row was gone as soon as something was typed."""
    box.search.setText("fe")
    assert [box.list.item(row).isHidden() for row in range(3)] == [True, False, True]
    box.choose_shown(False)
    box.search.setText("au")
    box.choose_shown(True)
    box.search.clear()
    assert names(box) == ["197Au"]
    assert box._count.text() == "1 of 3"


def test_a_click_on_the_color_changes_it(box, monkeypatch):
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor("#ff0000"))
    click(box, 1, from_right=18)
    assert box.chosen() == [("56Fe", "#ff0000")]


def test_colors_and_names():
    """The isotopes give the colours for one sample; tones of the samples for several."""
    one = overlays([("A", "#1f77b4")], [(TI, "#ff0000"), (FE, "#00ff00")])
    assert [(o.color, o.name) for o in one] == [("#ff0000", "⁴⁸Ti"), ("#00ff00", "⁵⁶Fe")]
    many = overlays([("A", "#1f77b4"), ("B", "#d62728")], [(FE, "#00ff00")])
    assert [(o.color, o.name) for o in many] == [("#1f77b4", "A"), ("#d62728", "B")]
    both = overlays([("A", "#1f77b4"), ("B", "#d62728")], [(TI, "#ff0000"), (FE, "#00ff00")])
    assert len({o.color for o in both}) == len({o.name for o in both}) == 4
    assert QColor(both[0].color).lightness() < QColor(both[1].color).lightness()
    assert abs(QColor(both[0].color).hue() - QColor(both[1].color).hue()) <= 2


def test_a_grey_stays_grey():
    assert QColor(tone("#7f7f7f", 0, 3)).hslSaturation() == 0


def test_the_window_starts_with_the_open_isotope_and_the_last_choice(window, monkeypatch):
    dialog = MultiSignalDialog(window)
    assert names(dialog.samples) == [window.current_sample]
    assert names(dialog.isotopes) == ["48Ti", "56Fe", "197Au"]
    dialog.isotopes.choose_shown(False)
    assert not dialog.show_button.isEnabled()
    monkeypatch.setattr("ui.dialogs.multi_signal.FEW", 2)
    window.open_isotope_named("56Fe")
    assert names(MultiSignalDialog(window).isotopes) == ["56Fe"]

    dialog.samples.choose_shown(True)
    dialog.isotopes.choose(["48Ti", "197Au"])
    assert dialog.show_button.text() == "Show 4 signals"
    again = MultiSignalDialog(window, dialog.choice())
    assert names(again.samples) == ["A", "B"] and names(again.isotopes) == ["48Ti", "197Au"]


def test_the_signals_are_drawn_with_a_line_of_the_legend_for_each_sample(window):
    window.plot_panel.show_view("count")
    window.plot_panel.show_together(overlays([("A", "#1f77b4"), ("B", "#d62728")],
                                             [(TI, "#ff0000"), (FE, "#00ff00")]))
    plot = window.plot_panel.signal_plot
    assert window.plot_panel.view == "time"
    curves = [item for item in plot.getPlotItem().items if isinstance(item, pg.PlotCurveItem) and item.name()]
    assert [curve.name() for curve in curves] == ["⁴⁸Ti A", "⁵⁶Fe A", "⁴⁸Ti B", "⁵⁶Fe B"]
    texts = [label.text for _, label in plot.legend.items]
    assert [text.replace("&nbsp; ", "").split() for text in texts[:4]] == [
        ["A", "⁴⁸Ti"], ["⁵⁶Fe"], ["B", "⁴⁸Ti"], ["⁵⁶Fe"]]
    assert plot.legend.columnCount == 2 and "Peak Maximum" in texts
    window.open_isotope_named("197Au")
    assert "Mass ¹⁹⁷Au" in [label.text for _, label in plot.legend.items]


def test_an_isotope_is_found_with_plain_numbers():
    """⁵⁶Fe was not found with 56Fe."""
    from PySide6.QtWidgets import QApplication

    from ui.widgets.choice_list import ChoiceList
    QApplication.instance() or QApplication([])
    shown = ChoiceList("Isotopes", "Search…", colored=False)
    shown.fill([("⁵⁶Fe", "#000000", False), ("¹⁹⁷Au", "#000000", False)])
    shown.search.setText("56fe")
    shown.choose_shown(True)
    assert [name for name, _ in shown.chosen()] == ["⁵⁶Fe"]
