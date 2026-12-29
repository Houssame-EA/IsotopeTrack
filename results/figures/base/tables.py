"""Tables of coloured cells, for the figures that show a value for every row and column."""

import re

import numpy as np
from matplotlib.artist import Artist
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.text import Text

from results.figures.base.fonts import text_style
from results.figures.base.matplotlib_window import MatplotlibWindow

NO_VALUE_COLOR = "#ECEEF1"
"""Colour of a cell without a value, so that it does not look like a low one."""


SMALLEST_NUMBER = 4.5
"""The smallest font of a number in a cell that can still be read."""

WIDEST_LINE = 0.15
"""How much of a cell the line beside it may cover."""

SMALLEST_NAME, NAME_ROOM = 4, 1.15
"""The smallest font of a name, and the height of a line of text as a part of its font."""

NAME_SHARE = 0.3
"""How much of the room of a table the names of its rows always may take."""

MOST_SIDE_BY_SIDE = 4
"""How many tables one row holds; more of them go on several rows, where they are larger."""

CELL_WIDTH = 12
"""How wide a cell should be, in points, before the names of the rows are made shorter."""

ZOOM_HINT = "zoom in to see the numbers"

LETTER_WIDTH, LINE_HEIGHT = 0.5, 1.1
"""How wide a digit and how high a line is about, as a part of the size of the font."""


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
        self.style = text_style(config)
        self._size = self.style["fontsize"]
        self._underlined, self._lines = {}, []
        self.numbers, self.has_column_names = None, True
        self._name_size = SMALLEST_NAME
        self._row_texts, self.columns = list(rows.values()), list(columns)
        self.image = axes.imshow(np.ma.masked_invalid(values), cmap=colormap, norm=norm, interpolation="nearest",
                                 aspect="equal" if square else "auto")
        axes.set_facecolor(NO_VALUE_COLOR)
        axes.spines[:].set_visible(False)
        axes.set_xticks(range(len(columns)), columns, **self.style)
        axes.set_yticks(range(len(rows)), list(rows.values()), **self.style)
        axes.tick_params(length=0, pad=5, labelsize=self._size)
        if line > 0:
            self._draw_lines(len(rows), len(columns), line)
        for change in ("xlim_changed", "ylim_changed"):
            axes.callbacks.connect(change, self.thin_names)

    def _draw_lines(self, rows, columns, width):
        """Draw white lines between the cells, all in one piece."""
        left, right, low, high = -0.5, columns - 0.5, -0.5, rows - 0.5
        lines = [((place - 0.5, low), (place - 0.5, high)) for place in range(1, columns)]
        lines += [((left, place - 0.5), (right, place - 0.5)) for place in range(1, rows)]
        self.axes.add_collection(_CellLines(self, lines, width), autolim=False)

    def write_title(self, title):
        """Write the title above the table."""
        self.axes.set_title(title, pad=10, **{**self.style, "fontsize": self._size + 2})

    def write_numbers(self, texts, size=None):
        """Write in the cells, all in the same size.

        Args:
            texts (dict): ``(row, column)`` → the text of the cell.
            size (float | None): The largest size, or None for that of the names.
        """
        self.numbers = self.axes.add_artist(_Numbers(self, texts, size or self._size))

    def underline(self, rows):
        """Mark rows with a line below their name.

        Args:
            rows (dict): What a row stands for → the colours of its line.
        """
        self._underlined = {place: rows[key] for place, key in enumerate(self.keys) if rows.get(key)}
        self.underline_names()

    def underline_names(self):
        """Write the names of the marked rows in bold."""
        names = self._row_names()
        for place in self._underlined:
            names[place].set_weight("bold")

    # ── The layout ─────────────────────────────────────────────────────

    def _column_names(self):
        """The names of the columns, also those that are not shown."""
        return [tick.label1 for tick in self.axes.xaxis.get_major_ticks()]

    def _row_names(self):
        """The names of the rows, also those that are not shown."""
        return [tick.label1 for tick in self.axes.yaxis.get_major_ticks()]

    def reset_names(self, angle):
        """Write the names in their full size, those of the columns at an angle in degrees."""
        self._angle = angle
        self.axes.set_yticklabels(self._row_texts)
        self.axes.tick_params(labelsize=self._size)
        for name in (*self._column_names(), *self._row_names()):
            name.set_visible(True)
        self._turn(angle)
        self.underline_names()

    def shorten_names(self, room):
        """Leave out the last isotopes of row names that are too long.

        Args:
            room (float): How wide a name may be, in pixels.
        """
        names = [_shortened(name, room) for name in self._row_names()]
        if names != self._row_texts:
            self.axes.set_yticklabels(names)
            self.underline_names()

    def fit_names(self):
        """Keep the names from covering each other, once the table has its place.

        Names that are higher than their row get smaller, and those of the
        columns stand at an angle when they do not fit next to each other.

        Returns:
            bool: Whether they were changed, so that the table needs a new place.
        """
        self.axes.apply_aspect()
        row = self.axes.get_window_extent().height / max(1, len(self.keys)) * 72 / self.axes.figure.dpi
        size = max(SMALLEST_NAME, min(self._size, row / NAME_ROOM))
        for name in (*self._column_names(), *self._row_names()):
            name.set_fontsize(size)
        self._name_size = size
        self.thin_names()
        boxes = [name.get_window_extent() for name in self._column_names() if name.get_visible()]
        if not self._angle and any(left.x1 + 0.3 * left.height > right.x0 for left, right in zip(boxes, boxes[1:])):
            self._turn(45)
            return True
        return size < self._size

    def cell_size(self):
        """Width and height of a cell on the screen or in the file, in points."""
        (left, low), (right, high) = self.axes.transData.transform([(0, 0), (1, 1)])
        return np.abs((right - left, high - low)) * 72 / self.axes.figure.dpi

    def thin_names(self, *_):
        """Write only every second or third name where all of them would cover each other."""
        for names, room in zip((self._column_names(), self._row_names()), self.cell_size()):
            step = max(1, int(np.ceil(0.95 * self._name_size * NAME_ROOM / room))) if room > 0 else 1
            for place, name in enumerate(names):
                name.set_visible(place % step == 0)
        if not self.has_column_names:
            for name in self._column_names():
                name.set_visible(False)

    def _turn(self, angle):
        """Write the names of the columns at an angle, with their end at the column."""
        for name in self._column_names():
            name.set(rotation=angle, ha="right" if angle else "center", rotation_mode="anchor" if angle else None)

    def draw_underlines(self):
        """Draw the lines below the names of the marked rows, once the names have their place."""
        for line in self._lines:
            line.remove()
        self._lines = []
        row = self.axes.get_window_extent().height / max(1, len(self.keys))
        width = min(2.0, 0.12 * row * 72 / self.axes.figure.dpi)
        for place, colors in self._underlined.items():
            name = self._row_names()[place].get_window_extent()
            low = max(name.y0 - 2, self.axes.transData.transform((0, place + 0.5))[1] + 1)
            (left, height), (right, _) = self.axes.transAxes.inverted().transform([(name.x0, low), (name.x1, low)])
            ends = np.linspace(left, right, len(colors) + 1)
            for color, start, end in zip(colors, ends, ends[1:]):
                self._lines.append(self.axes.add_line(Line2D(
                    (start, end), (height, height), color=color, linewidth=width, transform=self.axes.transAxes,
                    clip_on=False, solid_capstyle="butt")))


