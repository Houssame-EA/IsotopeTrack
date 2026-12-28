"""The pictures of the Equations window.

That of the Sensitivity is drawn from the numbers of the worked example, in the
colours of the theme and for the pixels of the screen. Those of the Transport
Rate are files in ``images/``, each with its source and how to read it.
"""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from tools.equations_reference import REFERENCES, Prose
from tools.interactive_guide import get_resource_path
from tools.theme import theme

_itk_log = logging.getLogger("IsotopeTrack.tools.equations_figures")

BLUE, ORANGE = ("#257de0", "#338ced"), ("#e0621f", "#e76624")
"""The colours of the series, on light and on dark."""

SMALL, USUAL, LARGE = 9.5, 10.5, 13.0
"""Sizes of the texts in points."""

SELENIUM = ((0, 0), (2, 4824), (5, 12059), (10, 24118), (20, 48236))
"""The standards of the worked example of the Sensitivity: ppb and counts/s of ⁸⁰Se."""

BLANK_SPREAD = 456
"""The standard deviation of its blank, in counts/s."""

METHODS = f"""
<p>Diameters of the same silver particles with the transport efficiency (TE) of three methods: waste collection
(WC, 14.4 %), particle size (8.8 %) and particle frequency (f(Ip), 8.4 %). DCS is a measurement with another
instrument. A TE that is too high gives diameters that are too large.
Figure 3 of <a href="{REFERENCES['pace2011']['url']}">Pace 2011</a>.</p>"""
"""The text below the first picture of the Transport Rate."""

ERRORS = """
<p>What a wrong transport efficiency (TE) does to the results. The error is (true − found) ÷ true here, so a point
below 0 % is a result that is too high. A TE that is 50 % too low gives twice the particles per mL (−100 %) and a
diameter that is 21 % too small (+21 %).</p>"""
"""The text below the second picture of the Transport Rate."""


class Ink:
    """The colours of a picture.

    Attributes:
        text (str): Of titles and values.
        soft (str): Of axes and notes.
        line (str): Of thin lines.
        ground (str): Behind the picture.
        blue (str): Of the first series.
        orange (str): Of the second one.
    """

    def __init__(self):
        p, dark = theme.palette, theme.is_dark
        self.text, self.soft, self.line, self.ground = p.text_primary, p.text_secondary, p.border, p.plot_bg
        self.blue, self.orange = (pair[dark] for pair in (BLUE, ORANGE))


# ── The pictures ───────────────────────────────────────────────────────


