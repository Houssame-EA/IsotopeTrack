"""The window of the Correlation figure."""

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from results import trend_selection
from results.figures.base import axes, marks
from results.figures.base.fonts import font_of
from results.figures.base.grounds import behind_text
from results.figures.base.layouts import ONE_ROW, OVERLAID, layout_of
from results.figures.base.legends import DOT, Entry
from results.figures.base.names import Renderer, isotope_name
from results.figures.base.particles import about_removed
from results.figures.base.plot_window import SAMPLES, PlotWindow
from results.figures.base.quantities import axis_label
from results.figures.base.scatters import (
    ONLY_SAMPLE,
    ColorScale,
    about_colors,
    add_points,
)
from results.figures.base.typed_texts import (
    combined_key,
    sample_key,
    show_axis_labels,
    show_title,
)
from results.figures.correlation import trends
from results.figures.correlation.data import EQUATIONS, NO_COLOR, SIMPLE
from results.figures.correlation.dialogs import SampleComparison, TopPairsDialog
from results.figures.correlation.equations import EquationError
from results.figures.correlation.loops import LoopDrawer, note
from results.figures.correlation.settings import CorrelationSettings
from widget.windows import release_window

TOGGLES = (
    ("show_trendline", "Trend Line"),
    ("show_correlation", "Correlation r"),
    ("show_sd_band", "SD Envelope"),
    ("show_ref_line", "Reference Line"),
    ("show_box", "Figure Box (frame)"),
    ("ticks_inside", "Ticks Inside"),
)

MOST_LINES = 6
"""Most samples whose equation and r are written in one plot; the rest are only counted."""

LOOP_HINT = "Draw a loop around the points to fit a line to them. Draw another loop for another line."

LOOP_BAR = ("#selectBar { background: #FDF2F8; border: 1px solid #F9A8D4; border-radius: 4px; }"
            " QLabel { color: #9D174D; font-weight: 600; }")


