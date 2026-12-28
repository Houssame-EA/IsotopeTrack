"""Fixes found by opening every canvas figure in many settings.

Heatmap log scale and cell text, histogram settings in the chosen units,
readable log axes, pie labels that do not overlap, and crowded tick labels.
"""

import numpy as np
import pytest
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.text import Text

import utils.unit as unit_mod
from utils.unit import ExportUnits


def test_heatmap_log_scale_reads_real_values():
    """The log colour scale spans the values themselves, and ignores empty cells."""
    from results.figures.base.color_bars import color_scale, log_tick
    scale = color_scale(np.array([[np.nan, 120.0], [800.0, 3000.0]]), log=True)
    assert scale.vmin == 120.0 and scale.vmax == 3000.0
    empty = color_scale(np.array([[np.nan, 0.0]]), log=True)
    assert 0 < empty.vmin < empty.vmax
    assert log_tick(200.0) == "200"
    assert log_tick(0.05) == "0.05"
    assert log_tick(2e5) == "$\\mathregular{2\\times10^{5}}$"
    assert log_tick(1e5) == "$\\mathregular{10^{5}}$"
    assert log_tick(3e-5) == "$\\mathregular{3\\times10^{-5}}$"


def _table(values, scale, colormap):
    """A table of coloured cells in a small figure."""
    from results.figures.base.tables import CellTable
    figure = Figure(figsize=(4, 3), dpi=100)
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_subplot()
    rows, columns = ({place: str(place) for place in range(size)} for size in values.shape)
    return canvas, axes, CellTable(axes, values, rows, list(columns.values()), {"font_size": 18}, scale, colormap)


def test_heatmap_cell_numbers_fit_their_cells():
    """Long cell text with its range shrinks until every cell's text fits inside the cell."""
    from matplotlib.colors import Normalize
    from results.figures.heatmap.data import number_text
    canvas, axes, table = _table(np.ones((3, 4)), Normalize(0, 1), "Greens")
    table.write_numbers({(row, column): "416889\n(188853–519731)" for row in range(3) for column in range(4)}, 18)
    canvas.draw()
    renderer = canvas.get_renderer()
    numbers = [text for text in axes.get_children() if isinstance(text, Text) and "416889" in text.get_text()]
    (left, _), (right, _) = axes.transData.transform([(0, 0), (1, 0)])
    assert len(numbers) == 12
    assert all(Text.get_window_extent(text, renderer).width <= abs(right - left) for text in numbers)
    assert len({text.get_fontsize() for text in numbers}) == 1
    assert number_text(0.0042) == "0.0042"
    assert number_text(1500.4) == "1500"


def test_heatmap_cell_text_reads_on_its_colour():
    """Pale cells get black text and dark cells white, on a log scale too."""
    from matplotlib.colors import LogNorm
    _, axes, table = _table(np.array([[600.0, 30000.0]]), LogNorm(500, 30000), "Greens")
    table.write_numbers({(0, 0): "pale", (0, 1): "dark"})
    colors = {text.get_text(): text.get_color() for text in axes.get_children() if isinstance(text, Text)}
    assert colors["pale"] == "black" and colors["dark"] == "white"


def test_histogram_settings_follow_the_units():
    """A 20 fg bin width is 0.02 pg on a pg histogram; counts are left alone."""
    unit_mod.units.set(ExportUnits(mass_unit="pg"))
    assert unit_mod.units.setting_for(20, "Element Mass (fg)") == pytest.approx(0.02)
    assert unit_mod.units.setting_for(20, "Counts") == 20
    assert unit_mod.units.saved_for(0.02, "Element Mass (fg)") == pytest.approx(20.0)


def test_detection_limit_line_follows_the_units():
    """A typed detection limit is drawn in the chosen unit."""
    import pyqtgraph as pg
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from results.figures.base.axes import as_it_is
    from results.figures.base.marks import add_limit
    unit_mod.units.set(ExportUnits(mass_unit="pg"))
    pi = pg.PlotItem()
    add_limit(pi, {"show_det_limit": True, "det_limit_value": 500.0}, as_it_is, "Element Mass (fg)")
    lines = [i for i in pi.items if isinstance(i, pg.InfiniteLine)]
    assert lines and lines[0].value() == pytest.approx(0.5)


def test_log_axis_labels_are_thinned():
    """Between two powers of ten only 1, 2 and 5 keep a label."""
    from utils.pyqtgraph_patches import thin_log_labels
    values = np.log10([20, 30, 40, 50, 60, 70, 80, 90, 100])
    strings = [str(v) for v in range(9)]
    kept = [s for s in thin_log_labels(values, strings) if s]
    assert kept == ["0", "3", "8"]
    assert thin_log_labels(values[:3], strings[:3]) == strings[:3]


def test_log_axis_never_applies_an_si_factor():
    """A log axis over big values shows no (x1e+12) factor."""
    import pyqtgraph as pg
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from utils.pyqtgraph_patches import apply_pyqtgraph_patches
    apply_pyqtgraph_patches()
    axis = pg.AxisItem("bottom")
    axis.setLabel("Mass")
    axis.setLogMode(True)
    axis.setRange(10, 14)
    assert axis.autoSIPrefixScale == 1.0


@pytest.mark.parametrize("count", [1, 7, 30])
@pytest.mark.parametrize("pies", [1, 3])
def test_pie_labels_do_not_overlap(count, pies):
    """Labels of small slices bunched together do not touch, nor do they cover the pie."""
    from results.figures.base.pies import Pie, PieDrawing, Slice
    figure = Figure(figsize=(9, 6), dpi=100)
    FigureCanvasAgg(figure)
    slices = [Slice(f"El{i}", f"El{i}", 60 if i == 0 else 40 / count, [f"{i} P", f"{i}%"], "red") for i in range(count)]
    drawing = PieDrawing(figure, [Pie(str(k), f"Pie {k}", slices) for k in range(pies)], {"font_size": 8})
    drawing.lay_out()
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    boxes = [Text.get_window_extent(label, renderer) for label in drawing.movable]
    assert len(boxes) == count * pies
    assert not any(one.overlaps(other) for i, one in enumerate(boxes) for other in boxes[i + 1:])
    for axes in figure.axes:
        middle, edge = axes.transData.transform([(0, 0), (0.98, 0)])
        for box in boxes:
            nearest = np.clip(middle, (box.x0, box.y0), (box.x1, box.y1))
            assert np.hypot(*(nearest - middle)) >= edge[0] - middle[0]


def test_crowded_names_are_slanted():
    """Names that do not fit next to each other are slanted, which takes more height."""
    from PySide6.QtWidgets import QApplication
    import pyqtgraph as pg
    from results.figures.base.axes import new_axes
    app = QApplication.instance() or QApplication([])
    heights = []
    for name in ("Mg", "Mg of the chrysotile"):
        area = pg.GraphicsLayoutWidget()
        area.resize(600, 400)
        plot = area.addPlot(axisItems=new_axes([name] * 12))
        plot.setXRange(-0.5, 11.5, padding=0)
        area.show()
        app.processEvents()
        area.grab()
        heights.append(plot.getAxis("bottom").needed)
        area.close()
    assert heights[1] > 2 * heights[0]
