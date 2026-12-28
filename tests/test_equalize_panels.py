"""Side-by-side and grid plots of a figure get the same data area."""

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from results.figures.histogram.node import HistogramPlotNode
from results.figures.histogram.window import HistogramWindow


@pytest.fixture(scope="module")
def app():
    """The running QApplication, created if needed."""
    return QApplication.instance() or QApplication([])


def open_window(app, samples, **settings):
    """A histogram window with a plot for each sample, the later ones with many more particles."""
    rng = np.random.default_rng(1)
    names = [f"S{place}" for place in range(samples)]
    node = HistogramPlotNode()
    node.config.update({"display_mode": "Individual Subplots", **settings})
    node.process_data({"type": "multiple_sample_data", "sample_names": names,
                       "selected_isotopes": [{"label": "56Fe"}],
                       "particle_data": [{"elements": {"56Fe": float(value)}, "source_sample": name}
                                         for place, name in enumerate(names)
                                         for value in rng.lognormal(4, 0.5, 40 * 6 ** place)]})
    window = HistogramWindow(node)
    window.resize(1100, 700)
    window.show()
    settle(app)
    return window


def settle(app):
    """Let the layout and what waits for it run."""
    for _ in range(6):
        app.processEvents()


def data_areas(window):
    """Width and height of the data area of each plot, in pixels."""
    rooms = [plot.getViewBox().sceneBoundingRect() for plot in window.pw.plots()]
    return [round(room.width()) for room in rooms], [round(room.height()) for room in rooms]


@pytest.mark.parametrize("samples, mode", [
    (2, "Individual Subplots"), (4, "Individual Subplots"), (3, "Side by Side Subplots")])
def test_all_plots_have_the_same_data_area(app, samples, mode):
    """Whatever stands at their axes, also after the window has another size."""
    window = open_window(app, samples, display_mode=mode)
    for size in ((1100, 700), (900, 600)):
        window.resize(*size)
        settle(app)
        widths, heights = data_areas(window)
        assert len(widths) == samples
        assert max(widths) - min(widths) <= 1 and max(heights) - min(heights) <= 1


def test_plots_in_a_row_share_a_range_that_holds_all_of_them(app):
    """The highest bar of every plot is inside the one y axis."""
    window = open_window(app, 3, display_mode="Side by Side Subplots")
    plots = window.pw.plots()
    tops = [item.opts["height"].max() for plot in plots for item in plot.items if hasattr(item, "opts")
            and "height" in item.opts]
    ranges = [plot.getViewBox().viewRange()[1] for plot in plots]
    assert all(ends == pytest.approx(ranges[0]) for ends in ranges)
    assert ranges[0][1] >= max(tops)


def test_typed_range_is_kept(app):
    """A range that the user typed stays as it is in all plots."""
    window = open_window(app, 3, display_mode="Side by Side Subplots", auto_y=False, y_min=10, y_max=20)
    assert all(plot.getViewBox().viewRange()[1] == pytest.approx([10, 20]) for plot in window.pw.plots())
