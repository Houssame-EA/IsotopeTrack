"""What all figures of the results canvas share."""

import gc
import weakref

import numpy as np
import pyqtgraph as pg
import pytest
from PySide6.QtWidgets import QApplication, QCheckBox, QMenu

from results.canvas.figure_windows import FigureView, restore_figures, saved_figures
from results.figures.base import cuts, export
from results.figures.base.cut_box import CutBox
from results.figures.base.settings import SettingsWindow
from results.figures.base.window import FORMAT, QUANTITIES, FigureWindow
from results.figures.catalog import FIGURES

ISOTOPES = ("27Al", "48Ti", "56Fe")
OWN = {kind: figure for kind, figure in FIGURES.items() if issubclass(figure.window, FigureWindow)}
PLOTS = ("histogram_plot", "element_bar_chart_plot", "box_plot", "correlation_plot", "isotopic_ratio_plot",
         "molar_ratio_plot")


@pytest.fixture(scope="module")
def app():
    """The running QApplication, created if needed."""
    return QApplication.instance() or QApplication([])


def particles():
    """Two samples whose particles hold three isotopes."""
    rng = np.random.default_rng(3)
    made = []
    for sample in ("Soil", "Rain"):
        for iron in rng.lognormal(5, 0.6, 60):
            held = dict(zip(ISOTOPES, (float(iron * part) for part in (0.5, 0.2, 1.0))))
            made.append({"elements": held, "source_sample": sample,
                         "element_mass_fg": {name: value / 20 for name, value in held.items()},
                         "element_moles_fmol": {name: value / 900 for name, value in held.items()}})
    return {"type": "multiple_sample_data", "sample_names": ["Soil", "Rain"], "particle_data": made,
            "selected_isotopes": [{"label": name} for name in ISOTOPES]}


def open_figure(kind, **settings):
    """The window of a figure with these settings."""
    node = OWN[kind].node()
    node.process_data(particles())
    node.config.update(settings)
    window = OWN[kind].window(node, None)
    window.show()
    QApplication.processEvents()
    return window


def test_there_are_fourteen_figures():
    assert len(OWN) == 14


@pytest.mark.parametrize("kind", OWN)
def test_every_figure_draws_and_draws_again(app, kind, caplog):
    """A figure that cannot be drawn logs an error; it keeps its line of text after a change."""
    window = open_figure(kind)
    assert window.info.text()
    window.node.config["font_size"] = 9
    window.node.configuration_changed.emit()
    QApplication.processEvents()
    assert window.info.text()
    assert not [entry for entry in caplog.records if entry.levelname == "ERROR"]


@pytest.mark.parametrize("scope", [FORMAT, QUANTITIES])
@pytest.mark.parametrize("kind", OWN)
def test_settings_windows_give_back_what_they_show(app, kind, scope):
    """Without a change, Done keeps every setting; ``show_median`` is the older name of the median line."""
    window = open_figure(kind)
    settings = window._settings_window(scope)
    assert isinstance(settings, SettingsWindow)
    chosen, before = settings.collect(), {**settings.DEFAULTS, **window.node.config}
    assert chosen
    changed = {key: (before[key], value) for key, value in chosen.items()
               if isinstance(value, (bool, int, float, str)) and before.get(key) not in (value, None, "")}
    changed.pop("show_median", None)
    assert not changed


@pytest.mark.parametrize("kind", OWN)
def test_the_right_click_menu_opens(app, kind):
    window = open_figure(kind)
    menu = QMenu()
    window._fill_menu(menu, window._drawing().rect().center())
    assert menu.actions()


def test_figures_come_back_from_a_project(app):
    """The settings of each figure are kept, not those of the node."""
    figure = OWN["histogram_plot"]
    node, other = figure.node(), figure.node()
    node._figures = [FigureView(node, figure.window, None, {"font_size": size}) for size in (9, 22)]
    restore_figures(other, figure.window, None, saved_figures(node))
    assert [view.config["font_size"] for view in other._figures] == [9, 22]


@pytest.mark.parametrize("kind", PLOTS)
def test_old_plots_are_freed_at_once(app, kind):
    """Nothing on a plot holds the plot: else Python frees it at a random moment, which can crash."""
    window = open_figure(kind)
    old = [weakref.ref(plot) for plot in window.pw.plots()]
    assert old
    gc.disable()
    try:
        window._refresh()
        QApplication.processEvents()
        assert not [plot for plot in old if plot() is not None]
    finally:
        gc.enable()


# ── A part left out of the y axis ──────────────────────────────────────


def test_cuts_are_sorted_and_do_not_overlap():
    config = {"broken_y_enabled": True, "broken_y_cuts": [[60, 90], [10, 30], [20, 40], [50, 45]]}
    assert cuts.cuts_of(config) == [(10, 30), (60, 90)]
    assert cuts.cuts_of({**config, "log_y": True}) == [] == cuts.cuts_of({**config, "broken_y_enabled": False})


