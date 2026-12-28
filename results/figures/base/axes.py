"""The axes of the pyqtgraph plots: their numbers and names, their range, their frame and grid."""

import math
import re
import weakref
from contextlib import contextmanager

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QTextDocument

from results.figures.base.fonts import font_of
from utils import notation

SIDES = ("bottom", "left", "top", "right")

TICK_LENGTH = 8
"""Length of the longest ticks, in pixels."""

LONGEST_NAME = 170
"""Width of the longest name below a plot, in pixels; longer ones end in "…"."""


class Html(str):
    """A text that is drawn as HTML, such as ``<sup>56</sup>Fe``, and measured without its tags."""

    def __new__(cls, html):
        text = super().__new__(cls, re.sub("<[^>]*>", "", str(html)))
        text.html = str(html)
        return text


# ── The axes ───────────────────────────────────────────────────────────


class FigureAxis(pg.AxisItem):
    """An axis with numbers that are easy to read, also when it is logarithmic.

    Attributes:
        powers (bool): Whether large numbers are written as powers of ten.
        typed (bool): Whether the user typed the name of the axis.
        amount (str | None): The kind of amount that the axis shows, which
            follows the notation of the Settings; None for other numbers.
        needed (float): The room for its numbers and its name, in pixels.
    """

    def __init__(self, side):
        self.needed = self._least = 0.0
        super().__init__(side)
        self.powers = self.typed = False
        self.amount = None
        self._left_out = {}
        self.enableAutoSIPrefix(False)

    def leave_out(self, name=False, numbers=False):
        """Leave out what already stands at the same axis of a neighbouring plot.

        Args:
            name (bool): Whether the name is left out. One that the user typed stays.
            numbers (bool): Whether the numbers are left out.
        """
        self._left_out = {"name": name and not self.typed, "numbers": numbers}
        self._show_left_out(False)

    @contextmanager
    def complete(self):
        """Show for a while what is left out, such as while the plot is exported alone."""
        self._show_left_out(True)
        try:
            yield
        finally:
            self._show_left_out(False)

    def _show_left_out(self, shown):
        if self._left_out.get("name"):
            self.showLabel(shown)
        if self._left_out.get("numbers"):
            self.setStyle(showValues=shown)

    def logTickValues(self, low, high, size, usual):
        """Where the ticks of a logarithmic axis are: those with a number, and those between them."""
        decades = range(math.floor(low), math.ceil(high) + 1)
        between = [power + math.log10(digit) for power in decades for digit in range(2, 10)]
        if high - low > 2:
            step = max(1, math.ceil((high - low) * 45 / max(size, 1)))
            places = [power for power in decades if power % step == 0]
            between = between if step == 1 else list(decades)
        elif high - low > 0.7:
            digits = next((digits for digits in ((1, 2, 5), (1, 3))
                           if len(digits) * (high - low) * 45 < size), (1,))
            places = [power + math.log10(digit) for power in decades for digit in digits]
        else:
            ticks = pg.AxisItem.tickSpacing(self, 10.0 ** low, 10.0 ** high, size)
            step = next(spacing for spacing, _ in reversed(ticks) if (10.0 ** high - 10.0 ** low) / spacing <= 8)
            first = math.ceil(10.0 ** low / step)
            places = [math.log10(count * step) for count in range(max(first, 1), int(10.0 ** high / step) + 1)]
            between = []
        shown = self._apart([place for place in places if low <= place <= high], size / max(high - low, 1e-9))
        return [(1.0, shown), (None, [place for place in between if low < place < high and place not in shown])]

    def _apart(self, places, pixels):
        """The places whose numbers do not run into the one before.

        Args:
            places (list[float]): The places from the lowest.
            pixels (float): The length of 1 on the axis, in pixels.
        """
        room = 40 if self.orientation in ("top", "bottom") else 26
        kept = places[:1]
        for place in places[1:]:
            if (place - kept[-1]) * pixels >= room:
                kept.append(place)
        return kept

    def logTickStrings(self, places, scale, spacing):
        """The numbers of a logarithmic axis; the ticks between them have none."""
        if spacing is None:
            return [""] * len(places)
        wide = abs(self.range[1] - self.range[0]) > 2
        return [Html(log_number(float(place), wide)) for place in places]

    def tickStrings(self, values, scale, spacing):
        """The numbers of the axis."""
        if self.powers and not self.logMode:
            return [Html(power_of_ten(value * scale)) for value in values]
        if notation.is_scientific() and self.amount and not self.logMode:
            return [Html(text) for text in notation.tick_texts(
                [value * scale for value in values], spacing * scale, power_of_ten)]
        return super().tickStrings(values, scale, spacing)

    def keep_room(self, room):
        """Take at least as much room as the same axis of the plots in line with this one.

        Args:
            room (float): Its width when it stands beside the plot, or its height below it, in pixels.
        """
        if abs(room - self._least) > 0.5:
            self._least = room
            (self._updateHeight if self.orientation in ("top", "bottom") else self._updateWidth)()

    def _updateWidth(self):
        """Leave room for the whole name of the axis next to the numbers."""
        super()._updateWidth()
        if self.fixedWidth is None:
            self._widen(self.setMinimumWidth, self.setMaximumWidth, self.maximumWidth())

    def _updateHeight(self):
        """Leave room for the whole name of the axis below the numbers."""
        super()._updateHeight()
        if self.fixedHeight is None:
            self._widen(self.setMinimumHeight, self.setMaximumHeight, self.maximumHeight())

    def _widen(self, set_minimum, set_maximum, size):
        if not self.isVisible():
            self.needed = self._least = 0.0
        else:
            self.needed = size + (0.3 * self.label.boundingRect().height() if self.label.isVisible() else 0)
        set_maximum(max(self.needed, self._least))
        set_minimum(max(self.needed, self._least))

    def drawPicture(self, painter, axis, ticks, texts):
        """Draw the axis with sharp lines, and its numbers and names."""
        painter.setRenderHint(painter.RenderHint.Antialiasing, False)
        painter.setRenderHint(painter.RenderHint.TextAntialiasing, True)
        for pen, start, end in (axis, *ticks):
            painter.setPen(pen)
            painter.drawLine(start, end)
        if self.style["tickFont"] is not None:
            painter.setFont(self.style["tickFont"])
        painter.setPen(self.textPen())
        for room, flags, text in texts:
            if text:
                draw_text(painter, room, flags, text)


