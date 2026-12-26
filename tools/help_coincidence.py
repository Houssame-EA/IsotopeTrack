"""The page "Coincidence" of the Detection Methods window.

It shows real events, and what both methods of the app make of them. The
decisions come from the code of the detection, not from this page.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.coincidence import CENTRE, DEFAULT_PERCENTAGE, LABELS, OVERLAP
from core.detection import coincidence
from core.detection.particles import particles_from_peaks
from tools.help_coincidence_data import DWELL_S, EVENTS, SAMPLES
from tools.help_dialogs import (
    _hide_empty_legend,
    _left_column,
    _params_card,
    _plot_card,
    _section_label,
    _steps_card,
)
from tools.help_plot import HelpPlot
from tools.theme import theme

DWELL_MS = DWELL_S * 1e3
COLORS = ("#2f8be6", "#f47230", "#00a383")
"""One colour for each isotope of an event."""

RAISED = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")

STEPS = (
    "<b>Overlap</b> puts two peaks in one particle when they share enough of their time. "
    "Two particles that only come close can overlap too.",
    "<b>Peak centre (Dev new)</b> takes the moment when half of the counts of each peak have "
    "arrived. All elements of one particle arrive together, so their centres are close.",
    "It looks at the distances between all peaks of your samples. Real particles make a narrow "
    "peak, chance makes a flat line. The narrow peak gives the <b>allowed distance</b>.",
    "Without a narrow peak, nothing is put together.",
)
EQUATIONS = (
    "Overlap:  shared time / time of the shorter peak  ≥  percentage",
    "Peak centre:  | t<sub>2</sub> − t<sub>1</sub> − usual distance |  ≤  allowed distance",
)
NOTE = (
    "Some elements always come a little earlier (Pb, Bi) or later (Cu, Ni); this is learned too. "
    "Overlap misses peaks of one dwell, so use Peak centre from a dwell time of about 0.4 ms on. "
    "Peak centre needs about 15 particles with two elements to learn from.")


def written(isotope):
    """Name of an isotope with a raised mass number, ``"56Fe"`` as ⁵⁶Fe."""
    element = isotope.lstrip("0123456789")
    return isotope[:len(isotope) - len(element)].translate(RAISED) + element


def overlap_of(event):
    """Part of the shorter peak that the first two peaks of an event share.

    Args:
        event (dict): One of :data:`tools.help_coincidence_data.EVENTS`.

    Returns:
        float: In %, 0 when they do not touch.
    """
    one, other = event["peaks"][:2]
    shared = min(one["last"], other["last"]) - max(one["first"], other["first"])
    return 100 * max(shared, 0) / min(p["last"] - p["first"] for p in (one, other))


def centres_of(event):
    """Centre of each peak of an event, in dwells."""
    return [float(coincidence.centres(np.array(peak["signal"]), 0.0, [peak["first"]],
                                      [peak["last"]])[0]) for peak in event["peaks"]]


def rule_of(event):
    """What was learned from the samples of an event, None when nothing was."""
    saved = SAMPLES[event["sample"]]["rule"]
    return coincidence.Rule.from_project(saved) if saved else None


def allowed_between(rule, one, other):
    """The distances at which two isotopes are one particle, in ms.

    Args:
        rule (coincidence.Rule): What was learned.
        one (str): Name of the first isotope.
        other (str): Name of the second.

    Returns:
        tuple[float, float]: The lowest and the highest.
    """
    usual = rule.offsets.get(other, 0.0) - rule.offsets.get(one, 0.0)
    return (usual - rule.half_width) * 1e3, (usual + rule.half_width) * 1e3


def particles_in(event, method, percentage):
    """Number of particles that a method of the app makes of an event.

    Args:
        event (dict): One of :data:`tools.help_coincidence_data.EVENTS`.
        method (str): One of :data:`app.coincidence.LABELS`.
        percentage (float): For the overlap method.

    Returns:
        int: The number.
    """
    peaks = event["peaks"]
    names = [peak["isotope"] for peak in peaks]
    first, last = ([peak[side] for peak in peaks] for side in ("first", "last"))
    counts = [sum(peak["signal"][peak["first"]:peak["last"] + 1]) for peak in peaks]
    if method == OVERLAP:
        return len(particles_from_peaks(first, last, names, counts, percentage))
    found = coincidence.Peaks(np.arange(len(peaks)), np.array(first), np.array(last),
                              np.array(counts), np.array(centres_of(event)))
    return len(set(coincidence.group(found, rule_of(event), DWELL_S, names).tolist()))


def _say(count):
    return "one particle" if count == 1 else f"{('two', 'three')[count - 2]} particles"


class CoincidenceVisualizer(QWidget):
    """Explanation, a choice of real events, and what each method decides."""

    def __init__(self, parent=None):
        """Build the page.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.example = QComboBox()
        self.example.addItems([event["label"] for event in EVENTS])
        self.method = QComboBox()
        for key in (CENTRE, OVERLAP):
            self.method.addItem(LABELS[key], key)
        self.percentage = QDoubleSpinBox()
        self.percentage.setRange(1, 100)
        self.percentage.setDecimals(0)
        self.percentage.setSuffix(" %")
        self.percentage.setValue(DEFAULT_PERCENTAGE)
        settings = _params_card([
            ("Event", self.example, None, "Peaks that were measured close together."),
            ("Coincidence", self.method, None, "Coincidence, above the parameters table."),
            ("Overlap", self.percentage, 1, "The percentage beside it, 70 % in a new project."),
        ])
        self.example.setFixedWidth(196)
        self.method.setFixedWidth(196)
        self._percentage_row = settings.rows["Overlap"]

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        root.addWidget(_left_column([
            _section_label("How it works"), _steps_card(STEPS, EQUATIONS, NOTE),
            _section_label("Try it on a real event"), settings]))
        root.addLayout(self._build_result(), 1)
        for changed in (self.example.currentIndexChanged, self.method.currentIndexChanged,
                        self.percentage.valueChanged):
            changed.connect(self.redraw)
        self.redraw()

    def _build_result(self):
        """The decisions, the signal of the event, and the distances in its samples."""
        right = QVBoxLayout()
        right.setSpacing(6)
        right.addWidget(_section_label("Result"))
        card = QFrame()
        card.setObjectName("helpPanel")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(16, 10, 16, 10)
        inside.setSpacing(6)
        self._head = QLabel()
        self._head.setObjectName("helpResultHead")
        inside.addWidget(self._head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        self._lines = {}
        for row, key in enumerate((CENTRE, OVERLAP)):
            mark, text = QLabel(), QLabel()
            text.setObjectName("helpStepText")
            text.setTextFormat(Qt.TextFormat.RichText)
            grid.addWidget(mark, row, 0)
            grid.addWidget(text, row, 1)
            self._lines[key] = mark, text
        grid.setColumnStretch(1, 1)
        inside.addLayout(grid)
        right.addWidget(card)
        right.addSpacing(4)

        self._sample = _section_label("")
        right.addWidget(self._sample)
        self._signal = HelpPlot()
        self._signal.setLabel("bottom", "Time (ms)")
        self._signal_card = _plot_card(self._signal, "")
        right.addWidget(self._signal_card, 3)
        right.addSpacing(4)
        self._distances_title = _section_label("")
        right.addWidget(self._distances_title)
        self._distances = HelpPlot()
        self._distances.setLabel("left", "Pairs")
        self._distances.setLabel("bottom", "Distance between the centres (ms)")
        self._distances_card = _plot_card(self._distances, "")
        right.addWidget(self._distances_card, 2)
        return right

    def redraw(self, *_):
        """Show the chosen event and what the methods make of it."""
        event = EVENTS[max(self.example.currentIndex(), 0)]
        chosen = self.method.currentData()
        self._percentage_row.setVisible(chosen == OVERLAP)
        centres = centres_of(event)
        distance = (centres[1] - centres[0]) * DWELL_MS
        self._show_decisions(event, chosen, distance)
        self._draw_signal(event, centres)
        self._draw_distances(event, distance)

    def _show_decisions(self, event, chosen, distance):
        """Say how many particles each method makes, and whether that is right."""
        p, percentage = theme.palette, self.percentage.value()
        counts = {key: particles_in(event, key, percentage) for key in self._lines}
        self._head.setText(_say(counts[chosen]).capitalize())
        rule, share = rule_of(event), overlap_of(event)
        if rule is None:
            reason = f"distance {distance:.2f} ms, no narrow peak in these samples"
        else:
            low, high = allowed_between(rule, *(peak["isotope"] for peak in event["peaks"][:2]))
            reason = f"distance {distance:.2f} ms, allowed {low:.2f} to {high:.2f} ms"
        sign = "≥" if share >= percentage else "&lt;"
        said = {CENTRE: f"<b>Peak centre:</b> {reason}".replace("-", "−"),
                OVERLAP: f"<b>Overlap:</b> {share:.0f} % {sign} {percentage:.0f} %"}
        for key, (mark, text) in self._lines.items():
            right = counts[key] == event["particles"]
            mark.setText("✓" if right else "✗")
            mark.setStyleSheet(f"color: {p.success if right else p.danger}; font-weight: 700;")
            text.setText(f"{said[key]}  →  {_say(counts[key])}")

    def _draw_signal(self, event, centres):
        """Draw the peaks with their integrated part and their centres."""
        plot, peaks = self._signal, event["peaks"]
        plot.clear()
        _hide_empty_legend(plot)
        relative = len(peaks) > 2
        time = np.arange(len(peaks[0]["signal"])) * DWELL_MS
        highest = 0.0
        for color, peak, centre in zip(COLORS, peaks, centres):
            signal = np.array(peak["signal"])
            if relative:
                signal = signal / signal.max() * 100
            highest = max(highest, signal.max())
            within = slice(peak["first"], peak["last"] + 1)
            area = pg.mkColor(color)
            area.setAlpha(45)
            plot.addItem(pg.FillBetweenItem(
                pg.PlotDataItem(time[within], signal[within]),
                pg.PlotDataItem(time[within], np.zeros(len(time[within]))), brush=pg.mkBrush(area)))
            plot.plot(time, signal, pen=pg.mkPen(color, width=2))
            plot.addItem(pg.InfiniteLine(pos=centre * DWELL_MS, angle=90, pen=pg.mkPen(
                color, width=2, style=Qt.PenStyle.DashLine)))
        plot.setLabel("left", "% of the maximum" if relative else "Counts per dwell")
        plot.setYRange(0, highest * 1.1, padding=0)
        plot.setXRange(0, time[-1], padding=0.01)
        self._sample.setText(
            f"{SAMPLES[event['sample']]['name']}, dwell time {DWELL_S * 1e6:.1f} µs")
        self._signal_card.key.setText("&nbsp;&nbsp;&nbsp;".join(
            [f"<span style='color:{color};font-weight:700'>—</span>&nbsp;{written(peak['isotope'])}"
             for color, peak in zip(COLORS, peaks)] + ["- -&nbsp;centre"]))

    def _draw_distances(self, event, distance):
        """Draw the distances in the samples of the event, chance, and what is allowed."""
        plot, sample, rule = self._distances, SAMPLES[event["sample"]], rule_of(event)
        plot.clear()
        _hide_empty_legend(plot)
        pairs = np.array(sample["pairs"])
        middle = (np.arange(len(pairs)) + 0.5) / 2 - len(pairs) / 4
        plot.addItem(pg.BarGraphItem(x=middle * DWELL_MS, height=pairs, width=0.42 * DWELL_MS,
                                     brush=pg.mkBrush(COLORS[0]), pen=pg.mkPen(None)))
        plot.addItem(pg.InfiniteLine(pos=sample["chance"], angle=0, pen=pg.mkPen(COLORS[1], width=2)))
        key = [f"<span style='color:{COLORS[0]};font-weight:700'>▮</span>&nbsp;pairs",
               f"<span style='color:{COLORS[1]};font-weight:700'>—</span>&nbsp;by chance"]
        if rule is not None:
            shade = pg.mkColor(COLORS[0])
            shade.setAlpha(45)
            region = pg.LinearRegionItem(allowed_between(rule, *sample["isotopes"]), movable=False,
                                         brush=pg.mkBrush(shade), pen=pg.mkPen(None))
            region.setZValue(-5)
            plot.addItem(region)
            key.append("<span style='color:#9cc6f3;font-weight:700'>▮</span>&nbsp;allowed distance")
        plot.addItem(pg.InfiniteLine(pos=distance, angle=90, pen=pg.mkPen(
            theme.palette.text_primary, width=2, style=Qt.PenStyle.DashLine)))
        key.append("- -&nbsp;this event")
        self._distances_card.key.setText("&nbsp;&nbsp;&nbsp;".join(key))
        self._distances_title.setText(
            f"All {written(sample['isotopes'][0])} and {written(sample['isotopes'][1])} "
            "peaks of three runs of this sample")
        plot.setYRange(0, pairs.max() * 1.12, padding=0)
        plot.setXRange(-2, 2, padding=0)
