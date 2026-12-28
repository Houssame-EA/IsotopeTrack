"""Tables of coloured cells, for the figures that show a value for every row and column."""

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.text import Text

from results.figures.base.fonts import text_style
from results.figures.base.matplotlib_window import MatplotlibWindow

NO_VALUE_COLOR = "#ECEEF1"
"""Colour of a cell without a value, so that it does not look like a low one."""


class CellTable:
    """A table of coloured cells with the names of its rows and columns.

    Names and numbers get smaller where the cells are too small for them.
    """

    def __init__(self, axes, values, rows, columns, config, norm, colormap, line=1.2, square=False):
        """Draw the cells and write the names.

        Args:
            axes (matplotlib.axes.Axes): Where the table goes.
            values (numpy.ndarray): A value for every cell, NaN where there is none.
            rows (dict): What each row stands for → the name to write.
            columns (list[str]): The names of the columns.
            config (dict): The settings of the figure, for the font.
            norm (matplotlib.colors.Normalize): Which value has which colour.
            colormap (str): Name of the colours.
            line (float): Width of the white lines between the cells.
            square (bool): Whether the cells are as high as they are wide.
        """
        self.axes, self.keys = axes, list(rows)
        self._style = text_style(config)
        self._size = self._style["fontsize"]
        self._underlined, self._lines = {}, []
        self.image = axes.imshow(np.ma.masked_invalid(values), cmap=colormap, norm=norm, interpolation="nearest",
                                 aspect="equal" if square else "auto")
        axes.set_facecolor(NO_VALUE_COLOR)
        axes.spines[:].set_visible(False)
        axes.set_xticks(range(len(columns)), columns, **self._style)
        axes.set_yticks(range(len(rows)), list(rows.values()), **self._style)
        axes.tick_params(length=0, pad=5, labelsize=self._size)
        if line > 0:
            axes.set_xticks(np.arange(1, len(columns)) - 0.5, minor=True)
            axes.set_yticks(np.arange(1, len(rows)) - 0.5, minor=True)
            axes.grid(which="minor", color="white", linewidth=line)
            axes.tick_params(which="minor", length=0)

    def write_title(self, title):
        """Write the title above the table."""
        self.axes.set_title(title, pad=10, **{**self._style, "fontsize": self._size + 2})

    def write_numbers(self, texts, size=None):
        """Write in the cells, all in the same size.

        Args:
            texts (dict): ``(row, column)`` → the text of the cell.
            size (float | None): The largest size, or None for that of the names.
        """
        numbers = _Numbers(self.axes, size or self._size)
        for (row, column), text in texts.items():
            color = self.image.to_rgba(self.image.get_array()[row, column])
            dark = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2] < 0.5
            numbers.add(_Number(numbers, column, row, text, ha="center", va="center", multialignment="center",
                                **{**self._style, "color": "white" if dark else "black"}))

    def underline(self, rows):
        """Mark rows with a line below their name.

        Args:
            rows (dict): What a row stands for → the colours of its line.
        """
        self._underlined = {place: rows[key] for place, key in enumerate(self.keys) if rows.get(key)}
        for place in self._underlined:
            self.axes.get_yticklabels()[place].set_weight("bold")

    # ── The layout ─────────────────────────────────────────────────────

    def reset_names(self, angle):
        """Write the names in their full size, those of the columns at an angle in degrees."""
        self._angle = angle
        self.axes.tick_params(labelsize=self._size)
        self._turn(angle)

    def fit_names(self):
        """Keep the names from covering each other, once the table has its place.

        Names that are higher than their row get smaller, and those of the
        columns stand at an angle when they do not fit next to each other.

        Returns:
            bool: Whether they were changed, so that the table needs a new place.
        """
        self.axes.apply_aspect()
        row = self.axes.get_window_extent().height / max(1, len(self.keys)) * 72 / self.axes.figure.dpi
        size = max(4, min(self._size, row / 1.15))
        for name in (*self.axes.get_xticklabels(), *self.axes.get_yticklabels()):
            name.set_fontsize(size)
        boxes = [name.get_window_extent() for name in self.axes.get_xticklabels()]
        if not self._angle and any(left.x1 + 0.3 * left.height > right.x0 for left, right in zip(boxes, boxes[1:])):
            self._turn(45)
            return True
        return size < self._size

    def _turn(self, angle):
        """Write the names of the columns at an angle, with their end at the column."""
        for name in self.axes.get_xticklabels():
            name.set(rotation=angle, ha="right" if angle else "center", rotation_mode="anchor" if angle else None)

    def draw_underlines(self):
        """Draw the lines below the names of the marked rows, once the names have their place."""
        for line in self._lines:
            line.remove()
        self._lines = []
        row = self.axes.get_window_extent().height / max(1, len(self.keys))
        width = min(2.0, 0.12 * row * 72 / self.axes.figure.dpi)
        for place, colors in self._underlined.items():
            name = self.axes.get_yticklabels()[place].get_window_extent()
            low = max(name.y0 - 2, self.axes.transData.transform((0, place + 0.5))[1] + 1)
            (left, height), (right, _) = self.axes.transAxes.inverted().transform([(name.x0, low), (name.x1, low)])
            ends = np.linspace(left, right, len(colors) + 1)
            for color, start, end in zip(colors, ends, ends[1:]):
                self._lines.append(self.axes.add_line(Line2D(
                    (start, end), (height, height), color=color, linewidth=width, transform=self.axes.transAxes,
                    clip_on=False, solid_capstyle="butt")))


