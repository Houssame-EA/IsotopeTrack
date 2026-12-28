"""The shots of the laser: the signal of a line over the time with a mark for each shot, and the mean of all shots."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QLineF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.laser.shots import mean_shot
from core.model import Isotope
from tools.theme import theme
from ui.laser.picture import FONT
from ui.laser.profile import COLORS, AmountAxis
from widget.page_window import button, label

MARKS = ("#8b95a1", "#7d8590")
"""Colour of the shots, on light and on dark: grey, because no curve is grey."""

MOST_MARKS = 60
"""More shots than this are not marked one by one."""

MEAN_PART = 2
"""Height of the mean of all shots, where the signal over the time has 3."""

FEW_SHOTS = 12
"""So many shots are shown at first."""

NOT_THE_SAME = 1.0
"""The delay in use is worth a word when it is so many spectra from the measured one."""


class _Marks(pg.GraphicsObject):
    """A line from the bottom to the top of the plot for each shot, as long as they are not too many."""

    def __init__(self):
        super().__init__()
        self.times, self.color = np.empty(0), QColor(MARKS[0])

    def show_times(self, times):
        """Mark other shots."""
        self.times = times
        self.update()

    def boundingRect(self):
        """All that is in view."""
        view = self.getViewBox()
        return QRectF(0, 0, 1, 1) if view is None else view.viewRect()

    def viewRangeChanged(self):
        """Draw the shots that came into view."""
        self.prepareGeometryChange()
        self.update()

    def in_view(self):
        """np.ndarray: The shots in view; none when they are too many."""
        view = self.boundingRect()
        first, last = np.searchsorted(self.times, (view.left(), view.right()))
        return self.times[first:last] if last - first <= MOST_MARKS else np.empty(0)

    def paint(self, painter, *_args):
        """Draw the lines."""
        view = self.boundingRect()
        pen = QPen(self.color, 1)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawLines([QLineF(time, view.top(), time, view.bottom()) for time in self.in_view()])


class ShotsView(QWidget):
    """The signal over the time, and the mean of all shots, from which the delay can be read."""

    line_chosen = Signal()
    """Another line is to be shown."""

    delay_chosen = Signal(float)
    """The time from a shot to its signal, in s."""

    def __init__(self, parent=None):
        """Make both plots, still empty."""
        super().__init__(parent)
        self.signal, self.places, self.delay, self.measured = None, {}, 0.0, None
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(label("Line", "pageAbout"))
        self.line = QComboBox()
        self.line.setMinimumContentsLength(10)
        self.line.activated.connect(lambda _index: self.line_chosen.emit())
        row.addWidget(self.line)
        self._about = label("", "cardNote")
        row.addWidget(self._about, 1)
        self.whole_button = button("Whole line", self.show_whole, "linkBtn")
        self.few_button = button(f"{FEW_SHOTS} shots", self.show_few, "linkBtn", "The shots in the middle of the line")
        row.addWidget(self.whole_button)
        row.addWidget(self.few_button)
        column.addLayout(row)
        self.trace = pg.PlotWidget(axisItems={"left": AmountAxis("left")})
        self.marks = _Marks()
        self.trace.addItem(self.marks, ignoreBounds=True)
        self.trace.setDownsampling(auto=True, mode="peak")
        self.trace.setClipToView(True)
        self.trace.getViewBox().sigXRangeChanged.connect(lambda *_: self._fit_height())
        column.addWidget(self.trace, 3)
        self._too_long = label("", "cardNote", wrap=True)
        column.addWidget(self._too_long)
        row = QHBoxLayout()
        self.mean = pg.PlotWidget(axisItems={"left": AmountAxis("left")})
        self.mean_marks = _Marks()
        self.mean.addItem(self.mean_marks, ignoreBounds=True)
        self.begins = pg.InfiniteLine(angle=90, movable=True)
        self.begins.sigPositionChangeFinished.connect(self._moved)
        self.mean.addItem(self.begins, ignoreBounds=True)
        row.addWidget(self.mean, 1)
        self._card = self._build_facts()
        row.addWidget(self._card)
        column.addLayout(row, MEAN_PART)
        self._column = column
        for plot in (self.trace, self.mean):
            plot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            plot.setMenuEnabled(False)
            plot.hideButtons()
        self.mean.setMouseEnabled(False, False)
        self.trace.setMouseEnabled(True, False)
        self._legend = self.trace.addLegend(offset=(-12, 6))
        self._legend.setZValue(10)
        self.apply_theme()

    def _build_facts(self):
        card = QWidget()
        card.setFixedWidth(236)
        inside = QVBoxLayout(card)
        inside.setContentsMargins(6, 0, 0, 0)
        inside.setSpacing(6)
        inside.addWidget(label("Mean of all shots", "cardTitle"))
        grid = QGridLayout()
        grid.setVerticalSpacing(4)
        self.told = {}
        for number, name in enumerate(("Signal begins after", "Half width", "Washout to 10 %", "Left at the next shot")):
            grid.addWidget(label(name, "pageAbout"), number, 0)
            self.told[name] = label("", "cardTitle")
            self.told[name].setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(self.told[name], number, 1)
        inside.addLayout(grid)
        self.advice = label("", "cardNote", wrap=True)
        inside.addWidget(self.advice)
        self.use_button = button("", lambda: self.delay_chosen.emit(self.measured), "primaryBtn",
                                 "Move the shots by the measured time, in all images of this window")
        inside.addWidget(self.use_button)
        inside.addStretch()
        return card

    def apply_theme(self):
        """Use the colours of the theme, and the font of the figures."""
        p = theme.palette
        ink, ground = QColor(p.plot_fg), QColor(p.plot_bg)
        for plot in (self.trace, self.mean):
            plot.setBackground(p.plot_bg)
            for side in ("left", "bottom"):
                axis = plot.getAxis(side)
                axis.setStyle(tickFont=QFont(FONT, 13), autoExpandTextSpace=True)
                axis.setPen(ink)
                axis.setTextPen(ink)
        style = {"font-family": FONT, "font-size": "14pt", "color": p.plot_fg}
        self.trace.setLabel("bottom", "Time (s)", **style)
        self.trace.setLabel("left", "counts/s", **style)
        self.mean.setLabel("bottom", "Time after a shot (ms)", **style)
        self.mean.setLabel("left", "counts/s", **style)
        ground.setAlpha(215)
        self._legend.setBrush(ground)
        self._legend.setLabelTextColor(ink)
        self._legend.setLabelTextSize("13pt")
        for _, name in self._legend.items:
            name.setText(name.text)
        for marks in (self.marks, self.mean_marks):
            marks.color = QColor(MARKS[theme.is_dark])
            marks.update()
        self.begins.setPen(pg.mkPen("#e0621f", width=2, style=Qt.PenStyle.DashLine))
        self.begins.setHoverPen(pg.mkPen("#e0621f", width=4))

    def list_lines(self, names, chosen=0):
        """Offer the lines of an image.

        Args:
            names (list[str]): Their names.
            chosen (int): The one that is shown.
        """
        self.line.blockSignals(True)
        self.line.clear()
        self.line.addItems(names)
        self.line.setCurrentIndex(chosen)
        self.line.blockSignals(False)

    def show_signal(self, signal, delay, measured):
        """Show the signal of a line.

        Args:
            signal (core.laser.image.LineSignal): What was measured.
            delay (float): Time from a shot to its signal that is used, in s.
            measured (float | None): The one that the signal shows.
        """
        self.signal, self.measured = signal, measured
        self.show_delay(delay)
        self.show_few()

    def show_isotopes(self, places):
        """Draw the curves of other isotopes.

        Args:
            places (dict[str, int]): The place of the mass by isotope, such as ``"27Al"``.
        """
        self.places = places
        for curve in self.trace.listDataItems():
            self.trace.removeItem(curve)
        for curve in self.mean.listDataItems():
            self.mean.removeItem(curve)
        if self.signal is None:
            return
        dwell, first = self.signal.dwell, None
        times = (np.arange(len(self.signal.counts)) + 0.5) * dwell
        for number, (name, place) in enumerate(places.items()):
            rate = self.signal.counts[:, place] / dwell
            pen = pg.mkPen(COLORS[number % len(COLORS)], width=2)
            self.trace.plot(times, rate, name=Isotope.named(name).superscript, pen=pg.mkPen(COLORS[number % len(COLORS)], width=1))
            mean = mean_shot(rate, dwell, self.signal.shots)
            if mean is not None:
                first = first or mean
                self.mean.plot(1000 * np.append(mean.times, mean.times + mean.period), np.tile(mean.values, 2), pen=pen)
        self._tell(first)
        self._fit_height()

    def show_delay(self, delay):
        """Move the marks of the shots to another delay.

        Args:
            delay (float): In s.
        """
        self.delay = delay
        if self.signal is not None:
            self.marks.show_times(self.signal.shots + delay)

    def _tell(self, mean):
        """Write what the mean of all shots shows."""
        shots, dwell = self.signal.shots, self.signal.dwell
        period = float(np.median(np.diff(shots))) if len(shots) > 1 else 0.0
        self._about.setText(f"{len(shots):,} shots, {1000 * period:.4g} ms apart, {1000 * dwell:.4g} ms for a spectrum"
                            if period else "No shots were found in the file.")
        for part in (self.mean, self._card):
            part.setVisible(mean is not None)
        self._too_long.setVisible(mean is None and period > 0)
        self._column.setStretch(self._column.count() - 1, 0 if mean is None else MEAN_PART)
        if mean is None:
            self._too_long.setText(f"A spectrum takes {1000 * dwell:.4g} ms and the next shot comes after {1000 * period:.4g} ms, "
                                   "so single shots cannot be seen. For that, measure with about 1 ms for a spectrum.")
            return
        for name, value in (("Signal begins after", self.measured), ("Half width", mean.width),
                            ("Washout to 10 %", mean.washout)):
            self.told[name].setText("–" if value is None else f"{1000 * value:.1f} ms")
        self.told["Left at the next shot"].setText(f"{100 * mean.rest:.0f} %")
        span = 2000 * mean.period
        self.mean_marks.show_times(1000 * mean.period * np.arange(3))
        self.begins.blockSignals(True)
        self.begins.setValue(1000 * (self.delay if self.delay < 2 * mean.period else self.delay % mean.period))
        self.begins.blockSignals(False)
        top = max((np.nanmax(curve.yData) for curve in self.mean.listDataItems()), default=1.0)
        self.mean.setRange(xRange=(0, span), yRange=(0, max(top, 1e-9) * 1.1), padding=0)
        self._advise(dwell)

    def _advise(self, dwell):
        """Suggest the measured delay when another one is used."""
        away = self.measured is not None and abs(self.measured - self.delay) > NOT_THE_SAME * dwell
        self.use_button.setVisible(away)
        if self.measured is None:
            self.advice.setText("The beginning of the signal could not be found.")
        elif away:
            self.advice.setText(f"The shots are moved by {1000 * self.delay:.1f} ms, but the signal begins after "
                                f"{1000 * self.measured:.1f} ms. You can also drag the dashed line.")
            self.use_button.setText(f"Use {1000 * self.measured:.1f} ms")
        else:
            self.advice.setText("The shots are moved to the beginning of their signal.")

    def _moved(self, line):
        """The user has dragged the delay."""
        self.delay_chosen.emit(max(0.0, line.value() / 1000))

    def show_whole(self):
        """Show the whole line, with the gas blank before it."""
        if self.signal is not None:
            self.trace.setXRange(0, len(self.signal.counts) * self.signal.dwell, padding=0)

    def show_few(self):
        """Show some shots in the middle of the line, and at least some spectra."""
        if self.signal is None:
            return
        shots, dwell = self.signal.shots, self.signal.dwell
        if len(shots) < 2:
            self.show_whole()
            return
        first = max(0, len(shots) // 2 - FEW_SHOTS // 2)
        last = min(len(shots) - 1, first + FEW_SHOTS)
        begin, end = shots[first] + self.delay, shots[last] + self.delay
        more = max(0.0, 2 * FEW_SHOTS * dwell - (end - begin)) / 2
        self.trace.setXRange(begin - more, end + more, padding=0.01)

    def _fit_height(self):
        """Fit the height to what is in view."""
        if self.signal is None or not self.places:
            return
        first, last = self.in_view()
        part = self.signal.counts[first:last, list(self.places.values())]
        top = float(np.nanmax(part)) / self.signal.dwell if part.size and np.isfinite(part).any() else 1.0
        self.trace.setYRange(0, max(top, 1e-9) * 1.12, padding=0)

    def in_view(self):
        """tuple[int, int]: The first spectrum in view, and the one after the last."""
        (left, right), count = self.trace.viewRange()[0], len(self.signal.counts)
        return (min(max(0, int(left / self.signal.dwell)), count - 1),
                min(max(1, int(np.ceil(right / self.signal.dwell))), count))

    def curves(self):
        """The curves in view, for other places.

        Returns:
            tuple[np.ndarray, dict[str, np.ndarray], np.ndarray]: Time in s, counts/s by isotope,
            and the marked shots.
        """
        first, last = self.in_view()
        dwell = self.signal.dwell
        return ((np.arange(first, last) + 0.5) * dwell,
                {name: self.signal.counts[first:last, place] / dwell for name, place in self.places.items()},
                self.marks.in_view())

    def forget(self):
        """Let go of the signal, which can be large."""
        self.signal = None
        self.show_isotopes({})