def test_a_cut_gives_one_panel_for_each_part(app):
    """The lowest panel begins at 0, the uppermost holds the highest bar, and only one has a name."""
    window = open_figure("element_bar_chart_plot", broken_y_enabled=True, broken_y_cuts=[[10, 40]])
    panels = sorted(window.pw.plots(), key=lambda plot: plot.getViewBox().viewRange()[1])
    (low, end), (start, high) = (panel.getViewBox().viewRange()[1] for panel in panels)
    assert low == 0 and 10 <= end < 11 and 39 < start <= 40 and high > 60
    assert sum(bool(panel.getAxis("left").labelText) for panel in panels) == 1
    assert [panel.getAxis("bottom").isVisible() for panel in panels] == [True, False]


def test_only_bars_that_end_in_the_cut_are_torn(app):
    """A stack that goes on above the cut is not."""
    plot = pg.PlotItem()
    plot.addItem(pg.BarGraphItem(x=[0, 1, 2], height=[5, 20, 20], width=1))
    plot.addItem(pg.BarGraphItem(x=[2], y0=[20], height=[50], width=1))
    before = len(plot.items)
    cuts._tear_bars(plot, (10, 40), 0, "#FFFFFF")
    line = plot.items[-1]
    assert len(plot.items) == before + 2 and np.allclose(line.getData()[0], [0.47, 1.53])


def test_the_box_of_the_cuts_gives_back_what_it_shows(app):
    log = QCheckBox()
    part = CutBox({"broken_y_enabled": True, "broken_y_cuts": [[5.0, 9.0], [20.0, 30.0]]}, log)
    box = part.build()
    assert part.collect() == {"broken_y_enabled": True, "broken_y_cuts": [[5.0, 9.0], [20.0, 30.0]]}
    part._remove(part._cuts[0][0])
    assert part.collect()["broken_y_cuts"] == [[20.0, 30.0]]
    log.setChecked(True)
    assert box.layout().itemAt(0).widget().isEnabled() is False


# ── The export ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("kind, start", [(export.SVG, b"<?xml"), (export.PDF, b"%PDF")])
def test_a_plot_is_saved_as_a_drawing(app, tmp_path, kind, start):
    """The round marks of the legend, too."""
    window, path = open_figure("isotopic_ratio_plot"), tmp_path / "figure"
    export._VectorExporter(window.pw.scene()).export(str(path), pg.mkColor("w"), kind)
    assert path.read_bytes().startswith(start) and path.stat().st_size > 5000


def picture_of(window, monkeypatch, tmp_path, background):
    """Save a figure as the user does, and give its pixels as red, green, blue and opacity."""
    from PIL import Image
    path = tmp_path / f"{background}.png"
    collect = export.ExportDialog.collect

    def choose(dialog):
        dialog.format.setCurrentText(export.PNG)
        dialog.background.setCurrentText(background)
        return collect(dialog)

    monkeypatch.setattr(export.ExportDialog, "exec", lambda dialog: dialog.DialogCode.Accepted)
    monkeypatch.setattr(export.ExportDialog, "collect", choose)
    monkeypatch.setattr(export.QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(export.QMessageBox, "information", lambda *a: None)
    window._export_figure()
    monkeypatch.setattr(export.ExportDialog, "collect", collect)
    return np.asarray(Image.open(path).convert("RGBA")).astype(int)


@pytest.mark.parametrize("kind", ["isotopic_ratio_plot", "pie_chart_plot"])
def test_the_background_of_a_saved_figure(app, monkeypatch, tmp_path, kind):
    """On black, the black texts could not be seen. The figure on the screen stays as it was."""
    window = open_figure(kind)
    before = dict(window.node.config), window._view()
    light = {}
    for background in (export.CLEAR, export.WHITE, export.BLACK):
        pixels = picture_of(window, monkeypatch, tmp_path, background)
        light[background] = (pixels[..., :3].min(axis=-1) > 190).mean()
        assert (pixels[..., 3] == 0).mean() > 0.5 if background == export.CLEAR else (pixels[..., 3] == 255).all()
    assert 0.002 < light[export.BLACK] < 0.3 and light[export.WHITE] > 0.5
    assert dict(window.node.config) == before[0]
    assert np.allclose([place[-1] for place in window._view()], [place[-1] for place in before[1]])


def test_boxes_behind_texts_have_the_colour_of_the_figure():
    """They were always white, so that the white texts of a dark figure could not be read in them."""
    from results.figures.base.grounds import behind_text, ink_on
    from utils.contrast import contrast
    dark, light = {"bg_color": "#101010"}, {}
    assert behind_text(dark, 190).getRgb() == (16, 16, 16, 190) and behind_text(light, 235).getRgb() == (255, 255, 255, 235)
    assert ink_on(light, "#1F2937").name() == "#1f2937"
    assert contrast(ink_on(dark, "#1F2937"), "#101010") > 3 and round(contrast("#000000", "#ffffff")) == 21