def draw_sensitivity(figure, ink):
    """The slope of the standards, and the limits that follow from the noise of the blank.

    Args:
        figure (matplotlib.figure.Figure): An empty figure.
        ink (Ink): The colours.
    """
    ppb, counts = np.array(SELENIUM, dtype=float).T
    slope = float(ppb @ counts / (ppb @ ppb))
    left, right = figure.subplots(1, 2, width_ratios=(1.25, 1))
    _axes(left, ink, "The slope is the sensitivity", "Concentration (ppb)", "Signal (cps)")
    left.plot([0, 21.5], [0, 21.5 * slope], color=ink.blue, linewidth=1.8, zorder=2)
    left.plot([10, 20, 20], [counts[3], counts[3], counts[4]], color=ink.orange, linewidth=1.4, linestyle=(0, (4, 3)))
    left.plot(ppb, counts, "o", color=ink.blue, markersize=7, markeredgecolor=ink.ground, markeredgewidth=1.4, zorder=3)
    left.annotate("ΔC = 10 ppb", (15, counts[3]), (0, -5), textcoords="offset points", ha="center", va="top",
                  color=ink.orange, fontsize=USUAL)
    left.annotate(f"ΔS = {_spaced(counts[4] - counts[3])} cps", (20, (counts[3] + counts[4]) / 2), (6, 0),
                  textcoords="offset points", ha="left", va="center", color=ink.orange, fontsize=USUAL)
    left.text(0.99, 0.06, f"$a = \\Delta S\\,/\\,\\Delta C$ = {_spaced(slope)} cps/ppb", transform=left.transAxes, ha="right",
              va="bottom", color=ink.text, fontsize=LARGE)
    left.set(xlim=(-0.8, 28), ylim=(-2500, 56000), xticks=(0, 5, 10, 15, 20), yticks=(0, 20000, 40000))
    left.set_yticklabels(["0", "20 000", "40 000"])

    _axes(right, ink, "The blank gives the limits", "Concentration (ppb)", "")
    right.plot([0, 2.6], [0, 2.6 * slope], color=ink.blue, linewidth=1.8, zorder=2)
    right.axhspan(0, BLANK_SPREAD, color=ink.soft, alpha=0.18, linewidth=0)
    right.text(0.66, BLANK_SPREAD, "blank noise, σ", ha="left", va="bottom", color=ink.soft, fontsize=SMALL)
    for times, name, away, side, on in ((3, "LOD", (9, -1), "left", "center"), (10, "LOQ", (-7, 5), "right", "bottom")):
        height, place = times * BLANK_SPREAD, times * BLANK_SPREAD / slope
        right.plot([0, place, place], [height, height, 0], color=ink.orange, linewidth=1.4, linestyle=(0, (4, 3)))
        right.plot([place], [height], "o", color=ink.orange, markersize=7, markeredgecolor=ink.ground,
                   markeredgewidth=1.4, zorder=3)
        right.annotate(f"{name} {place:.2f} ppb", (place, height), away, textcoords="offset points", ha=side, va=on,
                       color=ink.text, fontsize=USUAL, fontweight="bold")
    right.set(xlim=(0, 2.6), ylim=(0, 6200), xticks=(0, 1, 2), yticks=(0, 3 * BLANK_SPREAD, 10 * BLANK_SPREAD))
    right.set_yticklabels(["0", "3 σ", "10 σ"])


def _axes(axes, ink, title, below, beside):
    """The look of a plot: its title at the left, and no lines but the two axes."""
    axes.set_title(title, loc="left", color=ink.text, fontsize=LARGE, fontweight="bold", pad=10)
    axes.set_xlabel(below, color=ink.soft, fontsize=USUAL)
    axes.set_ylabel(beside, color=ink.soft, fontsize=USUAL)
    axes.set_facecolor("none")
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(ink.soft)
    axes.tick_params(colors=ink.soft, labelsize=USUAL, length=4)


def _spaced(number):
    """A whole number with a space between the thousands, as in the texts of the window."""
    return f"{number:,.0f}".replace(",", "\u202f")


# ── The widget ─────────────────────────────────────────────────────────


