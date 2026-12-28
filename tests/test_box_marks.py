"""The box plot draws the lines and markers of all boxes with a few items."""

import numpy as np
import pyqtgraph as pg
import pytest

from results.figures.box_plot import shapes


@pytest.fixture
def plot(qapp):
    """An empty plot."""
    return pg.PlotItem()


@pytest.fixture(scope="module")
def qapp():
    """The Qt application."""
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _values(count=40, seed=1):
    return np.random.default_rng(seed).lognormal(3, 1, count).tolist()


def _draw(plot, shape, boxes, **cfg):
    shapes.draw_shapes(plot, [shapes.Values(x, 0.8, np.array(_values(seed=x)), "#3B82F6", ("sample", f"S{x}"))
                              for x in range(boxes)], {"plot_shape": shape, **cfg})


def test_lines_and_markers_are_shared(plot):
    """Ten boxes keep one body each, but share their lines, outliers and means."""
    _draw(plot, "Box Plot (Traditional)", 10)
    bodies = [i for i in plot.items if isinstance(i, shapes.Surface)]
    assert len(bodies) == 10
    assert len(plot.items) == 10 + 2 + 2


@pytest.mark.parametrize("shape", shapes.SHAPES)
def test_item_count_does_not_multiply(plot, shape):
    """More boxes add only their coloured bodies, never lines or markers."""
    _draw(plot, shape, 4)
    four = len(plot.items)
    other = pg.PlotItem()
    _draw(other, shape, 8)
    assert len(other.items) - four <= 4 * 3


def test_whiskers_median_and_mean_are_where_they_belong(plot):
    """The joined lines hold the median, whiskers and caps of each box."""
    _draw(plot, "Box Plot (Traditional)", 3)
    lines = [i for i in plot.items if isinstance(i, pg.PlotDataItem)]
    whiskers, median = (np.array(i.getData()).T.reshape(-1, 2, 2) for i in lines)
    assert len(median) == 3 and len(whiskers) == 12
    for x in range(3):
        v = np.array(_values(seed=x))
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        low, high = max(q1 - 1.5 * (q3 - q1), v.min()), min(q3 + 1.5 * (q3 - q1), v.max())
        assert median[x].tolist() == [[x - 0.4, med], [x + 0.4, med]]
        mine = whiskers[4 * x:4 * x + 4]
        assert mine[0].tolist() == [[x, q1], [x, low]]
        assert mine[2].tolist() == [[x, q3], [x, high]]
        assert set(mine[1][:, 1]) == {low} and set(mine[3][:, 1]) == {high}
    means = [i for i in plot.items if isinstance(i, pg.ScatterPlotItem)][-1]
    assert means.data["y"].tolist() == [np.mean(_values(seed=x)) for x in range(3)]


def test_box_is_drawn_over_its_violin(plot):
    """In the overlay the narrow box stays above the violin and its lines."""
    _draw(plot, "Box + Violin (Overlay)", 3)
    kinds = [type(i).__name__ for i in plot.items]
    assert kinds[:6] == ["Surface"] * 6 and "Surface" not in kinds[6:]
    widths = [i.path().boundingRect().width() for i in plot.items[:6]]
    assert all(box < violin for violin, box in zip(widths[::2], widths[1::2]))


def test_every_body_can_still_be_recoloured(plot):
    """Each box keeps the sample it stands for, used by the double-click colour editor."""
    _draw(plot, "Box Plot (Traditional)", 3)
    bodies = [i for i in plot.items if isinstance(i, shapes.Surface)]
    assert [b.colored_by for b in bodies] == [("sample_colors", f"S{x}") for x in range(3)]


def test_lines_that_are_not_finite_are_left_out(plot):
    """One bad value does not hide the lines of the other boxes."""
    marks = shapes.Marks(plot)
    marks.add_line((0, 1), (np.nan, 1.0))
    marks.add_line((1, 2), (3.0, 4.0))
    marks.flush()
    assert len(plot.items) == 1
    assert np.array(plot.items[0].getData()).tolist() == [[1, 2], [3, 4]]
