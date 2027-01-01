"""A long line draws only what the screen can show, and looks as if all its points were drawn."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
import pytest
from PySide6.QtWidgets import QApplication

from ui.widgets import signal_curves
from ui.widgets.long_line import FEW, LongLine, columns_of

POINTS = 200_000


@pytest.fixture
def plot():
    """An empty plot on the screen."""
    QApplication.instance() or QApplication([])
    shown = pg.PlotWidget()
    shown.resize(700, 300)
    shown.show()
    yield shown
    shown.close()
    shown.deleteLater()


def signal(gap=False):
    """Time and counts of a run with a few high points, and perhaps a time that was not measured."""
    time = np.arange(POINTS) * 1e-3
    counts = np.random.default_rng(3).poisson(4, POINTS).astype(np.float32)
    counts[::9_973] = 300
    if gap:
        counts[60_000:90_000] = np.nan
    return time, counts


def picture(plot, kind, x, y, view=None):
    """What the plot looks like with a line."""
    plot.clear()
    line = kind(x=x, y=y, pen=pg.mkPen("y"), skipFiniteCheck=True, antialias=False)
    plot.addItem(line)
    plot.setXRange(*(view or (x[0], x[-1])), padding=0)
    plot.setYRange(0, 310, padding=0)
    QApplication.processEvents()
    image = plot.grab().toImage()
    return line, np.array(image.constBits(), dtype=np.uint8).reshape(image.height(), image.width(), 4).astype(int)


@pytest.mark.parametrize("gap", [False, True])
@pytest.mark.parametrize("view", [None, (20, 130), (70.5, 71.25)])
def test_it_looks_like_a_line_of_all_points(plot, gap, view):
    time, counts = signal(gap)
    _, before = picture(plot, pg.PlotCurveItem, time, counts, view)
    line, now = picture(plot, LongLine, time, counts, view)
    assert (np.abs(now - before).max(axis=2) > 60).mean() < 0.002
    drawn = len(line._shown[0])
    assert drawn <= FEW * 701 if view is None else drawn < POINTS


def test_it_still_holds_all_points(plot):
    time, counts = signal()
    line, _ = picture(plot, LongLine, time, counts)
    assert len(line._shown[0]) < POINTS / 50
    assert np.array_equal(line.getData()[0], time) and np.array_equal(line.getData()[1], counts)
    assert line.dataBounds(0) == (time[0], time[-1]) and line.dataBounds(1) == (counts.min(), 300)


def test_zooming_in_shows_every_point(plot):
    time, counts = signal()
    line, _ = picture(plot, LongLine, time, counts, (50.0, 50.1))
    inside = (time >= 50.0) & (time <= 50.1)
    assert np.isin(time[inside], line._shown[0]).all() and len(line._shown[0]) <= inside.sum() + 2


def test_new_points_take_the_place_of_the_old_ones(plot):
    time, counts = signal()
    line, _ = picture(plot, LongLine, time, counts)
    line.setData(x=time, y=np.zeros(POINTS, dtype=np.float32))
    plot.viewport().repaint()
    assert not line._shown[1].any()


def test_a_line_that_goes_back_and_an_exported_one_are_drawn_from_all_points(plot):
    time, counts = signal()
    back, _ = picture(plot, LongLine, np.concatenate((time[:5], time[:-5])), counts)
    assert len(back._shown[0]) == POINTS
    line, _ = picture(plot, LongLine, time, counts)
    line.setExportMode(True, {"antialias": False})
    plot.viewport().repaint()
    assert len(line._shown[0]) == POINTS
    line.setExportMode(False)
    plot.viewport().repaint()
    assert len(line._shown[0]) < POINTS / 50


def test_no_column_loses_its_lowest_or_highest_point():
    rng = np.random.default_rng(5)
    x = np.sort(rng.uniform(3, 40, 20_000))
    y = rng.normal(size=20_000)
    left, right = (np.floor(25 * values + 0.4) for values in (x, columns_of(x, y, 25, 0.4)[0]))
    _, few = columns_of(x, y, 25, 0.4)
    for column in np.unique(left):
        mine, drawn = y[left == column], few[right == column]
        assert (drawn.min(), drawn.max(), drawn[0], drawn[-1]) == (mine.min(), mine.max(), mine[0], mine[-1])


def test_a_column_without_a_measured_point_stays_a_gap():
    x, y = np.arange(1000.0), np.ones(1000)
    y[300:600] = np.nan
    few_x, few_y = columns_of(x, y, 0.1)
    assert np.isnan(few_y[(few_x >= 300) & (few_x < 600)]).all()
    assert np.isfinite(few_y[(few_x < 299) | (few_x >= 600)]).all()


def test_the_points_of_the_peaks_are_prepared_once(project_window, monkeypatch):
    """Each time takes long when an isotope has many peaks."""
    plot, prepared = project_window.plot_widget, []
    whole = pg.ScatterPlotItem.updateSpots
    monkeypatch.setattr(pg.ScatterPlotItem, "updateSpots",
                        lambda self, *args, **more: (prepared.append(id(self)), whole(self, *args, **more)))
    plot.refresh()
    dots = [item for item in plot.getPlotItem().items if isinstance(item, pg.ScatterPlotItem)]
    assert dots and all(prepared.count(id(item)) == 1 for item in dots)


def test_points_wear_a_colour_that_can_be_seen_on_another_background(project_window):
    plot = project_window.plot_widget
    dots = signal_curves.add_points(plot, np.arange(3.0), np.arange(3.0), "Dots", "dots", (255, 255, 200), 5)
    colors = []
    for background in ("#ffffff", "#101010", "#ffffff"):
        plot.change_look({"background": background})
        colors.append(dots.opts["brush"].color().name())
    plot.change_look({})
    assert colors[0] == colors[2] != colors[1]