class _CellLines(LineCollection):
    """The lines between the cells of a table, thinner where the cells are small."""

    def __init__(self, table, lines, width):
        super().__init__(lines, colors="white", linewidths=width, zorder=1.5, capstyle="projecting")
        self._table, self._widest = table, width

    def draw(self, renderer):
        """Draw the lines so that they never hide the cells."""
        self.set_linewidth(min(self._widest, WIDEST_LINE * float(min(self._table.cell_size()))))
        super().draw(renderer)


class _Numbers(Artist):
    """The numbers of a table, written only where they can be read.

    They get smaller with the cells. Below :data:`SMALLEST_NUMBER` none is
    written: a figure with 20 samples has cells that are smaller than any
    number. They appear when the user zooms in or makes the window larger.
    """

    def __init__(self, table, texts, size):
        """Remember what to write.

        Args:
            table (CellTable): The table.
            texts (dict): ``(row, column)`` → the text of the cell.
            size (float): The largest size.
        """
        super().__init__()
        self.set_zorder(3)
        self.table, self.texts, self._size = table, texts, size
        self._made, self._shown, self._fitted_for = {}, [], None
        lines = [line for text in texts.values() for line in text.split("\n")]
        self._letters = max(map(len, lines), default=0)
        self._lines = max((text.count("\n") + 1 for text in texts.values()), default=1)

    def get_window_extent(self, renderer=None):
        """Where the table is; the numbers never leave it."""
        return self.table.axes.get_window_extent(renderer)

    def get_tightbbox(self, renderer=None):
        """The numbers need no room beside the table."""
        return None

    def can_be_read(self):
        """Whether the smallest number fits in a cell."""
        width, height = self.table.cell_size()
        return (width >= LETTER_WIDTH * self._letters * SMALLEST_NUMBER
                and height >= LINE_HEIGHT * self._lines * SMALLEST_NUMBER)

    def written(self):
        """The numbers of the cells that are shown, in the size that fits.

        Returns:
            list[Text]: The numbers, none when they would be too small.
        """
        if not self.can_be_read():
            return []
        axes = self.table.axes
        (left, right), (low, high) = sorted(axes.get_xlim()), sorted(axes.get_ylim())
        shown = [cell for cell in self.texts if low <= cell[0] <= high and left <= cell[1] <= right]
        for cell in shown:
            if cell not in self._made:
                self._made[cell] = self._number(*cell)
        self._fit(shown)
        return [self._made[cell] for cell in shown]

    def draw(self, renderer):
        """Write the numbers, if the cells are large enough."""
        if self.get_visible():
            for number in self.written():
                number.draw(renderer)

    def _number(self, row, column):
        """The number of a cell, white on a dark colour."""
        axes, image = self.table.axes, self.table.image
        value = image.get_array()[row, column]
        color = image.to_rgba(value)
        dark = value is not np.ma.masked and 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2] < 0.5
        number = Text(column, row, self.texts[row, column], ha="center", va="center", multialignment="center",
                      **{**self.table.style, "color": "white" if dark else "black"})
        number.set_figure(axes.figure)
        number.axes = axes
        number.set_transform(axes.transData)
        number.set_clip_path(axes.patch)
        return number

    def _fit(self, shown):
        """Make all numbers so large that each fits in its cell, but not larger than chosen."""
        cell = self.table.cell_size()
        wanted = *np.round(cell, 1), self.table.axes.figure.dpi
        if (wanted == self._fitted_for and shown == self._shown) or not shown:
            return
        self._fitted_for, self._shown = wanted, shown
        numbers = [self._made[cell] for cell in shown]
        for number in numbers:
            number.set_fontsize(self._size)
        pixels = cell * self.table.axes.figure.dpi / 72
        boxes = [number.get_window_extent() for number in numbers]
        scale = min(1, 0.9 * pixels[0] / max(box.width for box in boxes),
                    0.86 * pixels[1] / max(box.height for box in boxes))
        for number in numbers:
            number.set_fontsize(max(SMALLEST_NUMBER - 1, self._size * scale))


