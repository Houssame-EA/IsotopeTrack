"""The window of a figure that is drawn with pyqtgraph."""

import logging
import math
from functools import partial

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QScrollArea

from results.figures.base.axes import new_axes
from results.figures.base.bars import BarNumbers, data_ends
from results.figures.base.cuts import cuts_of, draw_with_cuts, warn_of_hidden
from results.figures.base.export import export_plots
from results.figures.base.legends import LegendRow, add_legend
from results.figures.base.names import count_of, get_display_name
from results.figures.base.palette import get_sample_color
from results.figures.base.plot_canvas import EnhancedGraphicsLayoutWidget
from results.figures.base.scatters import ColorBar
from results.figures.base.window import (
    MOUSE_MODES,
    QUANTITIES,
    FigureWindow,
    file_name,
)
from widget.windows import clear_plot_layout

_itk_log = logging.getLogger("IsotopeTrack.results.figures.base.plot_window")

FREE_RANGES = ("auto_x", "auto_y")
"""The settings with which an axis follows the data."""

SAMPLES, ISOTOPES = "samples", "isotopes"
"""What a click on the legend can hide."""

MOST_COLUMNS = 4
"""Most plots next to each other, unless all of them are in one row."""

LEAST_DATA, LEAST_IN_ROW = (130, 100), 100
"""Smallest width and height of the data area of one of several plots, and its width when all are in one row.

They are in pixels. The drawing scrolls when the window is too small for them.
"""

MOST_MISSING = 3
"""Most samples that are named when there is nothing to show of them."""

LEAST_NAME = 22
"""Smallest width for a name below a plot, in pixels."""

BESIDE = 90
"""About the width of the numbers beside a plot, in pixels."""


