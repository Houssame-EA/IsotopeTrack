"""The window of the Heatmap figure."""

import math

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from matplotlib.text import Text

from results import classifier_view
from results.figures.base.color_bars import add_color_bar
from results.figures.base.export import export_figure
from results.figures.base.fonts import font_of, font_properties
from results.figures.base.names import count_of, get_display_name
from results.figures.base.particles import by_sample
from results.figures.base.quantities import field_of
from results.figures.base.tables import MOST_SIDE_BY_SIDE, TableWindow
from results.figures.base.window import file_name
from results.figures.heatmap import data
from results.figures.heatmap.drawing import Heatmaps, Panel, draw_heatmap
from results.figures.heatmap.settings import HeatmapSettings
from widget.color_picker import pick_color_hex

TOGGLES = (("show_numbers", "Show Numbers"), ("show_colorbar", "Show Colorbar"),
           ("filter_combinations", "Show Selected Elements Present (Partial Match)"),
           ("filter_exact_match", "Show Selected Elements Only (Exact Match)"),
           ("log_scale", "Log Scale"), ("use_custom_range", "Custom Color Range"))


class HeatmapWindow(TableWindow):
    """A table for every sample, with a row for each combination of isotopes and a column for each isotope."""

    TITLE = "Element Combination Heatmap"
    EXPORT_NAME = "heatmap"

    def _begin(self):
        super()._begin()
        self._legend = None

    def _settings_window(self, scope):
        return HeatmapSettings(self.node.config, self.node.input_data, self, scope)

    # ── The right-click menu ───────────────────────────────────────────

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        row, marked = self._row_at(place), data.marked_rows(self.node.config)
        if row or marked:
            menu.addSeparator()
        if row in marked:
            by_classifier = self.node.classifier_role() == classifier_view.ROLE_ENCODE
            menu.addAction("Revert to classifier coloring" if by_classifier else "Remove underline from this row"
                           ).triggered.connect(lambda: self._mark(row, None))
            menu.addAction("Change underline color...").triggered.connect(lambda: self._choose_mark(row))
        elif row:
            menu.addAction("Underline this row").triggered.connect(
                lambda: self._mark(row, data.DEFAULT_UNDERLINE_COLOR))
        if marked:
            menu.addAction("Clear all row underlines").triggered.connect(lambda: self._keep_marks({}))
        self._add_label_modes(menu)
        menu.addSeparator()
        panel = self._panel_at(place)
        self._add_subplot_export(menu, (lambda: self._export_panel(panel)) if panel and panel.sample else None,
                                 "Right-click over a subplot panel in Individual or Side by Side mode.")

    def _panel_at(self, place):
        """The heatmap at a place of the drawing, or None beside them."""
        x, y = self.canvas.mouseEventCoords(place)
        return next((table.panel for table in self._tables if table.axes.bbox.contains(x, y)), None)

    def _export_panel(self, panel):
        """Save the heatmap of one sample in a file."""

        def draw():
            figure = Figure(figsize=self.figure.get_size_inches(), dpi=self.DPI)
            FigureCanvasAgg(figure)
            table = draw_heatmap(figure, figure.add_subplot(), panel, self.node.config)
            if table is not None:
                table.reset_names(self._value("x_rotation"))
                figure.tight_layout()
                if table.fit_names():
                    figure.tight_layout()
                table.draw_underlines()
            return figure

        export_figure(draw, self, f"{self.EXPORT_NAME}_{file_name(panel.title)}", config=self.node.config)

    # ── Underlined rows ────────────────────────────────────────────────

    def _keep_marks(self, marked):
        """Keep which rows the user underlined, and draw the figure again."""
        self.node.config.pop(data.OLD_UNDERLINE_CONFIG_KEY, None)
        self._set(data.UNDERLINE_CONFIG_KEY, marked)

    def _mark(self, row, color):
        """Underline a row with a colour, or not at all with None."""
        marked = data.marked_rows(self.node.config)
        marked.pop(row, None)
        if color:
            marked[row] = color
        self._keep_marks(marked)

    def _choose_mark(self, row):
        """Let the user choose the colour of the line below a row."""
        now = data.marked_rows(self.node.config).get(row, data.DEFAULT_UNDERLINE_COLOR)
        color = pick_color_hex(now if isinstance(now, str) else now[0], self, "Choose Underline Color")
        if color:
            self._mark(row, color)

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        self._legend = None
        role = self.node.classifier_role()
        panels, heading = self._panels(role, config)
        if not panels:
            if role != classifier_view.ROLE_FACET:
                return False
            self.info.setText("")
            self._show_message(f'No particles in "{heading}" for any sample' if heading else
                               "No classified data available")
            return True
        heatmaps = Heatmaps(panels, config)
        one_row = (self._value("display_mode") == data.SIDE_BY_SIDE and panels[0].sample
                   and len(panels) <= MOST_SIDE_BY_SIDE)
        columns = len(panels) if one_row else self._best_columns(heatmaps, config)
        rows, bar = math.ceil(len(panels) / columns), self._value("show_colorbar")
        grid = self.figure.add_gridspec(rows, columns + bar, width_ratios=[1] * columns + [0.02 * columns] * bar)
        for place, panel in enumerate(panels):
            table = heatmaps.draw(place, self.figure.add_subplot(grid[place // columns, place % columns]))
            if table is not None:
                table.panel = panel
                self._tables.append(table)
        if bar and self._tables:
            add_color_bar(self.figure, self._tables[0].image, heatmaps.label(), config,
                          place=self.figure.add_subplot(grid[:, -1]))
        if heading:
            font = font_of(config)
            self.figure.suptitle(heading, fontproperties=font_properties({**config, "font_bold": True}),
                                 fontsize=font.size + 4, color=font.color)
        if role == classifier_view.ROLE_ENCODE:
            self._add_legend(heatmaps, config)
        self.info.setText(self._about(heatmaps, config))
        return True

    def _panels(self, role, config):
        """What each heatmap of the figure shows.

        Args:
            role (str): How the groups of a classifier are shown.
            config (dict): The settings of the figure.

        Returns:
            tuple: The :class:`Panel` of each, and what stands above all of them.
        """
        if role == classifier_view.ROLE_FACET:
            return self._group_panels(config)
        found = self.node.extract_plot_data()
        if not found:
            return [], ""
        names = [name for name in by_sample(self.node.input_data) if not self._is_multi() or name in found]
        panels = [Panel(get_display_name(name, config), found[name] if self._is_multi() else found,
                        name if self._is_multi() else None) for name in names]
        particles = by_sample(self.node.input_data)
        if self._is_multi() and self._value("display_mode") == data.COMBINED:
            panels = [Panel(f"{count_of(len(panels), 'sample')} combined", data.together(panel.rows for panel in panels))]
            particles = {names[0]: self.node.input_data["particle_data"]}
        for name, panel in zip(names, panels):
            panel.groups = role == classifier_view.ROLE_SERIES
            if role == classifier_view.ROLE_ENCODE:
                panel.marks = data.group_colors(particles[name], field_of(config), self.node.input_data)
            panel.marks = {**panel.marks, **data.marked_rows(config)}
        return panels, ""

    def _group_panels(self, config):
        """A heatmap for every group of the classifier, or one group in every sample."""
        found, marked = self.node.extract_panel_data() or {}, data.marked_rows(config)
        if not self._is_multi():
            return [Panel(self.node.panel_title(group), rows, marks=marked) for group, rows in found.items()], ""
        group = self.node.panel_group()
        panels = [Panel(get_display_name(name, config), rows, marks=marked)
                  for name, rows in (found.get(group) or {}).items()]
        return panels, self.node.panel_title(group) if group else ""

    def _best_columns(self, heatmaps, config):
        """How many heatmaps to put next to each other, so that the cells have room for their numbers."""
        count, size = len(heatmaps.panels), font_of(config).size
        names = [heatmaps.row_name(panel, key) for panel, keys in zip(heatmaps.panels, heatmaps.shown) for key in keys]
        if count == 1 or not names:
            return 1
        line = 1.15 * size * self.figure.dpi / 72
        longest = max(Text(0, 0, name, fontproperties=font_properties(config), figure=self.figure)
                      .get_window_extent(self.canvas.get_renderer()).width for name in names)
        most, box = max(map(len, heatmaps.shown)), self.figure.bbox

        def cell(columns):
            height = (box.height / math.ceil(count / columns) - 4 * line) / most
            width = (box.width / columns - longest * min(1, height / line)) / len(heatmaps.isotopes)
            return min(height, width / 2.4)

        return max(range(1, count + 1), key=cell)

    def _add_legend(self, heatmaps, config):
        """Explain the colours below the names: the groups of the classifier.

        There is none when a row that is shown has a colour that the user
        chose, since that colour does not stand for a group.
        """
        chosen = data.marked_rows(config)
        if any(key in chosen for keys in heatmaps.shown for key in keys):
            return
        entries = [Patch(facecolor=group.get("color") or classifier_view.FALLBACK_BUCKET_COLOR, label=name)
                   for name, group in classifier_view.bucket_registry(self.node.input_data).items()
                   if name != classifier_view.UNCLASSIFIED_LABEL]
        if entries:
            self._legend = self.figure.legend(
                handles=entries, loc="lower center", ncol=min(6, len(entries)), frameon=False,
                prop=font_properties(config), labelcolor=font_of(config).color)

    def _room(self):
        """Leave room for the legend below the heatmaps."""
        return 0, self._legend.get_window_extent().height / self.figure.bbox.height if self._legend else 0, 1, 1

    def _about(self, heatmaps, config):
        """What the figure shows of all rows."""
        count = max(map(len, heatmaps.ranks))
        first, shown = data.in_range(range(count), config)
        what = "groups" if heatmaps.panels[0].groups else "combinations"
        spread = self._value("cell_spread")
        cell = self._value("cell_stat").lower() + ("" if spread == "None" else f" and {spread}")
        return (f"Rows: {what} {first}–{first + len(shown) - 1} of {count}, with their number of particles · "
                f"Cells: {cell} of the particles")
