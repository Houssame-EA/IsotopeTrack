"""What the user changes about the look of a plot stays, whatever is drawn next."""
from __future__ import annotations

import json

import pyqtgraph as pg
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QWidget

from tools.theme import theme
from utils.pyqtgraph_patches import apply_pyqtgraph_patches
from utils.unit import ExportUnits, units
from widget import plot_look, plot_settings
from widget.plot_settings import PlotSettingsDialog
from widget.plot_tools import part_at

pytestmark = pytest.mark.usefixtures("no_errors")

IRON, GOLD = "⁵⁶Fe", "¹⁹⁷Au"


@pytest.fixture
def window(project_window):
    """Two detected samples, on the iron of the first one, in the light theme."""
    before = theme.palette.name
    theme.set_theme("light")
    project_window.detect_particles()
    yield project_window
    theme.set_theme(before)


@pytest.fixture
def plot(window):
    return window.plot_widget


@pytest.fixture
def settings(plot):
    dialog = PlotSettingsDialog(plot, plot.window())
    yield dialog
    dialog.deleteLater()


def legend(plot):
    return [label.text for _, label in plot.getPlotItem().legend.items]


def line(plot, part="Mass {isotope}"):
    return next(item for item in plot._parts() if plot.part_of(item) == part)


def typed(field, text):
    field.setText(text)
    field.textEdited.emit(text)


def pick(field, color):
    field.show_color(color)
    field.picked.emit(color)


def show_other(window):
    """Open the other sample and another isotope."""
    window.sample_table.open(window.samples.names()[1])
    window.open_isotope_named("197Au")


def test_the_look_stays_for_other_samples_and_isotopes(window, plot, settings):
    """The fonts, the grid and the colours were gone as soon as another sample was opened."""
    settings.sizes["size"].setValue(14)
    settings.x_grid.setChecked(True)
    pick(settings.background._field, "#fffbe6")
    row = settings.parts["Mass {isotope}"]
    pick(row.color, "#8e24aa")
    row.size_box.setValue(2.5)
    settings.parts["Peak Maximum"].style_box.setCurrentText("Star")
    settings.accept()
    show_other(window)
    axis = plot.getPlotItem().getAxis("bottom")
    assert axis.style["tickFont"].pointSizeF() == 14 and axis.labelStyle["font-size"] == "14pt"
    assert axis.grid and not plot.getPlotItem().getAxis("left").grid
    assert plot.backgroundBrush().color().name() == "#fffbe6"
    pen = line(plot).opts["pen"]
    assert (pen.color().name(), pen.widthF()) == ("#8e24aa", 2.5)
    assert line(plot, "Peak Maximum").opts["symbol"] == "star"
    window.detect_particles()
    assert line(plot).opts["pen"].color().name() == "#8e24aa"


def test_the_look_stays_for_the_next_start(window, plot, settings, kept_looks):
    settings.sizes["legend_size"].setValue(11)
    assert not kept_looks
    settings.accept()
    assert json.loads(kept_looks["plot_look/time"]) == {"legend_size": 11}
    plot_look._kept.clear()
    show_other(window)
    assert plot.look["legend_size"] == 11


def test_cancel_and_back_to_default(window, plot, settings, kept_looks):
    usual = line(plot).opts["pen"].color().name()
    pick(settings.parts["Mass {isotope}"].color, "#123456")
    assert line(plot).opts["pen"].color().name() == "#123456"
    settings.reject()
    assert line(plot).opts["pen"].color().name() == usual and plot.changes == {} and not kept_looks
    again = PlotSettingsDialog(plot, plot.window())
    pick(again.parts["Mass {isotope}"].color, "#123456")
    again.parts["Integrated points"].shown.setChecked(False)
    again.reset_button.click()
    again.accept()
    assert plot.changes == {} and line(plot).opts["pen"].color().name() == usual
    assert line(plot, "Integrated points").isVisible() and "Integrated points" in legend(plot)