class _Numbers:
    """The numbers of a table, which are sized together when they are drawn.

    The size is found when the cells are about to be drawn, since it depends on
    how large they are on the screen or in the file.
    """

    SMALLEST = 3.0

    def __init__(self, axes, size):
        self._axes, self._size = axes, size
        self._texts, self._fitted_for = [], None

    def add(self, text):
        """Write one more number."""
        self._axes.add_artist(text)
        self._texts.append(text)

    def fit(self, renderer):
        """Make all numbers so large that each fits in its cell, but not larger than chosen."""
        (left, low), (right, high) = self._axes.transData.transform([(0, 0), (1, 1)])
        cell = abs(right - left), abs(high - low)
        wanted = *np.round(cell, 1), renderer.dpi
        if wanted == self._fitted_for or min(cell) <= 0:
            return
        self._fitted_for = wanted
        for text in self._texts:
            text.set_fontsize(self._size)
        boxes = [text.get_window_extent(renderer) for text in self._texts]
        scale = min(1, 0.9 * cell[0] / max(box.width for box in boxes), 0.86 * cell[1] / max(box.height for box in boxes))
        for text in self._texts:
            text.set_fontsize(max(self.SMALLEST, self._size * scale))


class _Number(Text):
    """The number of a cell; it lets all numbers of the table be sized before it is drawn."""

    def __init__(self, numbers, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._numbers = numbers

    def draw(self, renderer):
        """Draw the number in the size that fits."""
        self._numbers.fit(renderer)
        super().draw(renderer)


class TableWindow(MatplotlibWindow):
    """A figure window with tables of coloured cells, which :meth:`_draw` adds to ``_tables``."""

    def _begin(self):
        super()._begin()
        self._tables = []

    def _refresh(self):
        self._tables = []
        super()._refresh()

    def _lay_out(self):
        angle = self._value("x_rotation") or 0
        for table in self._tables:
            table.reset_names(angle)
        super()._lay_out()
        if any([table.fit_names() for table in self._tables]):
            super()._lay_out()
        for table in self._tables:
            table.draw_underlines()

    def _row_at(self, place):
        """What the row at a place of the drawing stands for, or None beside the rows."""
        x, y = self.canvas.mouseEventCoords(place)
        for table in self._tables:
            if x <= table.axes.bbox.x1 and table.axes.bbox.y0 <= y <= table.axes.bbox.y1:
                names = min(name.get_window_extent().x0 for name in table.axes.get_yticklabels())
                if x >= names:
                    return table.keys[round(table.axes.transData.inverted().transform((x, y))[1])]
        return None