class NamesAxis(FigureAxis):
    """The axis below bars or boxes, with a name for each instead of numbers.

    Names that do not fit next to each other are slanted.

    Args:
        names (list[str]): The names of what stands at 0, 1, 2 and so on. They
            can be HTML.
    """

    def __init__(self, names):
        super().__init__("bottom")
        self.names = [Html(name) for name in names]
        self._slanted = False
        self.setTicks([[(place, "") for place in range(len(names))]])

    def generateDrawSpecs(self, painter):
        """Work out where the ticks and the names are, and how much room the names need."""
        specs = super().generateDrawSpecs(painter)
        if specs is None or not self.style["showValues"]:
            return specs
        axis, ticks, _ = specs
        metrics = QFontMetricsF(painter.font())
        distance = self.size().width() / max(abs(self.range[1] - self.range[0]), 1e-9)
        widest = max((metrics.horizontalAdvance(name) for name in self.names), default=0)
        self._slanted = widest + 4 > distance
        height = metrics.height()
        if self._slanted:
            height = 0.71 * (min(widest, LONGEST_NAME) + height)
        self._updateMaxTextSize(height)
        top = max(0, self.style["tickLength"]) + self.style["tickTextOffset"][1]
        texts = [(QRectF((place - self.range[0]) * distance - distance, top, 2 * distance, height),
                  Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, name)
                 for place, name in enumerate(self.names) if self.range[0] <= place <= self.range[1]]
        return axis, ticks, texts

    def drawPicture(self, painter, axis, ticks, texts):
        """Draw the ticks and the names."""
        super().drawPicture(painter, axis, ticks, [] if self._slanted else texts)
        if not self._slanted:
            return
        metrics = QFontMetricsF(painter.font())
        for room, _, name in texts:
            text = name
            if metrics.horizontalAdvance(name) > LONGEST_NAME:
                text = metrics.elidedText(name, Qt.TextElideMode.ElideRight, LONGEST_NAME)
            painter.save()
            painter.translate(room.center().x() + 0.35 * metrics.height(), room.top())
            painter.rotate(-45)
            draw_text(painter, QRectF(-LONGEST_NAME - 5, 0, LONGEST_NAME + 5, metrics.height()),
                      Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, text)
            painter.restore()


class TwinAxis(pg.AxisItem):
    """A side of the frame of a plot, with the ticks of the axis opposite to it and no numbers.

    Args:
        side (str): ``"top"`` or ``"right"``.
        opposite (FigureAxis): The axis on the other side.
    """

    def __init__(self, side, opposite):
        super().__init__(side)
        self._opposite = weakref.ref(opposite)
        self.enableAutoSIPrefix(False)
        self.setStyle(showValues=False)

    def generateDrawSpecs(self, painter):
        """Work out where the ticks are."""
        opposite = self._opposite()
        if opposite is not None:
            self.logMode = opposite.logMode
            self._tickLevels = opposite._tickLevels
        return super().generateDrawSpecs(painter)

    def tickValues(self, low, high, size):
        """The ticks of the axis on the other side."""
        opposite = self._opposite()
        return opposite.tickValues(low, high, size) if opposite is not None else []


def new_axes(names=None):
    """The four axes of a new plot.

    Args:
        names (list[str] | None): The names of what stands at 0, 1, 2 and so on
            of the x axis, when it does not have numbers.

    Returns:
        dict: The axes by their side, for ``pg.PlotItem``.
    """
    bottom, left = FigureAxis("bottom") if names is None else NamesAxis(names), FigureAxis("left")
    return {"bottom": bottom, "left": left, "top": TwinAxis("top", bottom), "right": TwinAxis("right", left)}


# ── What is written at an axis ─────────────────────────────────────────


