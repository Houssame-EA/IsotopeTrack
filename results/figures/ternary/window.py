"""The window of the Ternary figure."""

import numpy as np
from matplotlib.cm import ScalarMappable
from matplotlib.colors import ListedColormap, to_rgb, to_rgba
from matplotlib.ticker import MaxNLocator

from results.canvas.node import deep_copy_config
from results.figures.base.color_bars import (
    add_color_bar,
    clear_colors,
    color_scale,
)
from results.figures.base.matplotlib_window import MatplotlibWindow
from results.figures.base.names import (
    Renderer,
    count_of,
    get_display_name,
    isotope_name,
)
from results.figures.base.palette import get_sample_color
from results.figures.base.particles import about_removed, by_sample, sample_names
from results.figures.ternary import data
from results.figures.ternary.drawing import TernaryPlot
from results.figures.ternary.layout import lay_out
from results.figures.ternary.node import TrianglePlotNode
from results.figures.ternary.notes import Notes
from results.figures.ternary.settings import TernarySettings
from results.figures.ternary.table import Mark, TextTable
from results.figures.ternary.zoom import TriangleZoom
from utils.unit import units
from widget.windows import delete_on_close

TOGGLES = (("show_grid", "Show Grid"), ("show_colorbar", "Show Color Bar"),
           ("show_average_point", "Show Average Point"), ("show_average_text", "Show Statistics"),
           ("show_confidence_ellipse", "Show 2σ Ellipse"),
           ("show_composition_coverage", "Show Mean Composition Coverage"))

WEAKEST, STRONGEST = 0.2, 0.95
"""How strong the dots of overlaid samples are, from the smallest to the largest amount."""


