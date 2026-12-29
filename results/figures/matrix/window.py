"""The window of the Correlation Matrix figure."""

import math

import numpy as np
from matplotlib.colors import Normalize

from results import classifier_view
from results.figures.base.color_bars import add_color_bar
from results.figures.base.fonts import font_of
from results.figures.base.names import count_of, get_display_name, isotope_name
from results.figures.base.tables import MOST_SIDE_BY_SIDE, CellTable, TableWindow
from results.figures.matrix import data
from results.figures.matrix.settings import MatrixSettings
from widget.color_picker import pick_color_hex

TOGGLES = (("show_values", "Show r Values"), ("show_diagonal", "Show Diagonal"))

NO_PANELS = ("A group needs at least two isotopes on its axes;\n"
             "BY DEFINITION scope narrows those to the ones its\n"
             "expression names, which can leave too few to correlate.")


class CorrelationMatrixWindow(TableWindow):
    """A square of cells for every sample, coloured by the r of two isotopes."""

    TITLE = "Correlation Matrix Analysis"
    MIN_SIZE = (1100, 750)
    EXPORT_NAME = "correlation_matrix"

    def _settings_window(self, scope):
        return MatrixSettings(self.node.config, self.node.input_data, self, scope)

    # ── The right-click menu ───────────────────────────────────────────

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_label_modes(menu)
        row, marked = self._row_at(place), data.highlighted_rows(self.node.config)
        if row or marked:
            menu.addSeparator()
        if row in marked:
            menu.addAction("Remove highlight from this row").triggered.connect(lambda: self._mark(row, None))
            menu.addAction("Change highlight color...").triggered.connect(lambda: self._choose_mark(row))
        elif row:
            menu.addAction("Highlight this row").triggered.connect(
                lambda: self._mark(row, data.DEFAULT_HIGHLIGHT_COLOR))
        if marked:
            menu.addAction("Clear all row highlights").triggered.connect(
                lambda: self._set("highlighted_elements", {}))

    def _mark(self, element, color):
        """Mark a row with a colour, or not at all with None."""
        marked = data.highlighted_rows(self.node.config)
        marked.pop(element, None)
        if color:
            marked[element] = color
        self._set("highlighted_elements", marked)

    def _choose_mark(self, element):
        """Let the user choose the colour that a row is marked with."""
        color = pick_color_hex(data.highlighted_rows(self.node.config)[element], self, "Choose Highlight Color")
        if color:
            self._mark(element, color)

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        if self.node.classifier_role() == classifier_view.ROLE_FACET:
            return self._draw_panels(config)
        found = self.node.extract_plot_data()
        if not found:
            return False
        if not self._is_multi():
            self.info.setText(self._about_one(found, config))
            self._draw_matrices([("", found)], config, columns=1)
            return True
        mode = self._value("display_mode")
        if mode == data.DIFFERENCE and len(found) == 2:
            (first, one), (second, other) = found.items()
            elements, matrix = data.difference(one, other)
            if elements:
                title = f"{get_display_name(first, config)} − {get_display_name(second, config)}"
                self.info.setText(f"Δr = {title} · {data.matrix_summary(matrix)}")
                self._draw_matrices([(f"Difference: {title}", {"elements": elements, "matrix": matrix})],
                                    config, columns=1, label="Δ Pearson r")
                return True
        self._show_info(count_of(len(found), "sample"), self._about_pairs(next(iter(found.values()))))
        self._draw_matrices(self._titled(found, config), config,
                            columns=len(found) if mode == data.SIDE_BY_SIDE and len(found) <= MOST_SIDE_BY_SIDE else None)
        return True

    def _titled(self, found, config):
        """The matrices of the samples, each with the name of the sample as its title."""
        return [(f"{get_display_name(name, config)}  (n={matrix['n_particles']})", matrix)
                for name, matrix in found.items()]

    def _draw_panels(self, config):
        """Draw a matrix for every group of the classifier, or one group in every sample."""
        found, stream = self.node.extract_panel_data() or {}, self.node.input_data
        heading, parts = "", "classifier group"
        if self._is_multi():
            group, parts = self.node.panel_group(), "sample"
            heading = classifier_view.bucket_caption(stream, group) if group else ""
            panels = self._titled(found.get(group) or {}, config)
            empty = f'No correlatable data in "{group}" for any sample' if group else "No classifier group selected"
        else:
            panels = [(f"{classifier_view.bucket_caption(stream, group)}  (n={matrix['n_particles']})", matrix)
                      for group, matrix in found.items()]
            empty = "No classified data available"
        if not panels:
            self._show_message(f"{empty}\n\n{NO_PANELS}")
            self.info.setText(heading)
            return True
        self._show_info(heading, count_of(len(panels), "panel"), f"one correlation matrix per {parts}")
        self._draw_matrices(panels, config)
        return True

    def _draw_matrices(self, matrices, config, columns=None, label="Pearson r"):
        """Draw the matrices with one colour scale for all.

        Args:
            matrices (list): The title and the matrix of each.
            config (dict): The settings of the figure.
            columns (int | None): How many stand next to each other, or None to
                make them as large as possible.
            label (str): What the colours mean.
        """
        count = len(matrices)
        columns = columns or self._columns(count)
        rows = math.ceil(count / columns)
        grid = self.figure.add_gridspec(rows, columns + 1, width_ratios=[1] * columns + [max(0.05, 0.02 * columns)])
        for place, (title, matrix) in enumerate(matrices):
            axes = self.figure.add_subplot(grid[place // columns, place % columns])
            self._tables.append(self._draw_matrix(axes, matrix, config, title))
        scale = add_color_bar(self.figure, self._tables[0].image, label, config,
                              place=self.figure.add_subplot(grid[:, -1]))
        scale.set_ticks((-1, -0.5, 0, 0.5, 1))
        self._scale = scale.ax

    def _draw_matrix(self, axes, found, config, title=""):
        """Draw one matrix.

        Args:
            axes (matplotlib.axes.Axes): Where it goes.
            found (dict): The ``elements`` and the ``matrix``, with the cells
                that say nothing (``exact_trivial``) or too much
                (``partial_trivial``) and the ``pair_counts`` if it has them.
            config (dict): The settings of the figure.
            title (str): What stands above it.

        Returns:
            CellTable: The matrix.
        """
        matrix = found["matrix"]
        shown = np.where(np.abs(matrix) < self._value("r_threshold"), np.nan, matrix)
        np.fill_diagonal(shown, np.diag(matrix) if self._value("show_diagonal") else np.nan)
        names = {element: isotope_name(element, config) for element in found["elements"]}
        colors = str(self._value("colormap")).split()[0]
        table = CellTable(axes, shown, names, list(names.values()), config, Normalize(-1, 1),
                          colors if colors in data.COLORMAPS else data.COLORMAPS[0], square=True)
        table.underline({element: [color] for element, color in data.highlighted_rows(config).items()})
        if title:
            table.write_title(title)
        if self._value("show_values"):
            table.write_numbers(self._texts(shown, found), font_of(config).size - 2)
        return table

    def _texts(self, shown, found):
        """What to write in the cells: r, the particles behind it, or both."""
        size, counts, what = len(shown), found.get("pair_counts"), self._value("cell_label")
        nothing = np.zeros((size, size), dtype=bool)
        exact = np.eye(size, dtype=bool) | (nothing if found.get("exact_trivial") is None else found["exact_trivial"])
        partial = nothing if found.get("partial_trivial") is None else found["partial_trivial"]
        texts = {}
        for row, column in zip(*np.nonzero(~np.isnan(shown))):
            r = data.TRIVIALITY_MARKER if exact[row, column] else f"{shown[row, column]:.2f}"
            if partial[row, column] and not exact[row, column]:
                r += data.TRIVIALITY_MARKER
            if counts is not None and what != data.CELL_R:
                count = f"{int(counts[row, column])}"
                r = count if what == data.CELL_COUNT else f"{r}\n{count}"
            texts[row, column] = r
        return texts

    def _lay_out(self):
        """Make the colour scale as high as the matrices."""
        super()._lay_out()
        if self._tables:
            boxes = [table.axes.get_position() for table in self._tables]
            low, high = min(box.y0 for box in boxes), max(box.y1 for box in boxes)
            right = max(box.x1 for box in boxes) + 0.25 / self.figure.get_figwidth()
            self._scale.set_position((right, low, 0.18 / self.figure.get_figwidth(), high - low))

    # ── The line of text ───────────────────────────────────────────────

    def _about_one(self, found, config):
        """What the matrix of one sample is made of."""
        exclude = None if self._value(data.PART_WHOLE_IN_STATS_KEY) else found.get("partial_trivial")
        return " · ".join(filter(None, (
            f"Correlation Matrix · {len(found['elements'])} elements · {found['n_particles']} particles",
            data.matrix_summary(found["matrix"], exclude), self._about_pairs(found))))

    def _about_pairs(self, found):
        """How many pairs have a value, and why those of two groups are special."""
        return " · ".join(filter(None, (
            data.pair_count_summary(found["pair_counts"], found["min_particles"]), self._about_groups(found))))

    def _about_groups(self, found):
        """Explain the cells of two groups of a classifier.

        When a particle belongs to one group only, no particle is in two, and
        the cells of two groups are empty, or r is negative by construction
        once zeros are included.
        """
        if found.get("groups_dropped"):
            return ("groups omitted: a diameter has no meaningful sum across isotopes, "
                    "so a group has no value to correlate")
        if len(found.get("groups") or []) < 2 or classifier_view.is_double_count(self.node.input_data):
            return ""
        if found["zero_mode"] != data.ZERO_MODE_BOTH:
            return ("group x group shows mutual exclusion under 'priority' overlap: no particle is in two "
                    "groups, so with zeros included the groups anti-correlate by construction")
        return ("group x group is empty under 'priority' overlap: a particle belongs to one group only, "
                "so no two groups ever co-occur")
