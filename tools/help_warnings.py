"""The pages of the Detection Methods window about the warnings of the main window.

"Signal drift", "Saturation" and "Autoblanker" each simulate a run and look at
it with the checks and the detection of the app, so that what they say is what
the app would say.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.checks import closed, drift, linear_range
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

BLUE, GREY, RED, GREEN, ORANGE = "#1e90ff", "#808080", "#dc143c", "#2ecc71", "#ffa500"
PEAK = np.array([0.2, 0.5, 0.3])
"""Counts of a particle in each of its points, as a part of all of them."""


def dash(color):
    """A dashed line that stays visible in both themes."""
    return pg.mkPen(color, width=2, style=Qt.PenStyle.DashLine)


def key(*entries):
    """What the colours of a plot mean, as rich text.

    Args:
        *entries (tuple[str, str, str]): Sign, colour and name.
    """
    return "&nbsp;&nbsp;&nbsp;".join(
        f"<span style='color:{color};font-weight:700'>{sign}</span>&nbsp;{name}" for sign, color, name in entries)


def signed(part):
    """A change in percent, with a real minus sign."""
    percent = round(100 * part)
    return f"{percent:+d} %".replace("-", "−") if percent else "0 %"


class ExamplePage(QWidget):
    """How something works, settings to try, and what the app finds.

    The result has a head, and lines with a mark for good or bad.
    """

    STEPS = EQUATIONS = ()
    NOTE = TRY = ""

    def __init__(self, parent=None):
        """Build the page and work out the first example.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        rows = self._settings()
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        root.addWidget(_left_column([
            _section_label("How it works"), _steps_card(self.STEPS, self.EQUATIONS, self.NOTE),
            _section_label(self.TRY), _params_card(rows)]))
        for _, box, _, _ in rows:
            changed = {QComboBox: "currentIndexChanged", QCheckBox: "toggled"}.get(type(box), "valueChanged")
            getattr(box, changed).connect(self.redraw)
        right = QVBoxLayout()
        right.setSpacing(6)
        right.addWidget(_section_label("Result"))
        right.addWidget(self._result_card())
        right.addSpacing(4)
        self._plots = []
        for title, height in self._plot_titles():
            label, plot = _section_label(title), HelpPlot()
            card = _plot_card(plot, "")
            right.addWidget(label)
            right.addWidget(card, height)
            self._plots.append((plot, card, label))
        root.addLayout(right, 1)
        self.redraw()

    def _settings(self):
        """list[tuple]: The rows for :func:`tools.help_dialogs._params_card`."""
        raise NotImplementedError

    def _plot_titles(self):
        """list[tuple[str, int]]: The heading and the height of each plot."""
        raise NotImplementedError

    def _show(self):
        """Work out the example and show it."""
        raise NotImplementedError

    def _result_card(self):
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
        grid.setColumnStretch(1, 1)
        self._lines = []
        for row in range(2):
            mark, text = QLabel(), QLabel()
            text.setObjectName("helpStepText")
            text.setTextFormat(Qt.TextFormat.RichText)
            grid.addWidget(mark, row, 0)
            grid.addWidget(text, row, 1)
            self._lines.append((mark, text))
        inside.addLayout(grid)
        return card

    def _say(self, head, *lines):
        """Write the result.

        Args:
            head (str): What the app says.
            *lines (tuple[bool, str]): Whether it is good, and the text.
        """
        p = theme.palette
        self._head.setText(head)
        for (mark, text), (good, said) in zip(self._lines, lines):
            mark.setText("✓" if good else "✗")
            mark.setStyleSheet(f"color: {p.success if good else p.danger}; font-weight: 700;")
            text.setText(said)

    def _start_plot(self, number, left, bottom, *entries):
        """Empty a plot, and name its axes and colours."""
        plot, card, _ = self._plots[number]
        plot.clear()
        _hide_empty_legend(plot)
        plot.setLabel("left", left)
        plot.setLabel("bottom", bottom)
        card.key.setText(key(*entries))
        return plot

    def redraw(self, *_):
        """Show the example with the settings as they are now."""
        self._show()


def curve(plot, x, y, pen, **more):
    """Draw a line; it breaks where there is no number."""
    plot.addItem(pg.PlotCurveItem(np.asarray(x, float), np.asarray(y, float), pen=pen, connect="finite", **more))


def band(plot, start, end, color, strength=45):
    """Shade a time range."""
    shade = pg.mkColor(color)
    shade.setAlpha(strength)
    region = pg.LinearRegionItem((start, end), movable=False, brush=pg.mkBrush(shade), pen=pg.mkPen(None))
    region.setZValue(-5)
    plot.addItem(region)