def test_the_title_changes_with_the_sample_and_the_isotope(window, plot, settings):
    first, second = window.samples.names()
    typed(settings.title, f"{IRON} in {first}")
    show_other(window)
    assert plot.getPlotItem().titleLabel.text == f"{GOLD} in {second}"
    typed(settings.title, "")
    assert not plot.getPlotItem().titleLabel.isVisible()


def test_the_name_of_a_line(window, plot, settings):
    """A name with the isotope in it is for all isotopes, another one for this isotope alone."""
    row = settings.parts["Mass {isotope}"]
    typed(row.name, f"{IRON} signal")
    window.open_isotope_named("197Au")
    assert legend(plot)[0] == f"{GOLD} signal"
    window.open_isotope_named("56Fe")
    typed(row.name, "Iron")
    assert legend(plot)[0] == "Iron"
    window.open_isotope_named("197Au")
    assert legend(plot)[0] == f"Mass {GOLD}"
    typed(settings.parts["Background Level"].name, "Background")
    window.open_isotope_named("56Fe")
    assert legend(plot)[:2] == ["Iron", "Background"]


def test_the_name_of_an_axis(window, plot, settings):
    typed(settings.axes["left"], "Signal")
    show_other(window)
    axis = plot.getPlotItem().getAxis("left")
    assert axis.labelText == "Signal"
    apply_pyqtgraph_patches()
    units.set(ExportUnits(number_format="scientific"))
    assert axis.tickStrings([100, 200], 1.0, 100) == ["1×10²", "2×10²"]
    typed(settings.axes["left"], "")
    assert axis.labelText == "Counts" and plot.changes == {}


def test_hidden_points_stay_hidden(window, plot, settings):
    settings.parts["Integrated points"].shown.setChecked(False)
    show_other(window)
    assert not line(plot, "Integrated points").isVisible() and "Integrated points" not in legend(plot)
    settings.legend.setChecked(False)
    show_other(window)
    assert not plot.getPlotItem().legend.isVisible()


def test_a_signal_has_one_colour_before_and_after_detection(window, plot, settings):
    pick(settings.parts["Mass {isotope}"].color, "#8e24aa")
    window.sample_detected_peaks[window.current_sample].pop("56Fe")
    window.show_open_sample()
    assert legend(plot) == [f"Raw Signal {IRON}"]
    assert line(plot, "Raw Signal {isotope}").opts["pen"].color().name() == "#8e24aa"


def test_the_colours_of_the_theme_until_the_user_chooses(window, plot, settings):
    """OK without a change made a dark plot white with black texts."""
    theme.set_theme("dark")
    settings.accept()
    assert plot.backgroundBrush().color().name() == theme.palette.plot_bg.lower()
    pick(settings.background._field, "#ffffff")
    theme.set_theme("light")
    theme.set_theme("dark")
    assert plot.backgroundBrush().color().name() == "#ffffff"
    settings.background._back.click()
    assert plot.backgroundBrush().color().name() == theme.palette.plot_bg.lower()


def test_the_grid_has_the_colour_and_style_of_the_user(plot, settings):
    """They could be chosen but were not used."""
    settings.x_grid.setChecked(True)
    pick(settings.grid_color._field, "#00aa00")
    settings.grid_style.setCurrentText("Dash")
    pen = plot.getPlotItem().getAxis("bottom").tickPen()
    assert (pen.color().name(), pen.style()) == ("#00aa00", plot_look.LINE_STYLES["Dash"])


def test_the_views_of_the_main_window_look_the_same(window, plot, settings):
    settings.family.setCurrentText(settings.family.itemText(settings.family.count() - 1))
    family = settings.family.currentText()
    for view in ("count", "spectrum"):
        window.plot_panel.show_view(view)
        other = getattr(window.plot_panel, f"{view}_plot")
        assert family in other.getPlotItem().getAxis("left").labelStyle["font-family"]