def _shortened(name, room):
    """A name of a row with fewer isotopes, until it is not wider than some pixels.

    Args:
        name (Text): The name, such as ``"116Sn, 118Sn, 120Sn (493)"``.
        room (float): How wide it may be.
    """
    whole = name.get_text()
    found = re.fullmatch(r"(.*?)( \([^()]*\))?", whole, re.DOTALL)
    isotopes, count = found[1].split(", "), found[2] or ""
    text = whole
    while len(isotopes) > 1 and name.get_window_extent().width > room:
        isotopes.pop()
        text = f"{', '.join(isotopes)}, …{count}"
        name.set_text(text)
    return text


def _columns_of(axes):
    """How many plots stand next to each other in the figure of a plot."""
    spot = axes.get_subplotspec()
    grid = None if spot is None else spot.get_gridspec()
    widths = None if grid is None else grid.get_width_ratios()
    return 1 if grid is None else max(1, sum(1 for width in widths or [1] if width >= 0.5))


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
        self._share_column_names()
        for table in self._tables:
            table.reset_names(angle)
        for table in self._tables:
            table.fit_names()
            room = self.figure.bbox.width / _columns_of(table.axes)
            cells = (len(table.columns) + 3) * CELL_WIDTH * self.figure.dpi / 72
            table.shorten_names(max(NAME_SHARE * room, room - cells))
        super()._lay_out()
        if any([table.fit_names() for table in self._tables]):
            super()._lay_out()
        for table in self._tables:
            table.draw_underlines()

    def _share_column_names(self):
        """Name the columns once, below the last of the tables that stand above each other with the same columns."""
        places = {}
        for table in self._tables:
            spot = table.axes.get_subplotspec()
            if spot is not None:
                places[spot.rowspan.start, spot.colspan.start] = table
        for (row, column), table in places.items():
            below = places.get((row + 1, column))
            table.has_column_names = below is None or below.columns != table.columns

    def _numbers_hidden(self):
        """Whether numbers were left out because the cells are too small for them."""
        return any(table.numbers is not None and table.numbers.texts and not table.numbers.can_be_read()
                   for table in self._tables)

    def _hint(self):
        """Say that the numbers appear when the user zooms in."""
        return ZOOM_HINT if self._numbers_hidden() else ""

    def _row_at(self, place):
        """What the row at a place of the drawing stands for, or None beside the rows."""
        x, y = self.canvas.mouseEventCoords(place)
        for table in self._tables:
            if x <= table.axes.bbox.x1 and table.axes.bbox.y0 <= y <= table.axes.bbox.y1:
                names = min(name.get_window_extent().x0 for name in table.axes.get_yticklabels())
                if x >= names:
                    return table.keys[round(table.axes.transData.inverted().transform((x, y))[1])]
        return None