def dots(plot, x, y, color, size=7):
    """Draw points."""
    plot.addItem(pg.ScatterPlotItem(x, y, symbol="o", size=size, brush=pg.mkBrush(color), pen=pg.mkPen(None)))


def _levels(found, points):
    """The background and the threshold of a detection at every point.

    Args:
        found (dict): From ``PeakDetection.calculate_iterative_threshold``.
        points (int): Points of the signal.
    """
    return [np.ascontiguousarray(np.broadcast_to(np.asarray(found[name], float), points))
            for name in ("background", "threshold")]


class DriftVisualizer(ExamplePage):
    """A background that changes, and the detection with and without a moving window."""

    STEPS = (
        "The app cuts the run in pieces of 0.25&nbsp;s and works out the <b>background</b> of each. "
        "Particles do not change it.",
        "<b>Moment:</b> several isotopes go up or down together for a short time, for example when "
        "less sample arrives.",
        "<b>Slow change:</b> the background goes steadily up or down from the start to the end.",
        "The detection has one threshold for the whole run. Where the background is higher, particles "
        "look too big or are found by mistake; where it is lower, small ones are missed. A <b>moving "
        "window</b> follows it.",
    )
    EQUATIONS = (
        "Moment:  change &gt; 15 %  and  &gt; 3 × its usual noise, in 3 isotopes or more",
        "Slow:  last quarter / first quarter  ≥  1.25  or  ≤  0.8",
    )
    NOTE = ("The window is the Window Size of the parameters table: 1 s for a moment, 10 s for a slow "
            "change. Apply window sets it for you. Detect the particles again after that.")
    TRY = "Try it on a simulated run"
    LENGTH_S, STEP_S, EVERY = 60.0, 1e-3, 250
    COUNTS = 90
    LEVELS = {"23Na": 9.0, "39K": 14.0, "56Fe": 22.0}
    MOMENT = 27.0, 31.0

    def _settings(self):
        self.kind = QComboBox()
        self.kind.addItems(["Slow change", "Moment", "No drift"])
        self.change = QSpinBox()
        self.change.setRange(-60, 200)
        self.change.setSuffix(" %")
        self.change.setValue(80)
        self.window = QCheckBox("Apply")
        return [("Drift", self.kind, None, "How the background changes."),
                ("Change", self.change, 1, "How much it changes."),
                ("Moving window", self.window, None, "The Window Size of the parameters table.")]

    def _plot_titles(self):
        return [("Signal of ²³Na with its background and threshold", 3),
                ("Background of each piece of 0.25 s", 2)]

    def _factor(self, time):
        """The background at each time, over the one without drift."""
        part = self.change.value() / 100
        if self.kind.currentText() == "Slow change":
            return 1 + part * time / time[-1]
        if self.kind.currentText() == "Moment":
            start, end = self.MOMENT
            return 1 + part * ((time >= start) & (time < end))
        return np.ones(len(time))

    def _show(self):
        from processing.peak_detection import PeakDetection

        random = np.random.default_rng(4)
        time = np.arange(int(self.LENGTH_S / self.STEP_S)) * self.STEP_S
        factor, points = self._factor(time), drift.points_in_piece(self.STEP_S)
        signals = {name: random.poisson(level * factor).astype(float) for name, level in self.LEVELS.items()}
        name, signal = "23Na", signals["23Na"]
        places = np.arange(self.EVERY // 2, len(time) - 3, self.EVERY)
        signal[places[:, None] + np.arange(3)] += random.poisson(self.COUNTS * PEAK, (len(places), 3))
        levels = drift.Levels(tuple(signals), np.stack([
            drift.background_levels(one, points) for one in signals.values()]), points * self.STEP_S)
        found = drift.find_drift(levels)
        seconds = found[0].window_s if found else drift.SLOW_WINDOW_S
        detector = PeakDetection()
        background, threshold = _levels(detector.calculate_iterative_threshold(
            signal, "Gaussian", alpha=1e-6, use_window_size=self.window.isChecked(),
            window_size=int(seconds / self.STEP_S)), len(signal))
        particles = detector.find_particles_safe(time, signal, background, threshold)
        self._decide(found, name, places, particles)

        plot = self._start_plot(0, "Counts per dwell", "Time (s)", ("—", BLUE, "Signal"), ("—", GREY, "Background"),
                                ("—", RED, "Threshold"), ("●", GREEN, "Particles found"))
        curve(plot, time, signal, pg.mkPen(BLUE, width=1))
        for one, color in ((background, GREY), (threshold, RED)):
            curve(plot, time[::50], one[::50], pg.mkPen(color, width=2))
        tops = [int(part["left_idx"]) + int(np.argmax(signal[int(part["left_idx"]):int(part["right_idx"]) + 1]))
                for part in particles]
        dots(plot, time[tops], signal[tops], GREEN, 6)
        plot.setYRange(0, signal.max() * 1.05, padding=0)
        plot.setXRange(0, self.LENGTH_S, padding=0.01)

        plot = self._start_plot(1, "Counts per dwell", "Time (s)", ("—", BLUE, "²³Na"), ("—", ORANGE, "³⁹K"),
                                ("—", RED, "⁵⁶Fe"), ("▮", "#9cc6f3", "drift that was found"))
        middle = (np.arange(levels.values.shape[1]) + 0.5) * levels.step
        for row, color in zip(levels.values, (BLUE, ORANGE, RED)):
            curve(plot, middle, row, pg.mkPen(color, width=2))
        for one in found:
            band(plot, one.start, one.end, BLUE)
        plot.setYRange(0, np.nanmax(levels.values) * 1.12, padding=0)
        plot.setXRange(0, self.LENGTH_S, padding=0.01)

    def _decide(self, found, name, places, particles):
        """Say what was found, and how well the particles are detected in that time."""
        start, end = (found[0].start, found[0].end) if found else (0.0, self.LENGTH_S)
        middles = np.array([(part["left_idx"] + part["right_idx"]) / 2 for part in particles])
        middles = middles[(middles * self.STEP_S >= start) & (middles * self.STEP_S < end)]
        places = places[(places * self.STEP_S >= start) & (places * self.STEP_S < end)]
        hit = int((np.abs(places[:, None] + 1 - middles).min(axis=1) <= 3).sum()) if len(middles) else 0
        wrong = max(len(middles) - hit, 0)
        if found:
            one = found[0]
            when = "during the run" if one.slow else f"from {one.start:.0f} s to {one.end:.0f} s"
            head = f"Signal drift: {signed(dict(one.changes).get(name, one.changes[0][1]))}, {when}"
        else:
            head = "No drift is found"
        self._say(
            head,
            (hit >= 0.96 * len(places), f"{hit} of the {len(places)} particles in this time are found."),
            (wrong <= 0.02 * len(places) + 1,
             f"{wrong or 'No'} peak{'' if wrong == 1 else 's'} of the background "
             f"{'is' if wrong == 1 else 'are'} taken for {'a particle' if wrong == 1 else 'particles'}."))


class SaturationVisualizer(ExamplePage):
    """Particles that are too high for the detector, and the limit that the app measures."""

    STEPS = (
        "Above some height the detector counts <b>too little</b>, so large particles look too small.",
        "An element has isotopes that come in the same particles, always in the same ratio. The rare "
        "one stays low, so it is still counted well: it tells how high the abundant one really is.",
        "While both follow each other the points are on the dashed line. Where the abundant isotope "
        "has lost 5&nbsp;% is its <b>limit</b>.",
        "The <b>linear-range filter</b> takes the particles above it out, for all isotopes, with their time.",
    )
    EQUATIONS = (
        "Counted = real / (1 + (real / end)<sup>3.5</sup>)<sup>1/3.5</sup>",
        "Limit:  counted = 0.95 × real",
    )
    NOTE = ("The limit is measured in each sample. It needs a second isotope that is at least 1.3 times "
            "rarer, and at least 3 particles above the limit, with an error of 5 % at most. Without them "
            "it says limit not found, and you can type one.")
    TRY = "Try it on simulated particles"
    ELEMENTS = {"⁵⁶Fe with ⁵⁷Fe": (55.9349, 56.9354, 0.0212 / 0.9175),
                "⁴⁸Ti with ⁴⁷Ti": (47.9479, 46.9518, 0.0744 / 0.7372),
                "²⁸Si with ²⁹Si": (27.9769, 28.9765, 0.0469 / 0.9223)}

    def _settings(self):
        self.element = QComboBox()
        self.element.addItems(list(self.ELEMENTS))
        self.end = QSpinBox()
        self.end.setRange(300, 5000)
        self.end.setSingleStep(100)
        self.end.setValue(1200)
        self.size = QSpinBox()
        self.size.setRange(50, 2000)
        self.size.setSingleStep(50)
        self.size.setValue(400)
        return [("Isotopes", self.element, None, "The abundant one, and the rarer one to compare with."),
                ("Most counts", self.end, 0.1, "The most counts that the detector gives for one point."),
                ("Usual particle", self.size, 0.1, "Highest point of a usual particle, in counts.")]

    def _plot_titles(self):
        return [("Highest point of the abundant isotope, counted and real", 3), ("Part of the run", 2)]

    def _show(self):
        mass, rare_mass, ratio = self.ELEMENTS[self.element.currentText()]
        random, end, points = np.random.default_rng(7), float(self.end.value()), 60_000
        real, places = np.zeros(points), np.arange(20, points - 5, 40)
        heights = self.size.value() * np.exp(random.normal(0, 0.8, len(places)))
        real[places[:, None] + np.arange(3)] = heights[:, None] * (0.5, 1.0, 0.4)
        end_rare = end * (rare_mass / mass) ** linear_range.ISOTOPE_POWER
        signal = random.poisson(linear_range.counted(real, end) + 1.0).astype(float)
        rare = random.poisson(linear_range.counted(real * ratio, end_rare) + 0.5).astype(float)
        found = linear_range.find_linear_range(signal, [rare], mass, [rare_mass], ratio)
        tops, truth = signal[places + 1], real[places + 1]
        over = tops > found.limit if found else np.zeros(len(tops), bool)
        isotope = self.element.currentText().split()[0]
        if found:
            lost = float(tops[over].sum() / truth[over].sum() - 1)
            self._say(
                f"{isotope}: limit {found.limit:,.0f} counts ± {max(100 * found.error, 0.1):.1f} %",
                (not over.any(), f"{int(over.sum())} of {len(tops)} particles are above it. "
                                 f"Their highest point is {signed(lost)} from the real one."),
                (True, "With the filter these particles are taken out, and their time too."))
        else:
            missing = float(tops.sum() / truth.sum() - 1)
            self._say(
                f"{isotope}: limit not found",
                (True, "Too few particles are high enough to show where the detector stops."),
                (abs(missing) < 0.05, f"The highest points are {signed(missing)} from the real ones."))

        plot = self._start_plot(0, "Counted", "Real counts, from the rarer isotope",
                                ("●", BLUE, "particles"), ("●", RED, "above the limit"), ("- -", GREY, "both follow"),
                                ("—", RED, "limit"))
        most = float(np.quantile(truth, 0.995)) * 1.05
        dots(plot, truth[~over], tops[~over], BLUE, 5)
        dots(plot, truth[over], tops[over], RED, 5)
        curve(plot, [0, most], [0, most], dash(GREY))
        if found:
            plot.addItem(pg.InfiniteLine(pos=found.limit, angle=0, pen=pg.mkPen(RED, width=2)))
        plot.setXRange(0, most, padding=0)
        plot.setYRange(0, max(min(tops.max(), most) * 1.15, 1), padding=0)

        plot = self._start_plot(1, "Counts per dwell", "Point of the run", ("—", BLUE, "counted"),
                                ("- -", GREY, "real"), ("●", RED, "above the limit"))
        part = slice(0, 1600)
        curve(plot, np.arange(1600), real[part], dash(GREY))
        curve(plot, np.arange(1600), signal[part], pg.mkPen(BLUE, width=1))
        shown = places + 1 < 1600
        dots(plot, places[shown & over] + 1, tops[shown & over], RED)
        plot.setXRange(0, 1600, padding=0.01)
        plot.setYRange(0, real[part].max() * 1.08, padding=0)


class ClosedVisualizer(ExamplePage):
    """Times without a signal, and what leaving them out changes."""

    STEPS = (
        "The <b>autoblanker</b> of the instrument closes a mass for a short time when its signal is "
        "too strong. This protects the detector.",
        "Nothing is measured then. These points are <b>not zero</b>, they are missing, so the app finds "
        "no particles in this isotope until they are left out.",
        "<b>Leave out</b> makes time ranges on the plot, 1 ms longer on both sides, because a particle "
        "that is cut has only a part of its counts.",
        "This time is also taken out of the <b>analysis time</b>, so the particles per mL stay right.",
    )
    EQUATIONS = (
        "Analysis time = run − time that is left out",
        "Particles per mL = particles / (transport rate × analysis time)",
    )
    NOTE = ("The closed times come from the run folder of the Nu Vitesse. Isotopes that were closed "
            "together are in one message. With more than 40 closed times, the ones with the shortest "
            "time between them are left out together.")
    TRY = "Try it on a simulated run"
    LENGTH_S, STEP_S, EVERY, COUNTS = 60.0, 1e-3, 200, 60

    def _settings(self):
        self.times = QSpinBox()
        self.times.setRange(0, 60)
        self.times.setValue(5)
        self.long = QDoubleSpinBox()
        self.long.setRange(0.05, 5.0)
        self.long.setSingleStep(0.1)
        self.long.setSuffix(" s")
        self.long.setValue(2.0)
        self.leave_out = QCheckBox("Leave out")
        self.leave_out.setChecked(True)
        return [("Closed", self.times, 1, "How many times the mass is closed."),
                ("Each for", self.long, 10, "How long it stays closed."),
                ("Closed times", self.leave_out, None, "The button Leave out of the message.")]

    def _plot_titles(self):
        return [("Signal of the isotope", 3), ("One closed time", 2)]

    def _show(self):
        from processing.peak_detection import PeakDetection

        random = np.random.default_rng(2)
        points = int(self.LENGTH_S / self.STEP_S)
        time = np.arange(points) * self.STEP_S
        signal = random.poisson(4.0, points).astype(float)
        places = np.sort(random.integers(2, points - 5, points // self.EVERY))
        np.add.at(signal, places[:, None] + np.arange(3), random.poisson(self.COUNTS * PEAK, (len(places), 3)))
        times, long = self.times.value(), int(self.long.value() / self.STEP_S)
        starts = ((np.arange(times) + 0.5) * points / max(times, 1)).astype(int) - long // 2
        for start in starts:
            signal[max(start, 0):start + long] = np.nan
        found = next(one for one in closed.closed_together([("56Fe", signal)], 0.0, self.STEP_S) if one is not None)
        ranges = found[0].ranges() if found else []
        inside = np.zeros(points, bool)
        for start, end in ranges:
            inside |= (time >= start) & (time <= end)
        used = self.leave_out.isChecked() and bool(ranges)
        seconds = self.LENGTH_S - (inside.sum() * self.STEP_S if used else 0.0)
        particles = []
        if (used or not ranges) and not inside.all():
            work, detector = np.where(inside, 0.0, signal), PeakDetection()
            background, threshold = _levels(detector.calculate_iterative_threshold(
                signal[~inside], "Gaussian", alpha=1e-6), points)
            particles = detector.find_particles_safe(time, work, background, threshold)
        self._decide(found, ranges, used, particles, seconds)

        plot = self._start_plot(0, "Counts per dwell", "Time (s)", ("—", BLUE, "Signal"), ("●", GREEN, "Particles found"),
                                ("▮", GREY, "closed" + (", left out" if used else "")))
        curve(plot, time, signal, pg.mkPen(BLUE, width=1))
        tops = np.array([int(part["left_idx"]) + int(np.argmax(
            signal[int(part["left_idx"]):int(part["right_idx"]) + 1])) for part in particles], int)
        dots(plot, time[tops], signal[tops], GREEN, 6)
        for start, end in ranges:
            band(plot, start, end, GREY)
        highest = float(np.nanmax(signal)) if np.isfinite(signal).any() else 1.0
        plot.setYRange(0, highest * 1.05, padding=0)
        plot.setXRange(0, self.LENGTH_S, padding=0.01)

        plot = self._start_plot(1, "Counts per dwell", "Time (s)", ("—", BLUE, "Signal"), ("▮", GREY, "left out"))
        curve(plot, time, signal, pg.mkPen(BLUE, width=1))
        dots(plot, time[tops], signal[tops], GREEN, 8)
        view = ranges[len(ranges) // 2] if ranges else (self.LENGTH_S / 2, self.LENGTH_S / 2)
        if ranges:
            band(plot, *view, GREY)
        beside = max((view[1] - view[0]) * 0.4, 0.15)
        plot.setXRange(view[0] - beside, view[1] + beside, padding=0)
        plot.setYRange(0, highest * 1.05, padding=0)

    def _decide(self, found, ranges, used, particles, seconds):
        """Say how long the mass was closed, and what is found."""
        rate = len(particles) / seconds if seconds > 0 else 0.0
        if not found:
            self._say("The mass was never closed",
                      (True, f"{len(particles)} particles in {seconds:.1f} s."),
                      (True, f"{rate:.2f} particles per second."))
            return
        head = f"Autoblanker: closed for {100 * found[0].share:.0f} % of the run"
        if used:
            wrong = len(particles) / self.LENGTH_S
            self._say(head,
                      (True, f"{len(particles)} particles in {seconds:.1f} s: <b>{rate:.2f}</b> per second."),
                      (False, f"With the whole run of {self.LENGTH_S:.0f} s it would be {wrong:.2f} per second, too few."))
        else:
            count = len(ranges)
            self._say(head,
                      (False, "No particles are found in this isotope now."),
                      (False, f"Leave out {'this time' if count == 1 else f'these {count} times'} to use the rest."))