def test_a_bar_keeps_its_colour(window, monkeypatch, kept_looks):
    window.plot_panel.show_view("count")
    plot = window.plot_panel.count_plot
    plot.change_look({"bars": {"56Fe": "#123456"}}, keep=True)
    window.open_isotope_named("197Au")
    colors = {bar["label"]: bar["bar_item"].opts["brush"].color().name() for bar in plot._bar_meta}
    assert colors["56Fe"] == "#123456" and "56Fe" in kept_looks["plot_look/time"]


def test_saved_settings_that_cannot_be_read(kept_looks):
    kept_looks["plot_look/time"] = "no json"
    assert plot_look.changes_of("time") == {}
    kept_looks["plot_look/calibration"] = json.dumps({"size": "big", "bold": False, "unknown": 1, "color": "#123456"})
    assert plot_look.changes_of("calibration") == {"bold": False, "color": "#123456"}


def test_what_is_under_the_mouse(plot, monkeypatch):
    inside = plot.getPlotItem()
    asked = []
    monkeypatch.setattr(plot_settings.PlotSettingsDialog, "exec", lambda dialog: asked.append(dialog.focusWidget()))
    QApplication.processEvents()
    left = inside.getAxis("left")
    assert part_at(plot, left.mapRectToScene(left.boundingRect()).center()) == "left"
    view = inside.getViewBox()
    peak = line(plot, "Peak Maximum")
    x, y = (values[0] for values in peak.getData()[:2])
    assert part_at(plot, view.mapViewToScene(QPointF(x, y))) == "Peak Maximum"
    for part in ("title", "left", "bottom", "legend", "background", "Peak Maximum", None):
        plot_settings.open_plot_settings(plot, part)
    assert len(asked) == 7


def test_a_plot_without_a_kind_keeps_its_look_for_itself(kept_looks):
    from tools.help_plot import HelpPlot
    first, second = HelpPlot(), HelpPlot()
    first.change_look({"x_grid": True}, keep=True)
    assert first.look["x_grid"] and not second.look["x_grid"] and not kept_looks


def test_the_plot_of_a_calibration(kept_looks):
    from widget.calibration_plot import CalibrationPlotWidget
    plot = CalibrationPlotWidget()
    plot.setLabel("left", "Signal [cps]")
    plot.setTitle("Iron")
    plot.update_plot([1, 2, 3], [2, 4, 6], [0, 0, 0], y_fit=[2, 4, 6],
                     fit_stats={"slope": 2, "intercept": 0, "r_squared": 1})
    plot.change_look({"lines": {"Fit": {"color": "#00aa00", "width": 3.0, "style": "Dash"}}})
    assert plot._fit_line.opts["pen"].widthF() == 3
    theme.set_theme("dark" if theme.palette.name == "light" else "light")
    assert pg.mkPen(plot._scatter_included.opts["pen"]).color().name() == theme.palette.plot_bg.lower()
    assert plot.getPlotItem().getAxis("left").labelText == "Signal [cps]"


@pytest.mark.parametrize("title_kind", [None, "time"])
def test_no_part_of_the_window_is_left_outside(window, title_kind):
    """The title of a plot without one had no parent: Python freed it at a random moment, which could crash."""
    from widget.custom_plot_widget import StyledPlotWidget
    plot = StyledPlotWidget()
    plot.title_kind = title_kind
    plot.plot([1, 2], [1, 2], name="Fit")
    dialog = PlotSettingsDialog(plot, window)
    parts = [dialog, *dialog.findChildren(QWidget)]
    held = [widget for part in parts for widget in vars(part).values() if isinstance(widget, QWidget)]
    assert [widget for widget in held if widget.parentWidget() is None and widget not in (dialog, plot)] == []
    assert dialog.title.isHidden() == (title_kind is None)
    dialog.deleteLater()
    plot.deleteLater()
