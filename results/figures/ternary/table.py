"""Lines of text in columns, in the corner that a triangle leaves free."""

from matplotlib.patheffects import withStroke

from results.figures.base.fonts import text_style

LINE = 1.45
"""Height of a line, as a multiple of the size of the font."""

GAP = 0.9
"""Room between two columns, as a multiple of the size of the font."""


class Mark:
    """A sign with a colour, in place of a text.

    Args:
        sign (str): The sign, such as ``"●"``.
        color (str): Its colour.
        edge (bool): Whether it has a black outline.
    """

    def __init__(self, sign, color, edge=False):
        self.sign, self.color, self.edge = sign, color, edge


class TextTable:
    """Rows of texts, whose columns stand below each other.

    Args:
        axes (matplotlib.axes.Axes): The plot that the table belongs to and moves with.
        rows (list[tuple]): The texts, or a :class:`Mark`, with as many in each row.
        config (dict): The settings of the figure, for the font.
        right (tuple): The columns that are aligned at their right end.
        head (bool): Whether the first row names the columns.
    """

    def __init__(self, axes, rows, config, right=(), head=False):
        self._axes, self._right = axes, right
        style, bold = text_style(config), text_style(config, fontweight="bold")
        self._columns = [[] for _ in rows[0]]
        for line, row in enumerate(rows):
            for column, cell in zip(self._columns, row):
                marked = isinstance(cell, Mark)
                text = axes.annotate(
                    cell.sign if marked else cell, (0, 1), xycoords="axes fraction", textcoords="offset points",
                    ha="left", va="baseline", zorder=11, annotation_clip=False,
                    **({"fontfamily": "DejaVu Sans", "color": cell.color} if marked else
                       bold if head and line == 0 else style))
                text.set_in_layout(False)
                if marked and cell.edge:
                    text.set_path_effects([withStroke(linewidth=1.4, foreground="black")])
                column.append(text)

    def write(self, size, renderer):
        """Write the texts in a size in points, each at its place below the corner of the table.

        Args:
            size (float): The size.
            renderer (matplotlib.backend_bases.RendererBase): What draws the figure.

        Returns:
            tuple: Width and height of the table, in points.
        """
        points, left = 72 / self._axes.figure.dpi, 0.0
        for place, column in enumerate(self._columns):
            for text in column:
                text.set_size(size)
            widths = [text.get_window_extent(renderer).width * points if text.get_text() else 0.0 for text in column]
            for line, (text, width) in enumerate(zip(column, widths)):
                text.xyann = (left + (max(widths) - width if place in self._right else 0), -(line + 0.8) * LINE * size)
            left += max(widths) + GAP * size
        return left - GAP * size, len(self._columns[0]) * LINE * size

    def move_to(self, x, y):
        """Put the upper left corner of the table at a place of the plot, from 0 to 1 across it."""
        for column in self._columns:
            for text in column:
                text.xy = x, y
