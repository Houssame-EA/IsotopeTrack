"""How the rows of a Heatmap are drawn, for its window and for the Clustering overview."""

from dataclasses import dataclass, field

import matplotlib
import numpy as np

from results.figures.base.color_bars import add_color_bar, color_scale
from results.figures.base.fonts import font_of
from results.figures.base.names import Renderer, combination_name, isotope_name
from results.figures.base.per_ml import format_per_ml
from results.figures.base.tables import CellTable
from results.figures.heatmap import data
from results.utils_sort import sort_elements_by_mass


@dataclass
class Panel:
    """One heatmap of a figure.

    Attributes:
        title (str): What stands above it.
        rows (dict): Its rows, see :mod:`~results.figures.heatmap.data`.
        sample (str | None): The sample that it shows alone.
        marks (dict): Row → the colours of the line below its name.
        groups (bool): Whether the rows are groups with names of their own,
            not combinations of isotopes.
    """

    title: str
    rows: dict
    sample: str | None = None
    marks: dict = field(default_factory=dict)
    groups: bool = False


class Heatmaps:
    """The heatmaps of a figure, with the same columns and the same colours.

    Args:
        panels (list[Panel]): What each shows.
        config (dict): The settings of the figure.
    """

    def __init__(self, panels, config):
        self.panels, self._config = panels, config
        self.ranks = [data.ranked(panel.rows, config) for panel in panels]
        self.shown = [data.in_range(ranks, config)[1] for ranks in self.ranks]
        self.isotopes = sort_elements_by_mass(list({
            isotope for panel, keys in zip(panels, self.shown) for key in keys
            for isotope in panel.rows[key]["total_values"]}))
        self._cells = [data.cells(panel.rows, keys, self.isotopes, config) for panel, keys in zip(panels, self.shown)]
        custom = config.get("use_custom_range", False)
        values = [value for cells, _ in self._cells for value in cells[cells > 0].tolist()]
        self._scale = color_scale(np.asarray(values or [1.0]), config.get("log_scale", False),
                                  *((config.get("vmin"), config.get("vmax")) if custom else (None, None)))

    def row_name(self, panel, key):
        """The name of a row: its isotopes or its group, and the number of its particles."""
        row, config = panel.rows[key], self._config
        name = key
        if not panel.groups:
            kept, cut = data.strongest_isotopes(key, row["total_values"], int(config.get("max_label_elements", 0) or 0))
            name = combination_name(kept, config) + (", ..." if cut else "")
        if config.get("y_axis_unit", "count") == "per_ml" and row.get("pml", 0.0) > 0:
            return f"{name} ({format_per_ml(row['pml'], Renderer.MATHTEXT, config)})"
        return f"{name} ({row['particle_count']})"

    def draw(self, place, axes):
        """Draw one of the heatmaps.

        Args:
            place (int): Which of the panels.
            axes (matplotlib.axes.Axes): Where it goes.

        Returns:
            CellTable | None: The table, or None when no row passes the filters.
        """
        panel, keys, config = self.panels[place], self.shown[place], self._config
        values, texts = self._cells[place]
        if not keys:
            axes.text(0.5, 0.5, f"{panel.title}\nNo combinations match filters", ha="center", va="center",
                      transform=axes.transAxes, color="gray")
            axes.axis("off")
            return None
        colors = config.get("colorscale", "YlGnBu")
        table = CellTable(axes, values, {key: self.row_name(panel, key) for key in keys},
                          [isotope_name(isotope, config) for isotope in self.isotopes], config, self._scale,
                          colors if colors in matplotlib.colormaps else "YlGnBu", config.get("cell_linewidth", 0.5))
        table.underline({key: [color] if isinstance(color, str) else list(color)
                         for key, color in panel.marks.items() if color})
        if panel.title:
            table.write_title(panel.title)
        if config.get("show_numbers", True) and values.size < 1000:
            table.write_numbers(texts, config.get("annotation_fontsize") or font_of(config).size)
        return table

    def label(self):
        """What the colours stand for."""
        kind = self._config.get("data_type_display", "Counts")
        return f"{self._config.get('cell_stat', 'Mean')} {kind[0].lower() if kind == 'Counts' else kind[0]}{kind[1:]}"


def draw_heatmap(figure, axes, panel, config):
    """Draw one heatmap with a colour scale of its own.

    Args:
        figure (matplotlib.figure.Figure): The figure.
        axes (matplotlib.axes.Axes): Where the heatmap goes.
        panel (Panel): What it shows.
        config (dict): The settings.

    Returns:
        CellTable | None: The table, or None when no row passes the filters.
    """
    heatmaps = Heatmaps([panel], config)
    table = heatmaps.draw(0, axes)
    if table is not None and config.get("show_colorbar", True):
        add_color_bar(figure, table.image, heatmaps.label(), config, table.axes)
    return table