class TernaryWindow(MatplotlibWindow):
    """A triangle for every sample, or one for all, with a dot for each particle."""

    TITLE = "Ternary Composition Analysis"
    MIN_SIZE = (1000, 750)
    FIGURE_SIZE = (14, 10)
    DPI = 100
    EXPORT_NAME = "ternary_plot"
    RESET_HINT = "Shows the whole triangles and puts moved plots back (or middle-click)"

    def _begin(self):
        super()._begin()
        self._least, self._zoomed_for = data.WHOLE, None
        self._plots, self._names, self._bar, self._notes = [], [], None, Notes([])

    def _build(self):
        super()._build()
        self.canvas.zoom = TriangleZoom(self._zoom_in)
        self.canvas.mpl_connect("button_release_event", lambda _: self._notes.keep_moved())
        self.canvas.reset.connect(self._show_all)

    def _settings_window(self, scope):
        return TernarySettings(self.node.config, self.node.input_data, self, scope)

    # ── The right-click menu ───────────────────────────────────────────

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_label_modes(menu)
        self._add_mouse_modes(menu, self.canvas.mouse_mode())
        menu.addAction("Zoom to the particles").triggered.connect(self._zoom_to_particles)
        if self._least != data.WHOLE:
            menu.addAction("Show the whole triangle").triggered.connect(self._show_all)
        sample = self._sample_at(place)
        if sample is not None:
            menu.addSeparator()
            menu.addAction(f"Examine  '{get_display_name(sample, self.node.config)}'").triggered.connect(
                lambda: self._examine(sample))

    def _sample_at(self, place):
        """The sample whose own plot is at a place of the drawing, or None."""
        x, y = self.canvas.mouseEventCoords(place)
        return next((sample for sample, plot in zip(self._names, self._plots) if plot.axes.bbox.contains(x, y)), None)

    def _examine(self, sample):
        """Open a window with the triangle of one sample alone."""
        node = TrianglePlotNode(self.parent_window)
        node.config = deep_copy_config(self.node.config)
        node.input_data = {**self.node.input_data, "type": "sample_data", "sample_name": sample,
                           "particle_data": by_sample(self.node.input_data)[sample]}
        window = TernaryWindow(node, self)
        delete_on_close(window)
        window.setWindowTitle(f"Ternary — {get_display_name(sample, self.node.config)}")
        window.show()

    # ── The part of the triangle that is shown ─────────────────────────

    def _zoom_in(self, least):
        """Show only the part with at least some share of each isotope, in all plots."""
        self._least = least
        self._refresh()

    def _zoom_to_particles(self):
        """Show the smallest triangle that holds all particles, with a margin."""
        shares = np.concatenate([points.shares for points in self.node.extract_plot_data().values()] or [np.eye(3)])
        least = shares.min(axis=0)
        margin = 0.05 * max(1 - least.sum(), 0.02)
        self._zoom_in(tuple(np.maximum(least - margin, 0).tolist()))

    def _show_all(self):
        """Show the whole triangle again."""
        if self._least != data.WHOLE:
            self._zoom_in(data.WHOLE)

    # ── The drawing ────────────────────────────────────────────────────

    def _refresh(self):
        self._plots, self._names, self._bar, self.canvas.own_drag = [], [], None, []
        self._notes = Notes(self._value("annotations"))
        super()._refresh()

    def _draw(self, config):
        found = self.node.extract_plot_data()
        if not found:
            return False
        isotopes = data.chosen_isotopes(config)
        if isotopes != self._zoomed_for:
            self._least, self._zoomed_for = data.WHOLE, isotopes
        shown = {sample: points.within(self._least) for sample, points in found.items()}
        layout = data.layout_of(self.node.input_data, config)
        if layout == data.SUBPLOTS:
            self._names = list(shown)
            self._add_plots(config, [get_display_name(sample, config) for sample in shown])
            self._draw_groups(list(shown.values()), config)
        elif layout == data.COMBINED:
            self._add_plots(config, [f"{count_of(len(shown), 'sample')} combined" if self._is_multi() else ""])
            self._draw_groups([data.together(shown.values())], config)
        else:
            self._add_plots(config, [""])
            self._draw_overlaid(shown, config)
        for plot in self._plots:
            self._notes.draw(plot.axes, self._least)
        self.canvas.own_drag = self._notes.texts
        self._show_about(found, shown, config)
        return True

    def _why_empty(self):
        if not (self.node.input_data or {}).get("particle_data"):
            return super()._why_empty()
        if not data.chosen_isotopes(self.node.config):
            return 'Choose three isotopes in "Configure plot quantities".'
        if gone := about_removed(self.node.input_data, data.chosen_isotopes(self.node.config)):
            return gone
        return (f"No particle {self._which_particles(Renderer.MATHTEXT)}.\n"
                'Change the isotopes or the filter in "Configure plot quantities".')

    def _which_particles(self, renderer):
        """Which particles are shown, such as ``"with Ti, Fe and Al"``."""
        first, second, third = self._isotope_names(renderer)
        rule = data.filter_of(self.node.config)
        return (f"with {'only ' if rule == data.ONLY else ''}{first}, {second} "
                f"{'or' if rule == data.ANY else 'and'} {third}")

    def _add_plots(self, config, titles):
        """Add an empty triangle for each title; their places are found later."""
        self._grid = self._columns(len(titles))
        for place, title in enumerate(titles):
            axes = self.figure.add_axes((0, 0, 1, 1), projection="ternary", label=str(place))
            self._plots.append(TernaryPlot(axes, config, self._least, title))

    def _draw_groups(self, groups, config):
        """Draw the particles of each plot with the same colours, and their average."""
        counted, kind = data.in_cells(self.node.input_data, config), data.color_meaning(self.node.input_data, config)[0]
        side = self._value("tribin_side_pct") / 100
        cells = [data.cells(points, side, self._least, kind != data.NUMBER) if counted else None for points in groups]
        values = np.concatenate([cell.values if counted else points.amounts for cell, points in zip(cells, groups)])
        look = {"cmap": clear_colors(self._value("colormap")), "norm": color_scale(values, self._value("color_log_scale"))}
        look["norm"].clip = True
        for plot, points, cell in zip(self._plots, groups, cells):
            if not len(points):
                continue
            if counted:
                drawn = plot.add_cells(cell, alpha=self._value("tribin_alpha"), **look)
            else:
                drawn = plot.add_dots(points, c=points.amounts, alpha=self._value("marker_alpha"), **look)
            if self._value("show_average_point"):
                color = self._value("average_point_color")
                plot.add_average(points, color, color if self._value("show_confidence_ellipse") else None)
            if self._value("show_average_text"):
                plot.table = TextTable(plot.axes, [
                    (name, _spread(points.shares[:, place]) + " %")
                    for place, name in enumerate(self._isotope_names())], config, right=(1,))
        if self._value("show_colorbar") and any(len(points) for points in groups):
            self._add_bar(drawn, config)

    def _draw_overlaid(self, shown, config):
        """Draw every sample in its colour, the stronger the larger the amount in a particle, and name them."""
        everyone, stars = sample_names(self.node.input_data), config.get("sample_mean_colors") or {}
        colors = {sample: get_sample_color(sample, everyone.index(sample), config) for sample in shown}
        scale = color_scale(np.concatenate([points.amounts for points in shown.values()]),
                            self._value("color_log_scale"))
        scale.clip = True
        for sample, points in shown.items():
            if not len(points):
                continue
            strength = WEAKEST + (STRONGEST - WEAKEST) * np.asarray(scale(points.amounts))
            color = colors[sample]
            self._plots[0].add_dots(points, c=np.column_stack([np.tile(to_rgb(color), (len(points), 1)), strength]))
            if self._value("show_average_point"):
                self._plots[0].add_average(points, stars.get(sample, color),
                                           color if self._value("show_confidence_ellipse") else None)
        self._add_legend(shown, colors, stars if self._value("show_average_point") else {}, config)
        if self._value("show_colorbar"):
            gray = ListedColormap([to_rgba("#374151", strength) for strength in np.linspace(WEAKEST, STRONGEST, 128)])
            self._add_bar(ScalarMappable(scale, gray), config)

    def _add_legend(self, shown, colors, stars, config):
        """Name the overlaid samples, with the average of their particles.

        Args:
            shown (dict): Sample → its particles.
            colors (dict): Sample → the colour of its dots.
            stars (dict): Sample → the colour of its average, where it is another one.
            config (dict): The settings of the figure.
        """
        numbers, other = self._value("show_average_text"), any(stars.get(name, colors[name]) != colors[name]
                                                                for name in colors)
        rows = [("", *[""] * other, "", "n", *(f"{name} (%)" for name in self._isotope_names()))] if numbers else []
        for sample, points in shown.items():
            row = [Mark("●", colors[sample]), *[Mark("★", stars.get(sample, colors[sample]), edge=True)] * other,
                   get_display_name(sample, config)]
            if numbers:
                row += [f"{len(points):,}", *(_spread(share) if len(points) else "–" for share in points.shares.T)]
            rows.append(tuple(row))
        self._plots[0].table = TextTable(self._plots[0].axes, rows, config, head=bool(numbers),
                                         right=range(2 + other, len(rows[0])))

    def _add_bar(self, colors, config):
        """Add the bar that shows which amount has which colour, at the right side."""
        self._bar = add_color_bar(self.figure, colors, self._color_label(config), config,
                                  place=self.figure.add_axes((0.9, 0.2, 0.02, 0.6), label="colors"))
        if data.color_meaning(self.node.input_data, config)[0] == data.NUMBER and not self._value("color_log_scale"):
            self._bar.ax.yaxis.set_major_locator(MaxNLocator(integer=True))

    # ── The names and numbers ──────────────────────────────────────────

    def _isotope_names(self, renderer=Renderer.MATHTEXT):
        """The three isotopes as the user wants them written."""
        config = self.node.config
        return [isotope_name(isotope, config, renderer) for isotope in data.chosen_isotopes(config)]

    def _color_label(self, config):
        """What the colours stand for, with the unit."""
        kind, isotope, quantity = data.color_meaning(self.node.input_data, config)
        if kind == data.NUMBER:
            return "Particles in each triangle"
        if kind == data.OF_PARTICLE:
            return units.relabel(data.TOTALS.get(quantity, quantity))
        what = units.relabel(data.AMOUNTS.get(quantity, quantity)).removeprefix("Isotope ")
        if not isotope:
            return what
        mean = "Mean " if data.in_cells(self.node.input_data, config) else ""
        return f"{mean}{isotope_name(isotope, config)} {what[0].lower()}{what[1:]}"

    def _show_about(self, found, shown, config):
        """Tell which particles are shown, and how much of them the three isotopes are."""
        count = sum(map(len, shown.values()))
        among = sum(len(particles) for particles in by_sample(self.node.input_data).values())
        parts = [count_of(len(found), "sample") if self._is_multi() else "",
                 f"{count:,} of {among:,} particles", self._which_particles(Renderer.HTML)]
        if self._value("show_composition_coverage") and count:
            coverage = np.concatenate([points.coverage for points in shown.values()])
            basis = str(self._value("data_type_display")).removesuffix(" (%)").split(" (")[0].lower()
            parts.append(f"together {_spread(coverage)} % of their {basis}")
        if self._least != data.WHOLE:
            parts.append("zoomed in: " + ", ".join(
                f"{name} ≥ {100 * low:.3g} %" for name, low in zip(self._isotope_names(Renderer.HTML), self._least)))
        if count and data.color_meaning(self.node.input_data, config)[0] != data.NUMBER and not any(
                points.amounts.any() for points in shown.values()):
            parts.append("all colors stand for 0")
        self._show_info(*parts)

    # ── The layout ─────────────────────────────────────────────────────

    def _lay_out(self):
        lay_out(self.figure, self._plots, self._grid, self._bar, self._value("font_size"))


def _spread(shares):
    """The mean and the standard deviation of shares, in percent."""
    return f"{100 * shares.mean():.1f} ± {100 * shares.std():.1f}"