class PlotWindow(FigureWindow):
    """A figure window whose plots are drawn with pyqtgraph, on ``pw``.

    :meth:`_draw` adds the plots to the empty drawing area with
    :meth:`_add_plot` and :meth:`_add_sample_plots`. When there is nothing to
    show, it writes why with :meth:`_show_message`.

    A click on the legend can hide samples or isotopes. The names of those that
    are hidden stand in ``hidden``; they are forgotten when the window closes.
    """

    RESET_HINT = "Reset plot ranges to automatic view."

    def __init__(self, node, parent_window=None):
        pg.setConfigOptions(antialias=True, useOpenGL=False, background="w", foreground="k")
        self.hidden = {SAMPLES: set(), ISOTOPES: set()}
        self._about = {}
        self._mouse_mode = MOUSE_MODES[0]
        super().__init__(node, parent_window)

    # ── The drawing area ───────────────────────────────────────────────

    def _build_canvas(self):
        self.pw = self._make_canvas()
        self.pw.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pw.customContextMenuRequested.connect(self._ctx_menu)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.pw)
        return scroll

    def _make_canvas(self):
        """Make the widget that holds the plots."""
        return EnhancedGraphicsLayoutWidget()

    def _drawing(self):
        return self.pw

    def _refresh(self):
        try:
            clear_plot_layout(self.pw)
            self.pw.setMinimumSize(0, 0)
            self.pw.least = (0, 0)
            self._about = {}
            self.pw.setBackground(self._background())
            self.info.setText("")
            self._draw(self.node.config)
            self._show_missing()
            self._hide_plot_menus()
            self._set_mouse_mode(self._mouse_mode)
        except Exception:
            _itk_log.exception("%s could not be drawn", type(self).__name__)

    def _background(self):
        """The colour behind the plots."""
        return self.node.config.get("bg_color") or "#FFFFFF"

    def _show_message(self, text, plot=None):
        """Write a text in the middle of an empty plot.

        Args:
            text (str): The text.
            plot (pg.PlotItem | None): The plot, or None for the whole drawing area.
        """
        plot = plot or self.pw.addPlot()
        message = pg.TextItem(text, anchor=(0.5, 0.5), color="gray")
        plot.addItem(message, ignoreBounds=True)
        message.setPos(0.5, 0.5)
        plot.setRange(xRange=(0, 1), yRange=(0, 1))
        plot.hideAxis("left")
        plot.hideAxis("bottom")

    def _hide_plot_menus(self):
        """Turn off the menus that pyqtgraph gives every plot; the figure has one of its own."""
        for plot in self.pw.plots():
            plot.setMenuEnabled(False)

    # ── The plots ──────────────────────────────────────────────────────

    def _add_plot(self, draw, about=None, row=0, column=0, cut=True, names=None):
        """Add a plot, or one for each part of the y axis when a part is left out of it.

        Args:
            draw (callable): ``draw(plot, top)`` draws the data and the axes.
                *top* tells whether it is the uppermost plot, which has the
                legend, the title and the texts.
            about (str | None): The sample or isotope that the plot is about,
                for the right-click menu.
            row (int): Its row, below a legend that is above the plots.
            column (int): Its column.
            cut (bool): Whether the user can leave out a part of the y axis.
            names (list[str] | None): The names of what stands at 0, 1, 2 and so
                on of the x axis, when it does not have numbers.

        Returns:
            list[pg.PlotItem]: The plot, or those of the parts from the lowest.
        """
        plots = draw_with_cuts(self.pw, cuts_of(self.node.config) if cut else [], draw, lambda: new_axes(names),
                               row + 1, column, self._background())
        for plot in plots:
            self._about[plot] = about
            for side in ("left", "bottom"):
                plot.getAxis(side).geometryChanged.connect(self.pw.even_out_soon)
        return plots

    def _add_plots(self, names, draw, one_row=False, one_scale=False, cut=True, below=None):
        """Add a plot for each sample or isotope, all with a data area of the same size.

        Args:
            names (Iterable[str]): What has a plot.
            draw (callable): ``draw(plot, top, name)`` draws the data and the
                axes, see :meth:`_add_plot`.
            one_row (bool): Whether all plots are in one row, with one y axis.
            one_scale (bool): Whether the y axes of a grid of plots are the same too.
            cut (bool): Whether the user can leave out a part of the y axis.
            below (callable | None): Gives the names below the plot of a sample
                or isotope, when its x axis does not have numbers.
        """
        names = list(names)
        written = {name: below(name) if below else None for name in names}
        least = max([LEAST_IN_ROW if one_row else LEAST_DATA[0],
                     *(LEAST_NAME * len(texts) for texts in written.values() if texts)])
        columns = len(names) if one_row else self._columns_for(len(names), least + BESIDE)
        cells = {}
        for place, name in enumerate(names):
            cell = divmod(place, columns)
            cells[cell] = self._add_plot(lambda plot, top, name=name: draw(plot, top, name), name, *cell, cut,
                                         written[name])
        self._name_axes_once(cells, one_row, one_row or one_scale)
        if one_row or one_scale:
            self._share_y([plots[0] for plots in cells.values() if len(plots) == 1])
        self.pw.least = least, LEAST_DATA[1]
        self.pw.even_out()

    def _columns_for(self, count, least):
        """How many plots stand next to each other, in a grid that is as high as it is wide.

        Args:
            count (int): Number of plots.
            least (float): Smallest width of a plot with its numbers, in pixels.
        """
        fitting = max(1, int((self.MIN_SIZE[0] - 2 * self.MARGIN) // least))
        return min(MOST_COLUMNS, fitting, math.ceil(math.sqrt(count)))

    @staticmethod
    def _name_axes_once(cells, one_row, one_scale):
        """Leave out the names of axes that a plot next to them has too, unless the user typed them.

        Args:
            cells (dict): ``(row, column)`` → the plots there.
            one_row (bool): Whether all plots are in one row.
            one_scale (bool): Whether all have the same y axis.
        """
        lowest = {column: row for row, column in sorted(cells)}
        rows = lowest[0] + 1
        with_name = [rows // 2] if rows > 2 else range(rows)
        middle = len(cells) // 2 if one_row and len(cells) > MOST_COLUMNS else None
        for (row, column), plots in cells.items():
            for plot in plots:
                left, bottom = plot.getAxis("left"), plot.getAxis("bottom")
                left.leave_out(name=column > 0 or row not in with_name, numbers=one_scale and column > 0)
                below = cells[lowest[column], column][0].getAxis("bottom")
                bottom.leave_out(name=row < lowest[column] or middle not in (None, column),
                                 numbers=below is not bottom and getattr(bottom, "names", 0) == getattr(below, "names", 1))

    def _share_y(self, plots):
        """Give plots one y axis, which holds the data of all of them."""
        if len(plots) < 2:
            return
        numbers = any(isinstance(item, BarNumbers) for plot in plots for item in plot.items)
        ends = [found for found in map(data_ends, plots) if found]
        for plot in plots[1:]:
            plot.setYLink(plots[0])
        if self._value("auto_y") and ends:
            plots[0].setYRange(min(low for low, _ in ends), max(high for _, high in ends),
                               padding=0.12 if numbers else 0.05)

    def _need_width(self, pixels):
        """Let the drawing scroll when the window is narrower than this.

        Args:
            pixels (float): The width.
        """
        self.pw.setMinimumWidth(max(self.pw.minimumWidth(), int(pixels)))

    def _add_legend(self, entries, on_click=None):
        """Add a legend above all plots.

        Args:
            entries (Iterable[Entry]): Its entries.
            on_click (callable | None): Called with the ``key`` of an entry
                that is clicked.
        """
        legend = LegendRow()
        legend.add_entries(entries, self.node.config, on_click)
        self.pw.ci.addItem(legend, row=0, col=0, colspan=max(1, self.pw.ci.layout.columnCount()))
        self.pw.even_out()

    def _add_legend_at(self, plot, entries, on_click=None):
        """Add a legend in the corner of a plot, or above it when a part of its y axis is left out.

        Args:
            plot (pg.PlotItem): The plot.
            entries (Iterable[Entry]): Its entries.
            on_click (callable | None): See :meth:`_add_legend`.
        """
        if cuts_of(self.node.config):
            self._add_legend(entries, on_click)
        else:
            add_legend(plot, self.node.config, entries, on_click)

    def _add_color_bar(self, scale, title):
        """Add the colours of the dots beside all plots.

        Args:
            scale (ColorScale): The colours; none are added when all dots have the same.
            title (str): What the colours stand for, which can be HTML.
        """
        if scale:
            layout = self.pw.ci.layout
            self.pw.ci.addItem(ColorBar(scale, title, self.node.config), row=1, col=layout.columnCount(),
                               rowspan=max(1, layout.rowCount() - 1))
            self.pw.even_out()

    def _shown_name(self, sample):
        """What a sample is called in the figure."""
        return get_display_name(sample, self.node.config)

    def _sample_color(self, sample):
        """The colour of a sample, which stays the same whatever else is shown."""
        names = self._sample_names()
        return get_sample_color(sample, names.index(sample) if sample in names else 0, self.node.config)

    def _show_about(self, found, *parts):
        """Write what the figure shows in the line of text.

        Args:
            found (Collection[str]): The samples of which something is shown.
            *parts (str): What the figure tells about them; empty ones are left out.
        """
        self._show_info(count_of(len(found), "sample") if self._is_multi() else "", *parts, self._about_missing(found))

    def _about_missing(self, found):
        """What the user has to know about the samples of which nothing is shown.

        Args:
            found (Iterable[str]): The samples of which something is shown.
        """
        missing = [self._shown_name(name) for name in self._sample_names() if name not in found]
        if len(missing) > MOST_MISSING:
            missing = [*missing[:MOST_MISSING], f"{len(missing) - MOST_MISSING} more samples"]
        return f"nothing to show of {', '.join(missing)}" if missing else ""

    def _in_order(self, names):
        """The samples in the order that the user chose; those without a place in it come last."""
        chosen = [name for name in self.node.config.get("sample_order") or [] if name in names]
        return chosen + [name for name in names if name not in chosen]

    def _settings_used(self, scope):
        """Tell the user when the part left out of the y axis hides a value."""
        if scope == QUANTITIES:
            warn_of_hidden(self.pw.plots(), cuts_of(self.node.config), self)

    # ── What the user hides ────────────────────────────────────────────

    def _hide_or_show(self, kind, name):
        """Hide a sample or an isotope, or show it again.

        Args:
            kind (str): ``SAMPLES`` or ``ISOTOPES``.
            name (str): The sample or isotope.
        """
        self.hidden[kind] ^= {name}
        self._refresh()

    def _show_all(self, kind):
        """Show the samples or isotopes that are hidden."""
        self.hidden[kind].clear()
        self._refresh()

    def _add_show_all(self, menu):
        """Add what brings back the samples and isotopes that are hidden, when there are any."""
        hidden = [kind for kind, names in self.hidden.items() if names]
        if hidden:
            menu.addSeparator()
        for kind in hidden:
            menu.addAction(f"Show all {kind}").triggered.connect(lambda _, kind=kind: self._show_all(kind))

    # ── What the user does with the plots ──────────────────────────────

    def _add_plot_export(self, menu, place):
        """Add the export of the plot that was clicked, when there are several.

        Args:
            menu (QMenu): Where it goes.
            place (QPoint): Where the user clicked in the drawing.
        """
        plot, about = self._shown_at(place)
        export = None
        if about is not None:
            export = partial(self._export_plot, plot, f"{self.EXPORT_NAME}_{file_name(about)}")
        self._add_subplot_export(menu, export, (
            "Choose a display mode with subplots and right-click a plot to export only that one."))

    def _shown_at(self, place):
        """The plot at a place in the drawing area, and what it is about.

        Args:
            place (QPoint): The place.

        Returns:
            tuple: The plot and the sample or isotope that it is about; None for
            both between the plots, and for the second one when the plot is
            about all of them.
        """
        plot = self.pw.plot_at(self.pw.mapToScene(place))
        return plot, self._about.get(plot)

    def _set_mouse_mode(self, mode):
        self._mouse_mode = mode
        for plot in self.pw.plots():
            plot.getViewBox().setMouseMode(pg.ViewBox.RectMode if mode == "Zoom" else pg.ViewBox.PanMode)

    def _reset_layout(self):
        """Let the axes follow the data again."""
        for key in FREE_RANGES:
            if key in self.node.DEFAULT_CONFIG:
                self.node.config[key] = True
        self._refresh()

    def _view(self):
        """What the user sees of each plot, after moving it with the mouse."""
        return [plot.getViewBox().viewRange() for plot in self.pw.plots()]

    def _show_view(self, view):
        """Go back to a view, see :meth:`_view`."""
        plots = self.pw.plots()
        if len(plots) == len(view):
            for plot, (x, y) in zip(plots, view):
                plot.setRange(xRange=x, yRange=y, padding=0)

    def _export_figure(self):
        export_plots(self.pw, self, self.EXPORT_NAME, self._export_table())

    def _export_table(self):
        """The numbers of the figure for a CSV file.

        Returns:
            pandas.DataFrame | None: The table, or None for the figure alone.
        """
        return None

    def _export_plot(self, plot, name):
        """Save one plot in a file.

        Args:
            plot (pg.PlotItem): The plot.
            name (str): Name that the file gets at first.
        """
        export_plots(self.pw, self, name, plot=plot)