class EquationFigure(QWidget):
    """A picture on a card. It is drawn again for another width, another screen and another theme."""

    WIDEST = 900
    ROUND = 10

    def __init__(self, draw, height, about, parent=None):
        """Make the card; the picture is drawn when the card is shown.

        Args:
            draw (callable): One of the functions of this file.
            height (int): Its height in pixels.
            about (str): What it shows, for screen readers.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._draw, self._picture = draw, None
        self.setFixedHeight(height)
        self.setMaximumWidth(self.WIDEST)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(about)
        self._later = QTimer(self, singleShot=True, interval=120)
        self._later.timeout.connect(self._renew)
        theme.themeChanged.connect(self._renew)

    def sizeHint(self):
        """As wide as it can be."""
        return QSize(self.WIDEST, self.height())

    def resizeEvent(self, event):
        """Draw the picture for the new width, as soon as the width stays the same."""
        super().resizeEvent(event)
        if self._picture is not None:
            self._later.start()

    def _renew(self, *_):
        self._picture = None
        self.update()

    def _render(self):
        """The picture as an image with the pixels of the screen, None when it cannot be drawn."""
        try:
            from matplotlib import rc_context
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            from matplotlib.figure import Figure

            from results.figure_builder.core.styles import font_stack
            fonts, math = font_stack("Times New Roman")
            sharp = self.devicePixelRatioF()
            with rc_context({"font.family": fonts, "mathtext.fontset": math}):
                figure = Figure((self.width() / 96, self.height() / 96), dpi=96 * sharp, layout=None)
                figure.patch.set_alpha(0)
                self._draw(figure, Ink())
                if figure.axes and not figure.subfigs:
                    figure.tight_layout(pad=1.4, w_pad=2.0)
                canvas = FigureCanvasAgg(figure)
                canvas.draw()
            pixels = canvas.buffer_rgba()
            height, width = pixels.shape[:2]
            image = QImage(bytes(pixels), width, height, 4 * width, QImage.Format.Format_RGBA8888).copy()
            image.setDevicePixelRatio(sharp)
            return image
        except Exception:
            _itk_log.exception("Could not draw a picture of the Equations window")
            return None

    def paintEvent(self, _event):
        """Draw the card, and the picture on it."""
        if self._picture is None or self._picture.devicePixelRatio() != self.devicePixelRatioF():
            self._picture = self._render()
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        card = QPainterPath()
        card.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.ROUND, self.ROUND)
        painter.fillPath(card, QColor(theme.palette.plot_bg))
        painter.setPen(QPen(QColor(theme.palette.border), 1))
        painter.drawPath(card)
        if self._picture is not None:
            size = self._picture.deviceIndependentSize()
            width = min(size.width(), self.width())
            shown = QRectF(0, 0, width, size.height() * width / size.width())
            shown.moveCenter(QRectF(self.rect()).center())
            painter.drawImage(shown, self._picture)
        painter.end()


class SavedFigure(QWidget):
    """A picture from a file, with all its pixels, and a text below it."""

    HIGHEST = 400
    MARGIN = 8

    def __init__(self, file, about, below, parent=None):
        """Load the picture.

        Args:
            file (str): Its name in ``images/``.
            about (str): What it shows, for screen readers.
            below (str): Rich text that tells where it is from and how to read it.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.picture = QPixmap(str(get_resource_path(f"images/{file}")))
        if self.picture.isNull():
            _itk_log.warning("The picture %s is missing", file)
        self.setAccessibleName(about)
        self.text = Prose(below, 12)
        self._space = QWidget()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 6)
        column.setSpacing(6)
        column.addWidget(self._space)
        column.addWidget(self.text)
        shown = self.picture.size().scaled(QSize(10_000, self.HIGHEST - 2 * self.MARGIN), Qt.AspectRatioMode.KeepAspectRatio)
        self._space.setFixedHeight(shown.height() + 2 * self.MARGIN)
        self._width = shown.width()

    def paintEvent(self, _event):
        """Draw the picture on a white card, smaller when the window is narrow."""
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(self._space.geometry())
        card = QRectF(0, 0, min(self._width + 4 * self.MARGIN, room.width()), room.height()).adjusted(0.5, 0.5, -0.5, -0.5)
        card.moveCenter(room.center())
        painter.setPen(QPen(QColor(theme.palette.border), 1))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(card, EquationFigure.ROUND, EquationFigure.ROUND)
        if not self.picture.isNull():
            inner = card.adjusted(self.MARGIN, self.MARGIN, -self.MARGIN, -self.MARGIN)
            size = self.picture.size().toSizeF().scaled(inner.size(), Qt.AspectRatioMode.KeepAspectRatio)
            shown = QRectF(0, 0, size.width(), size.height())
            shown.moveCenter(inner.center())
            painter.drawPixmap(shown, self.picture, QRectF(self.picture.rect()))
        painter.end()


def figures_of(topic):
    """The pictures of a page of the Equations window.

    Args:
        topic (str): ``"sensitivity"`` or ``"transport"``.

    Returns:
        list[QWidget]: The pictures from the top; none for another page.
    """
    if topic == "sensitivity":
        return [EquationFigure(draw_sensitivity, 300, "The slope of the standards, and the limits from the noise of the blank")]
    if topic == "transport":
        return [SavedFigure("methods.png", "The size distributions that three transport efficiencies give", METHODS),
                SavedFigure("transport_effect.png", "The error of the results for an error of the transport efficiency", ERRORS)]
    return []
