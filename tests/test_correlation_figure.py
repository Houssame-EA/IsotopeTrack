"""The canvas correlation figure: fitted line and r box, colour bar and saturation check.

The fitted line, r and n are written in a box in the top-left corner of the
plot, like the Figure Builder's legend; the colour scale stands beside it;
saturation is judged on counts whatever is plotted.
"""

import numpy as np
import pyqtgraph as pg
import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

import utils.unit as unit_mod
from utils.unit import ExportUnits
from core.model import ParticleTable
from results.figures.base.fonts import font_of
from results.figures.base.scatters import ColorBar
from results.figures.base.values import not_saturated
from results.figures.correlation import trends
from results.figures.correlation.data import Points
from results.figures.correlation.node import CorrelationPlotNode
from results.figures.correlation.window import CorrelationWindow


@pytest.fixture(scope="module")
def qapp():
    """The Qt application."""
    return QApplication.instance() or QApplication([])


def test_equation_reads_like_the_figure_builder():
    """Both log axes give a power law; a linear fit reads y = ax + b."""
    assert trends.equation(0.4, 5.124, True, True) == "y = 1.33×10<sup>5</sup>·x<sup>0.4</sup>"
    assert trends.equation(2.0, -1.5, False, False) == "y = 2x − 1.5"
    assert trends.equation(2.0, 0.5, False, True) == "log y = 2x + 0.5"


def test_stats_line_follows_the_toggles():
    """The equation follows the trend line toggle and r the correlation toggle."""
    points = Points(np.array([1.0, 2.0, 3.0, 4.0]), np.array([2.0, 4.1, 5.9, 8.0]))
    both = trends.about_line(points, {})
    assert both.startswith("y = ") and "r = 1.000" in both and "n = 4" in both
    only_r = trends.about_line(points, {"show_trendline": False})
    assert only_r.startswith("r = ")
    assert trends.about_line(points, {"show_trendline": False, "show_correlation": False}) == ""


def test_saturation_is_judged_on_counts_not_on_mass():
    """A 50 000 fg particle of 2 000 counts is not saturated; one of 20 000 counts is."""
    particles = ParticleTable.from_dicts([
        {"elements": {"56Fe": 2000.0, "28Si": 5.0}, "element_mass_fg": {"56Fe": 50000.0, "28Si": 10.0}},
        {"elements": {"56Fe": 20000.0, "28Si": 9.0}, "element_mass_fg": {"56Fe": 300.0, "28Si": 20.0}}])
    chosen = {"filter_saturated": True, "saturation_threshold": 10000}
    assert not_saturated(particles, chosen).tolist() == [True, False]
    assert not_saturated(particles, {}).tolist() == [True, True]


def test_box_and_colour_bar_are_pinned_to_the_plot(qapp):
    """Big masses in ag are all drawn, with the box and colour bar in the plot's corners.

    A Mac in dark mode writes text in white when no colour is set, which was
    not seen on the white plot.
    """
    unit_mod.units.set(ExportUnits(mass_unit="ag"))
    rng = np.random.default_rng(1)
    parts = [{"source_sample": "S", "elements": {"24Mg": 50.0, "28Si": 40.0, "27Al": 30.0},
              "element_mass_fg": {"24Mg": float(m), "28Si": float(m) * 0.8, "27Al": float(a)}}
             for m, a in zip(rng.lognormal(8, 0.4, 60), rng.lognormal(7, 0.4, 60))]
    node = CorrelationPlotNode()
    node.config.update({"x_element": "24Mg", "y_element": "28Si", "color_element": "27Al",
                        "data_type_display": "Element Mass (fg)", "log_x": True, "log_y": True})
    node.process_data({"type": "sample_data", "particle_data": parts})
    usual, white = qapp.palette(), QPalette()
    white.setColor(QPalette.ColorRole.Text, QColor("white"))
    qapp.setPalette(white)
    dlg = CorrelationWindow(node)
    qapp.setPalette(usual)
    plot = dlg.pw.plots()[0]
    boxes = [item for item in plot.getViewBox().childItems() if isinstance(item, pg.TextItem)]
    assert boxes and "n = 60" in boxes[0].toHtml()
    assert boxes[0].textItem.defaultTextColor() == QColor(font_of(node.config).color)
    assert any(isinstance(item, ColorBar) for item in dlg.pw.ci.items)
    assert "(ag)" in plot.getAxis("bottom").labelText
    assert not plot.getAxis("bottom").autoSIPrefix
    dlg.close()