class CorrelationWindow(PlotWindow):
    """Two isotopes, or two equations of isotopes, against each other, with lines through the dots."""

    TITLE = "Element Correlation Analysis"
    EXPORT_NAME = "correlation_plot"

    def _begin(self):
        self._found, self._dots = {}, {}

    def _build_canvas(self):
        """Put the bar that is there while the user draws loops above the plots."""
        area = QWidget()
        layout = QVBoxLayout(area)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.loop_bar = QWidget()
        self.loop_bar.setObjectName("selectBar")
        self.loop_bar.setStyleSheet(LOOP_BAR)
        row = QHBoxLayout(self.loop_bar)
        row.setContentsMargins(8, 3, 4, 3)
        done = QPushButton("Done")
        done.setAutoDefault(False)
        row.addWidget(QLabel(LOOP_HINT), 1)
        row.addWidget(done)
        self.loop_bar.hide()
        layout.addWidget(self.loop_bar)
        layout.addWidget(super()._build_canvas(), 1)
        self.loops = LoopDrawer(self.pw)
        self.loops.closed.connect(self._keep_loop)
        self.loops.left.connect(self.loop_bar.hide)
        done.clicked.connect(self.loops.stop)
        return area

    # ── The settings and the menu ──────────────────────────────────────

    def _settings_window(self, scope):
        return CorrelationSettings(self.node.config, self.node.input_data, self, scope)

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_trend_menu(menu.addMenu("Trend Lines"))
        self._add_label_modes(menu)
        menu.addAction("Auto-Detect Correlations...").triggered.connect(lambda *_: self._suggest_pairs())
        if self._is_multi():
            menu.addAction("Sample Correlations...").triggered.connect(lambda *_: self.compare_samples())
        self._add_plot_export(menu, place)
        self._add_show_all(menu)

    def _add_trend_menu(self, menu):
        """Add how many lines there are, and those through the dots in a loop."""
        self._add_choices(menu, "trend_lines", trends.CHOICES)
        menu.addSeparator()
        self._add_toggles(menu, (("trend_color_points", "Colour points by their line"),))
        menu.addSeparator()
        menu.addAction("Select points for a trend line…").triggered.connect(lambda *_: self.draw_loops())
        count = len(trend_selection.active_selections(self.node.config))
        for text, last in (("Remove the last selected-point line", True),
                           (f"Remove all selected-point lines ({count})", False)):
            action = menu.addAction(text)
            action.setEnabled(count > 0)
            action.triggered.connect(lambda _, last=last: self.remove_loops(last))

    def _suggest_pairs(self):
        """Show the pairs of isotopes that go together best, and draw the one that the user chooses."""
        pairs = self.node.extract_top_pairs()
        if not pairs:
            QMessageBox.information(self, "No Correlations", "No significant correlations found.")
            return
        window = TopPairsDialog(pairs, self)
        window.chosen.connect(self._show_pair)
        window.exec()
        release_window(window)

    def _show_pair(self, first, second):
        """Draw two isotopes against each other."""
        self.node.config.update(mode=SIMPLE, x_element=first, y_element=second)
        self._refresh()

    def compare_samples(self):
        """Show r in each sample and how alike the samples are."""
        amounts = self.node.extract_amounts()
        if not amounts:
            QMessageBox.information(self, "No Data", "There are no particles to compare.")
            return
        window = SampleComparison(amounts, (self._value("x_element"), self._value("y_element")),
                                  {sample: self._shown_name(sample) for sample in amounts}, self)
        window.exec()
        release_window(window)

    # ── The loops around dots ──────────────────────────────────────────

    def draw_loops(self):
        """Let the user draw loops around dots; each one gives a line through its dots."""
        self.loop_bar.show()
        self.loops.start()
        note("started selecting points for a trend line")

    def _keep_loop(self, plot, corners):
        """Keep a loop in the settings of the figure and draw the line through its dots."""
        if plot not in self._dots:
            return
        sample = self._about.get(plot)
        loop = trend_selection.new_selection(corners, sample or "", self.node.config)
        inside = int(trend_selection.inside(loop["polygon"], *self._dots[plot]).sum())
        self.node.config["trend_selections"] = [*(self.node.config.get("trend_selections") or []), loop]
        note("fitted a trend line to selected points", points=inside, panel=sample or "main")
        self._refresh()

    def remove_loops(self, last=False):
        """Remove the loops that are on the axes that are shown now.

        Args:
            last (bool): Whether only the last one is removed.
        """
        places = [place for place, _ in trend_selection.active_selections(self.node.config)]
        gone = places[-1:] if last else places
        self.node.config["trend_selections"] = [
            loop for place, loop in enumerate(self.node.config.get("trend_selections") or []) if place not in gone]
        note("removed selected-point lines", removed=len(gone))
        self._refresh()

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        self._found, self._dots = {}, {}
        self.loops.forget()
        try:
            found = self.node.extract_plot_data()
        except EquationError as problem:
            self._show_message(f"This equation cannot be worked out: {problem}")
            return
        if not found:
            self._show_message(self._why_empty())
            return
        found = self._found = {sample: found[sample] for sample in self._in_order(found)}
        together = not self._is_multi() or layout_of(config) == OVERLAID
        shown = {sample: points for sample, points in found.items()
                 if not (together and sample in self.hidden[SAMPLES])}
        color = self._value("color_element")
        colored = config.get("mode", SIMPLE) == SIMPLE and color not in (None, "", NO_COLOR)
        scale = ColorScale([points.amounts for points in shown.values()]) if colored else None
        if together:
            self._add_plot(lambda plot, _: self._draw_points(plot, shown, scale, combined_key(self._is_multi())),
                           cut=False)
            if self._is_multi():
                self._add_legend([Entry(self._shown_name(sample), self._color_of(sample)[0], sample, DOT,
                                        hidden=sample in self.hidden[SAMPLES]) for sample in found],
                                 lambda sample: self._hide_or_show(SAMPLES, sample))
        else:
            self._add_plots(found, lambda plot, _, sample: self._draw_points(
                plot, {sample: found[sample]}, scale, sample_key(sample), sample),
                            one_row=layout_of(config) == ONE_ROW, one_scale=True, cut=False)
        if scale:
            self._add_color_bar(scale, self._name_with_data(color))
        self._show_about(found, f"{sum(len(points.x) for points in found.values()):,} particles",
                         about_colors(scale, shown.values(), color))

    def _why_empty(self):
        """What the user has to do to see something."""
        if not (self.node.input_data or {}).get("particle_data"):
            return "No data available\nConnect to Sample Selector"
        if self._value("mode") == EQUATIONS and not (self._value("x_equation") and self._value("y_equation")):
            return "Type an equation for both axes in Configure plot quantities."
        axes_isotopes = [] if self._value("mode") == EQUATIONS else [self._value("x_element"), self._value("y_element")]
        return about_removed(self.node.input_data, axes_isotopes) or "No valid paired data after filtering."

    def _name_with_data(self, isotope):
        """An isotope with the kind of data that is shown of it."""
        name = isotope_name(isotope, self.node.config, Renderer.HTML)
        return f"{name} · {axis_label(self._value('data_type_display'))}"

    def _color_of(self, sample):
        """The colour of a sample, and what it is kept as."""
        if self._is_multi():
            return self._sample_color(sample), ("sample", sample)
        return self._value("single_sample_color"), ONLY_SAMPLE

    def _dot_size(self):
        """The size of the dots, in pixels.

        Version 1.15 drew them as large as the square of the setting. That is
        kept for the smallest ones, so that they can still be seen.
        """
        size = self._value("marker_size")
        return min(size ** 2, size + 4)

    def _draw_points(self, plot, shown, scale, key, alone=None):
        """Draw the particles of one or more samples, with their lines.

        Args:
            plot (pg.PlotItem): The plot.
            shown (dict): Sample → its particles.
            scale (ColorScale | None): The colours of the amounts of the third isotope.
            key (str): The key of the plot, see
                :mod:`~results.figures.base.typed_texts`.
            alone (str | None): The sample, when the plot is for one of several.
        """
        config, size = self.node.config, self._dot_size()
        for sample, points in shown.items():
            color, kept_as = self._color_of(sample)
            add_points(plot, points.x, points.y, config, color, size, points.amounts, scale, kept_as)
        lines = []
        for sample, points in shown.items():
            lines += self._draw_trend(plot, sample, points, len(shown) > 1)
        if shown:
            x, y = (np.concatenate(values) for values in zip(*((points.x, points.y) for points in shown.values())))
            self._dots[plot] = x, y
            if self._value("show_ref_line"):
                trends.draw_reference(plot, x, config, lambda *text: self._write(plot, *text))
            lines += self._draw_loops(plot, x, y, alone, size)
        if lines:
            marks.add_text_box(plot, lines, config)
        self._draw_axes(plot, key, alone)

    def _draw_trend(self, plot, sample, points, several):
        """Draw the line through the dots of a sample.

        Returns:
            list[str]: What is written about it, as HTML.
        """
        config, (color, _) = self.node.config, self._color_of(sample)
        found = trends.draw_trend(plot, points, config, color, lambda which, shade: add_points(
            plot, points.x[which], points.y[which], config, shade, self._dot_size()))
        name = f"<b>{self._shown_name(sample)}</b> " if several else ""
        if found:
            return [f"{_square(shade)}{name}{text}" for shade, text in found]
        if several and not self._value("show_r_per_sample").get(sample, True):
            return []
        about = trends.about_line(points, config)
        return [f"{_square(color) if several else ''}{name}{about}"] if about else []

    def _draw_loops(self, plot, x, y, alone, size):
        """Draw the loops of a plot, with a line through the dots in each.

        The line is fitted to the particles that are there now, so it follows
        the filters and the samples.

        Returns:
            list[str]: What is written about them, as HTML.
        """
        config, about = self.node.config, []
        numbers = {place: number for number, (place, _) in enumerate(trend_selection.active_selections(config), 1)}
        for place, loop in trend_selection.active_selections(config, alone or ""):
            color = loop.get("color") or trend_selection.SELECTION_COLORS[0]
            corners = np.array([*loop["polygon"], loop["polygon"][0]])
            outline = pg.PlotCurveItem(*corners.T, pen=pg.mkPen(color, width=1, style=Qt.PenStyle.DotLine))
            outline.setZValue(9)
            plot.addItem(outline, ignoreBounds=True)
            inside, line = trend_selection.fit_selection(loop, x, y)
            if inside.any():
                add_points(plot, x[inside], y[inside], config, color, size).setZValue(8)
            if line is None:
                continue
            trends.draw_line(plot, np.percentile(x[inside], [2, 98]), (line.slope, line.intercept),
                             QColor(color).darker(200), Qt.PenStyle.SolidLine, 3, 13)
            if self._value("show_correlation"):
                text = trend_selection.legend_text(numbers[place], line, self._value("log_x"), self._value("log_y"))
                about.append(f"{_square(color)}{text}")
        return about

    def _write(self, plot, text, x, y, color):
        """Write a text at the end of a line."""
        item = pg.TextItem(text, color=color, anchor=(1, 1), fill=pg.mkBrush(behind_text(self.node.config, 190)))
        font = font_of(self.node.config).font()
        font.setPointSizeF(max(7.0, 0.72 * font.pointSizeF()))
        item.setFont(font)
        item.setZValue(14)
        plot.addItem(item, ignoreBounds=True)
        item.setPos(x, y)

    def _draw_axes(self, plot, key, alone):
        """Name the axes and set how far they go."""
        config, log_x, log_y = self.node.config, self._value("log_x"), self._value("log_y")
        if self._value("mode") == EQUATIONS:
            labels = [self._value(f"{axis}_label") or self._value(f"{axis}_equation") for axis in "xy"]
        else:
            labels = [self._name_with_data(self._value(f"{axis}_element")) for axis in "xy"]
        show_axis_labels(plot, config, key, *labels)
        show_title(plot, config, key, self._shown_name(alone) if alone is not None else "")
        for axis, log in (("x", log_x), ("y", log_y)):
            axes.set_range(plot, config, axis, axes.powers_of_ten if log else axes.as_it_is)
        axes.finish(plot, config, log_x, log_y)

    # ── The export ─────────────────────────────────────────────────────

    def _export_table(self):
        """A row for each particle with what stands on the axes."""
        simple, kind = self._value("mode") == SIMPLE, self._value("data_type_display")
        names = [f"{self._value(f'{axis}_element')} ({kind})" if simple else self._value(f"{axis}_equation")
                 for axis in "xy"]
        tables = []
        for sample, points in self._found.items():
            columns = {"Sample": self._shown_name(sample)} if self._is_multi() else {}
            for axis, name, values in zip("xy", names, (points.x, points.y)):
                columns[name] = 10.0 ** values if self._value(f"log_{axis}") else values
            tables.append(pd.DataFrame(columns, index=range(len(points.x))))
        return pd.concat(tables, ignore_index=True) if tables else None


def _square(color):
    """A square in a colour, for the texts."""
    return f"<span style='color:{color}'>&#9632;</span> "