def draw_text(painter, room, flags, text):
    """Draw a text, which can be :class:`Html`, in a rectangle."""
    if "<" not in getattr(text, "html", ""):
        painter.drawText(room, int(flags | Qt.TextFlag.TextDontClip), str(text))
        return
    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(painter.font())
    document.setDefaultStyleSheet(f"* {{ color: {painter.pen().color().name()}; }}")
    document.setHtml(f"<span>{text.html}</span>")
    width, height = document.idealWidth(), document.size().height()
    left = room.left()
    if flags & Qt.AlignmentFlag.AlignRight:
        left = room.right() - width
    elif flags & Qt.AlignmentFlag.AlignHCenter:
        left = room.center().x() - width / 2
    top = room.center().y() - height / 2 if flags & Qt.AlignmentFlag.AlignVCenter else room.top()
    painter.save()
    painter.translate(QPointF(left, top))
    document.drawContents(painter)
    painter.restore()


def log_number(place, wide):
    """A number of a logarithmic axis, as HTML.

    Args:
        place (float): Its logarithm.
        wide (bool): Whether the axis shows more than two powers of ten, which
            are then written as such.
    """
    if wide and not -3 < place < 1:
        return f"10<sup>{round(place)}</sup>" if place > 0 else f"10<sup>\u2212{-round(place)}</sup>"
    value = 10.0 ** place
    return power_of_ten(value) if value >= 1e5 or value < 1e-4 else f"{value:.12g}" if value >= 1 else f"{value:.3g}"


def power_of_ten(value, digits=None):
    """A number as HTML with a power of ten, such as ``2.5×10<sup>6</sup>``.

    Args:
        value (float): The number.
        digits (int | None): Digits after the point. None writes one, unless it
            is a zero, and leaves out a factor of 1.
    """
    if not value or not math.isfinite(value):
        return f"{value:g}"
    factor, power = f"{value:.{1 if digits is None else digits}e}".split("e")
    power = f"<sup>{int(power)}</sup>".replace("-", "\u2212")
    if digits is None:
        factor = factor.removesuffix(".0")
        if factor == "1":
            return f"10{power}"
    return f"{factor}×10{power}"


# ── The look and the range of the axes ─────────────────────────────────


def finish(plot, config, log_x=False, log_y=False, powers=False):
    """Give the axes of a plot their kind and the look that the user chose.

    This comes after the data and the names of the axes.

    Args:
        plot (pg.PlotItem): The plot, made with :func:`new_axes`.
        config (dict): The settings of the figure.
        log_x (bool): Whether the data stand at their logarithm on the x axis.
        log_y (bool): The same for the y axis.
        powers (bool): Whether the numbers at the y axis are written as powers
            of ten, as for particles per mL.
    """
    for side in SIDES:
        style_axis(plot.getAxis(side), config)
    plot.getAxis("bottom").setLogMode(bool(log_x))
    plot.getAxis("left").setLogMode(bool(log_y))
    plot.getAxis("left").powers = powers
    for side in ("top", "right"):
        plot.showAxis(side, bool(config.get("show_box", True)))
    show_grid(plot, config)


def style_axis(axis, config):
    """Give an axis the font, the colour and the ticks that the user chose.

    Args:
        axis (pg.AxisItem): The axis.
        config (dict): The settings of the figure.
    """
    color = font_of(config).color
    axis.setPen(pg.mkPen(color))
    axis.setTextPen(color)
    axis.setStyle(tickFont=font_of(config).font(), tickTextOffset=6,
                  tickLength=-TICK_LENGTH if config.get("ticks_inside", False) else TICK_LENGTH)


def show_grid(plot, config):
    """Show the lines of the grid that the user wants to see.

    How strong they are goes from 0 to 1, or to 255 in some of the figures.
    """
    strength = float(config.get("grid_alpha", 0.2))
    if strength > 1:
        strength /= 255
    plot.showGrid(x=bool(config.get("show_x_grid", False)), y=bool(config.get("show_y_grid", False)),
                  alpha=min(1.0, max(0.0, strength)))


def as_it_is(value):
    """The place of a value on an axis that is not logarithmic."""
    return value


def powers_of_ten(value):
    """The place of a value on a logarithmic axis, or None for one that has no place there."""
    return float(np.log10(value)) if value > 0 else None


def numbers_of_particles(value):
    """The place of a number of particles on a logarithmic axis, where zero has a place too."""
    return float(np.log10(max(value, 0) + 1))


def set_range(plot, config, axis, place=as_it_is):
    """Let an axis go from where to where the user wants, unless it follows the data.

    Args:
        plot (pg.PlotItem): The plot.
        config (dict): The settings of the figure, with ``auto_x``, ``x_min``
            and ``x_max``, or the same for the y axis.
        axis (str): ``"x"`` or ``"y"``.
        place (callable): Where a value stands on the axis.
    """
    if config.get(f"auto_{axis}", True):
        return
    ends = [place(float(config.get(f"{axis}_{end}") or 0)) for end in ("min", "max")]
    if None in ends or ends[0] == ends[1]:
        return
    (plot.setXRange if axis == "x" else plot.setYRange)(*sorted(ends), padding=0)
