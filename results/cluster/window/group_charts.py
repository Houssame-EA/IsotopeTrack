"""The three small charts beside the table: where a group is, what is in it and how large its particles are."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from results.cluster.names import NAMED_FROM
from results.cluster.window.group_table import grown, text_font

LEFT, BOTTOM, TOP = 38, 24, 10
"""Room for the numbers at the left, the names below and the highest value."""

MOST_NAMES = 14
"""Samples whose names fit below the bars."""


def steps(highest) -> list[float]:
    """Round values from 0 up to a highest one, for the lines of an axis."""
    if highest <= 0:
        return [0.0, 1.0]
    rough = highest / 3
    size = 10.0 ** np.floor(np.log10(rough))
    step = next(size * times for times in (1, 2, 2.5, 5, 10) if size * times >= rough)
    return [step * place for place in range(int(np.ceil(highest / step - 1e-9)) + 1)]


RAISED = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def raised(label) -> str:
    """``⁵⁶Fe`` for ``56Fe``."""
    element = str(label).lstrip("0123456789")
    return str(label)[:len(str(label)) - len(element)].translate(RAISED) + element


def number(value) -> str:
    """A number on an axis: ``0.5``, ``10``, ``10,000``."""
    return f"{value:,.0f}" if value >= 10 or value == int(value) else f"{value:g}"


class _Chart(QWidget):
    """A painted chart in the colours of the window."""

    HEIGHT = 170

    def __init__(self, palette, parent=None):
        super().__init__(parent)
        self.palette_ = palette
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_StyledBackground, False)

    def sizeHint(self):
        return QSize(380, self.tall())

    def color(self, role, part=1.0) -> QColor:
        """A colour of the window, *part* of it opaque."""
        color = QColor(self.palette_[role])
        color.setAlphaF(part)
        return color

    def small(self):
        """The font of the numbers."""
        return text_font(self.palette_, 12)

    def tall(self) -> int:
        """The height of the chart at the chosen text size."""
        return grown(self.palette_, self.HEIGHT)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(self.small())
        self.draw(painter)
        painter.end()

    def draw(self, painter):
        """Draw the chart."""


class SampleChart(_Chart):
    """How common the group is in each sample, with a dot for each run."""

    HEIGHT = 190

    def __init__(self, palette, parent=None):
        super().__init__(palette, parent)
        self.group = None

    def show_group(self, group):
        """Show another group."""
        self.group = group
        self.update()

    def draw(self, painter):
        if self.group is None or not self.group.in_samples:
            return
        shares, runs = self.group.in_samples, self.group.runs
        left, below = grown(self.palette_, LEFT), grown(self.palette_, BOTTOM)
        repeated = max((len(values) for values in runs.values()), default=0) >= 2
        highest = max([*shares.values(), *(float(max(values)) for values in runs.values() if len(values) and repeated)])
        marks = steps(highest)
        width, base = self.width() - left, self.height() - below
        tall = (base - TOP) / marks[-1]
        for mark in marks:
            y = base - mark * tall
            painter.setPen(self.color("border"))
            painter.drawLine(QPointF(left, y), QPointF(self.width(), y))
            painter.setPen(self.color("text_muted"))
            painter.drawText(QRectF(0, y - 10, left - 6, 20), int(Qt.AlignRight | Qt.AlignVCenter), f"{number(mark)}%")
        step = width / len(shares)
        named = len(shares) <= MOST_NAMES
        fits = QFontMetrics(painter.font())
        for place, (name, share) in enumerate(shares.items()):
            middle = left + (place + 0.5) * step
            bar = min(step * 0.66, 58)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self.palette_["samples"].get(name) or self.palette_[
                "accent" if name in self.group.most_in else "bars"]))
            painter.drawRoundedRect(QRectF(middle - bar / 2, base - share * tall, bar, share * tall), 2, 2)
            if repeated:
                painter.setBrush(self.color("text", 0.75))
                values = runs.get(name, ())
                for one, value in enumerate(values):
                    across = middle + (one - (len(values) - 1) / 2) * min(bar / max(len(values), 1), 6)
                    painter.drawEllipse(QPointF(across, base - float(value) * tall), 2.3, 2.3)
            if named or name in self.group.most_in:
                painter.setPen(self.color("text_muted"))
                room = step if named else 90
                painter.drawText(QRectF(middle - room / 2, base + 3, room, below - 3), int(Qt.AlignCenter),
                                 fits.elidedText(name, Qt.ElideMiddle, int(room)))


class ElementChart(_Chart):
    """Which part of the particles has each element; those that name the group in the strong colour."""

    ROW = 22

    def __init__(self, palette, parent=None):
        super().__init__(palette, parent)
        self.found = ()

    def show_group(self, group):
        """Show another group."""
        written = self.palette_["written"]
        self.found = [(written(label), part) for label, part in group.found[:self.palette_["elements"]]] if group else []
        self.HEIGHT = max(1, len(self.found)) * self.ROW
        self.updateGeometry()
        self.update()

    def draw(self, painter):
        strong, step = text_font(self.palette_, 12, strong=True), grown(self.palette_, self.ROW)
        left = max((QFontMetrics(strong).horizontalAdvance(label) for label, _part in self.found), default=30) + 10
        for place, (label, part) in enumerate(self.found):
            row = QRectF(0, place * step, self.width(), step)
            painter.setFont(strong)
            painter.setPen(self.color("text"))
            painter.drawText(row, int(Qt.AlignVCenter | Qt.AlignLeft), label)
            painter.setFont(self.small())
            painter.setPen(self.color("text_muted"))
            painter.drawText(row, int(Qt.AlignVCenter | Qt.AlignRight), f"{part:.0f}%" if part >= 0.95 else f"{part:.1f}%")
            bar = QRectF(left, row.center().y() - 5, self.width() - left - grown(self.palette_, 48), 10)
            painter.setPen(Qt.NoPen)
            painter.setBrush(self.color("track"))
            painter.drawRoundedRect(bar, 3, 3)
            painter.setBrush(self.color("accent" if part >= 100 * NAMED_FROM else "bars"))
            painter.drawRoundedRect(QRectF(bar.left(), bar.top(), max(bar.width() * part / 100, 2), bar.height()), 3, 3)


class SizeChart(_Chart):
    """How many particles have each size, on a log scale."""

    HEIGHT = 140

    def __init__(self, palette, parent=None):
        super().__init__(palette, parent)
        self.counts, self.edges = np.zeros(0), np.zeros(0)

    def show_sizes(self, counts, edges):
        """Show another histogram, see :func:`results.cluster.groups.size_bins`."""
        self.counts, self.edges = counts, edges
        self.update()

    def draw(self, painter):
        if not len(self.counts):
            return
        base, width = self.height() - grown(self.palette_, BOTTOM), self.width() - 8
        low, high = np.log10(self.edges[0]), np.log10(self.edges[-1])

        def across(value):
            return 4 + width * (np.log10(value) - low) / (high - low)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self.color("accent", 0.65))
        for count, start, end in zip(self.counts, self.edges[:-1], self.edges[1:]):
            tall = (base - TOP) * count / self.counts.max()
            painter.drawRect(QRectF(across(start), base - tall, max(across(end) - across(start) - 1, 1), tall))
        painter.setPen(QPen(self.color("text_muted"), 1))
        painter.drawLine(QPointF(0, base), QPointF(self.width(), base))
        powers = [10.0 ** power for power in range(int(np.ceil(low)), int(np.floor(high)) + 1)]
        if len(powers) < 2:
            powers = [float(f"{value:.1g}") for value in (self.edges[0], self.edges[len(self.edges) // 2], self.edges[-1])]
        for value in powers:
            x = min(max(across(value), 24), self.width() - 24)
            painter.drawText(QRectF(x - 60, base + 3, 120, self.height() - base - 3), int(Qt.AlignCenter), number(value))
