"""The pages of the Detection Methods window about the warnings of the main window.

"Signal drift", with short spikes, and "Saturation" each simulate a run and look at it with the checks and the detection of the app, so that what they say is what
the app would say.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.checks import drift, linear_range, spikes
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

RESPONSE = 0.69
"""Counts of an ion of a light element on average, see :class:`tools.help_dialogs.SPICPToFMSSimulator`."""

BLUE, GREY, RED, GREEN, ORANGE = "#1e90ff", "#808080", "#dc143c", "#2ecc71", "#ffa500"
BESIDE_S = 0.002
"""A particle that is found belongs to a real one when they are not farther away, in seconds."""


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
    """A background that changes, and the detection with and without a window that follows it."""

    STEPS = (
        "The app cuts the run in short pieces and works out the <b>background</b> of each. Particles do not change it.",
        "<b>Signal drift:</b> the background goes steadily up or down from the start to the end.",
        "<b>Spiked signal:</b> it goes up or down for a moment and comes back. That can be one isotope alone, or "
        "all of them, for example when a bubble comes or less sample arrives.",
        "The detection has one threshold for the whole run. Where the background is higher, its points are "
        "taken for particles; where it is lower, small particles are missed.",
        "A <b>moving window</b> follows a drift over the whole run. For a spike it is much shorter, and only used "
        "in the spike, so the rest of the run stays as it is.",
    )
    EQUATIONS = (
        "Drift:  last quarter / first quarter  ≥  1.25  or  ≤  0.8",
        "Spike:  change &gt; 12 %  and  &gt; 5 × its usual noise, for up to 7 s",
    )
    NOTE = ("The window is the Window Size of the parameters table: 10 s for a drift, 0.1 s in a spike. Apply window "
            "sets it for you. Detect the particles again after that.")
    TRY = "Try it on a simulated run"
    LENGTH_S, DWELL_US = 40.0, 204.4
    PARTICLES_S, COUNTS = 6, 150.0
    LEVELS = {"23Na": 9.0, "39K": 5.0, "56Fe": 13.0}
    DRIFT, SPIKES, SPIKE, STEADY = "Drift", "Spike, all isotopes", "Spike, one isotope", "No change"
    TIMES = {SPIKES: (18.0, 21.0), SPIKE: (20.0, 20.6)}

    def _settings(self):
        self.kind = QComboBox()
        self.kind.addItems([self.DRIFT, self.SPIKES, self.SPIKE, self.STEADY])
        self.change = QSpinBox()
        self.change.setRange(-60, 200)
        self.change.setSuffix(" %")
        self.change.setValue(100)
        self.moving = QCheckBox("Apply")
        self._made = {}
        return [("Background", self.kind, None, "How it changes."),
                ("Change", self.change, 1, "How much it changes."),
                ("Window", self.moving, None, "The Window Size of the parameters table.")]

    def _plot_titles(self):
        return [("Signal of ²³Na with its background and threshold", 3),
                ("Background of each isotope in pieces of 0.1 s", 2)]

    def _level(self, name):
        """The background of an isotope over its usual one, for the simulator."""
        kind, part = self.kind.currentText(), self.change.value() / 100
        if kind == self.STEADY or kind == self.SPIKE and name != "23Na":
            return None
        if kind == self.DRIFT:
            return lambda time: 1 + part * time / self.LENGTH_S, max(1.0, 1 + part)
        start, end = self.TIMES[kind]
        return lambda time: 1 + part * ((time >= start) & (time < end)), max(1.0, 1 + part)

    def _make(self, name, background):
        """The same signal as on the other pages, with another background.

        Returns:
            tuple: Time of each point, the signal, and the times and counts of its real particles.
        """
        from tools.help_dialogs import SPICPToFMSSimulator
        time, signal, centres, _, counts = SPICPToFMSSimulator().generate(
            acq_time_s=self.LENGTH_S, dwell_us=self.DWELL_US, lambda_bg=self.LEVELS[name], peak_shape="light",
            seed=5 + list(self.LEVELS).index(name), particle_rate=self.PARTICLES_S if name == "23Na" else 0,
            particle_mean_counts=self.COUNTS, background=background)
        return time, signal, time[centres], counts

    def _signals(self):
        """dict[str, tuple]: What :meth:`_make` gives for each isotope, with the background that was chosen."""
        chosen = self.kind.currentText(), self.change.value()
        if self._made.get("chosen") != chosen:
            self._made.update(chosen=chosen, all={name: self._make(name, self._level(name)) for name in self.LEVELS})
        return self._made["all"]

    def _detect(self, signal, time, window=0, spike_window=0):
        """Detect particles as the app does.

        Returns:
            tuple: The background and the threshold of each point, and the particles.
        """
        from processing.peak_detection import PeakDetection
        detector = PeakDetection()
        found = detector.calculate_thresholds_batch_safe({"it": signal}, {"it": {
            "method": "Compound Poisson LogNormal", "alpha": 1e-6, "use_window_size": window > 0, "window_size": window,
            "spike_window": spike_window}})["it"]
        levels = _levels(found, len(signal))
        return *levels, detector.find_particles_safe(
            time, signal, *levels, ends=detector.ends_for(signal, found, self.DWELL_US * 1e-6))

    def _usual(self):
        """np.ndarray: Which real particles are found when the background does not change."""
        if "usual" not in self._made:
            time, signal, real, _ = self._make("23Na", None)
            self._made["usual"] = _belongs(real, time, self._detect(signal, time)[2])[0] >= 0
        return self._made["usual"]

    def _show(self):
        made, name = self._signals(), "23Na"
        time, signal, real, counts = made[name]
        signals, step = {one: its[1] for one, its in made.items()}, self.DWELL_US * 1e-6
        points, short = drift.points_in_piece(step), spikes.points_in_piece(step)
        levels = np.stack([drift.background_levels(one, points) for one in signals.values()])
        drifts = drift.find_drift(drift.Levels(tuple(signals), levels, points * step))
        moments = spikes.moments_of({one: spikes.find_spikes(its, short) for one, its in signals.items()},
                                    signals.get, (0.0, step), short)
        on = self.moving.isChecked()
        background, threshold, particles = self._detect(
            signal, time, int(drift.WINDOW_S / step) if on and drifts else 0, short if on and moments else 0)
        self._decide(drifts, moments, name, (real, counts), time, particles)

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
                                ("—", RED, "⁵⁶Fe"), ("▮", "#9cc6f3", "spike that was found"))
        fine = np.stack([drift.background_levels(one, short) for one in signals.values()])
        for row, color in zip(fine, (BLUE, ORANGE, RED)):
            curve(plot, (np.arange(len(row)) + 0.5) * short * step, row, pg.mkPen(color, width=2))
        for one in moments:
            band(plot, one.start, one.end, BLUE)
        plot.setYRange(0, np.nanmax(fine) * 1.12, padding=0)
        plot.setXRange(0, self.LENGTH_S, padding=0.01)

    def _decide(self, drifts, moments, name, truth, time, particles):
        """Say what was found, and how well the particles are detected in that time."""
        start, end, head = 0.0, self.LENGTH_S, "Nothing is found"
        if moments:
            start, end = moments[0].start, moments[-1].end
            head = f"Spiked signal: {signed(dict(moments[0].changes).get(name, moments[0].changes[0][1]))}, " \
                   f"at {start:.0f} s for {end - start:.1f} s"
        elif drifts:
            head = f"Signal drift: {signed(dict(drifts[0].changes).get(name, drifts[0].changes[0][1]))}, during the run"
        real, counts = truth
        own, free = _belongs(real, time, particles)
        inside = (real >= start) & (real < end)
        hit, usual = int((own[inside] >= 0).sum()), int(self._usual()[inside].sum())
        lines = [(hit >= 0.9 * usual - 1, f"{'1 particle is' if hit == 1 else f'{hit} particles are'} found in this time, "
                                          f"{usual} without the change.")]
        if drifts and not moments:
            measured = np.array([part["total_counts"] for part in particles])
            off = [float(np.median(measured[own[some]] / counts[some] - 1)) for some in (
                (own >= 0) & (real < self.LENGTH_S / 4), (own >= 0) & (real >= 0.75 * self.LENGTH_S))]
            lines.append((max(map(abs, off)) < 0.1, f"Their counts are {signed(off[0])} from the real ones at the start, "
                                                    f"and {signed(off[1])} at the end."))
        else:
            wrong = int(((free >= start) & (free < end)).sum())
            lines.append((wrong <= 1, f"{wrong or 'No'} peak{'' if wrong == 1 else 's'} of the background "
                                      f"{'is' if wrong == 1 else 'are'} taken for {'a particle' if wrong == 1 else 'particles'}."))
        self._say(head, *lines)


def _belongs(real, time, particles):
    """Which particle that was found belongs to each real one.

    Args:
        real (np.ndarray): Times of the real particles, in seconds.
        time (np.ndarray): Time of each point.
        particles (list[dict]): What was found.

    Returns:
        tuple[np.ndarray, np.ndarray]: The number of the particle for each
        real one, −1 when it was not found; and the times of those that
        belong to none.
    """
    if not particles or not len(real):
        return np.full(len(real), -1), np.empty(0)
    middles = np.array([(time[int(part["left_idx"])] + time[int(part["right_idx"])]) / 2 for part in particles])
    away = np.abs(real[:, None] - middles)
    closest = np.argmin(away, axis=1)
    return np.where(away.min(axis=1) <= BESIDE_S, closest, -1), middles[away.min(axis=0) > BESIDE_S]


class SaturationVisualizer(ExamplePage):
    """Particles that are too high for the detector, and the limit that the app measures."""

    STEPS = (
        "Above some height the detector counts <b>too little</b>, so large particles look too small.",
        "An element has isotopes that come in the same particles, always in the same ratio. The rare "
        "one stays low, so it is still counted well: it tells how high the abundant one really is.",
        "While both follow each other the points are on the dashed line. Where the abundant isotope "
        "has lost 5&nbsp;% is its <b>limit</b>.",
        "The <b>linear-range filter</b> marks the particles above it, or leaves them out for all isotopes, with their time.",
    )
    EQUATIONS = (
        "Counted = real / (1 + (real / end)<sup>3.5</sup>)<sup>1/3.5</sup>",
        "Limit:  counted = 0.95 × real",
    )
    NOTE = ("The limit is measured in each sample. It needs a second isotope that is at least 1.3 times "
            "rarer, and at least 3 particles above the limit, with an error of 5 % at most. Without them "
            "the limit follows from the mass (Dev new): it goes up with the mass in the same way in every session, and "
            "the elements that show theirs in the sample tell how high it is. This is for Nu runs with a dwell time "
            "up to 1.7 ms; for others you can type a limit. "
            "The number 3.5 is for dwell times up to 0.2 ms; for longer ones the loss begins earlier (2.2 from 0.8 ms).")
    TRY = "Try it on simulated particles"
    LENGTH_S, DWELL_US, PARTICLES_S, SHOWN_S = 30.0, 204.4, 40, 0.5
    TOP = 0.4
    """The highest point of a particle, as a part of all of its counts."""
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
        self.largest = QSpinBox()
        self.largest.setRange(50, 2000)
        self.largest.setSingleStep(50)
        self.largest.setValue(400)
        return [("Isotopes", self.element, None, "The abundant one, and the rarer one to compare with."),
                ("Most counts", self.end, 0.1, "The most counts that the detector gives for one point."),
                ("Usual particle", self.largest, 0.1, "Highest point of a usual particle, in counts.")]

    def _plot_titles(self):
        return [("Highest point of the abundant isotope, counted and real", 3), ("Part of the run", 2)]

    def _particles(self, ratio):
        """The same particles as on the other pages, in two isotopes of an element.

        Args:
            ratio (float): Counts of the rarer isotope over those of the abundant one.

        Returns:
            tuple: Time of each point, the real signals of both isotopes, and the highest point of each particle.
        """
        from tools.help_dialogs import SPICPToFMSSimulator
        simulator = SPICPToFMSSimulator()
        run = {"acq_time_s": self.LENGTH_S, "dwell_us": self.DWELL_US, "peak_shape": "light"}
        whole = self.largest.value() / self.TOP
        signals = []
        for number, part in enumerate((1.0, ratio)):
            time, particles, centres, _, _ = simulator.generate(
                lambda_bg=0.0, particle_rate=self.PARTICLES_S, particle_mean_counts=whole * part / RESPONSE,
                particle_sigma_log=0.8, seed=7, **run)
            background = simulator.generate(lambda_bg=0.5, particle_rate=0, seed=20 + number, **run)[1]
            signals.append(particles + background)
            if not number:
                around = np.clip(centres[:, None] + np.arange(-1, 3), 0, len(time) - 1)
                places = np.unique(around[np.arange(len(centres)), np.argmax(particles[around], axis=1)])
        return time, *signals, places

    def _show(self):
        mass, rare_mass, ratio = self.ELEMENTS[self.element.currentText()]
        end = float(self.end.value())
        time, real, rare, places = self._particles(ratio)
        signal = linear_range.counted(real, end)
        rare = linear_range.counted(rare, end * (rare_mass / mass) ** linear_range.ISOTOPE_POWER)
        found = linear_range.find_linear_range(signal, [rare], mass, [rare_mass], ratio)
        tops, truth = signal[places], real[places]
        over = tops > found.limit if found else np.zeros(len(tops), bool)
        isotope = self.element.currentText().split()[0]
        if found:
            lost = float(tops[over].sum() / truth[over].sum() - 1)
            self._say(
                f"{isotope}: limit {found.limit:,.0f} counts ± {max(100 * found.error, 0.1):.1f} %",
                (not over.any(), f"{int(over.sum())} of {len(tops)} particles are above it. "
                                 f"Their highest point is {signed(lost)} from the real one."),
                (True, "The filter marks these particles, or leaves them out with their time."))
        else:
            missing = float(tops.sum() / truth.sum() - 1)
            self._say(
                f"{isotope}: limit not found",
                (True, "Too few particles are high enough to show where the detector stops."),
                (abs(missing) < 0.05, f"The highest points are {signed(missing)} from the real ones."))

        plot = self._start_plot(0, "Counted", "Real counts, from the rarer isotope",
                                ("●", BLUE, "particles"), ("●", RED, "above the limit"), ("- -", GREY, "both follow"),
                                ("—", RED, "limit"))
        seen, most = rare[places] / ratio, float(np.quantile(truth, 0.995)) * 1.05
        dots(plot, seen[~over], tops[~over], BLUE, 5)
        dots(plot, seen[over], tops[over], RED, 5)
        curve(plot, [0, most], [0, most], dash(GREY))
        if found:
            plot.addItem(pg.InfiniteLine(pos=found.limit, angle=0, pen=pg.mkPen(RED, width=2)))
        plot.setXRange(0, most, padding=0)
        plot.setYRange(0, max(min(tops.max(), most) * 1.15, 1), padding=0)

        plot = self._start_plot(1, "Counts per dwell", "Time (s)", ("—", BLUE, "counted"),
                                ("- -", GREY, "real"), ("●", RED, "above the limit"))
        part = time < self.SHOWN_S
        curve(plot, time[part], real[part], dash(GREY))
        curve(plot, time[part], signal[part], pg.mkPen(BLUE, width=1))
        shown = time[places] < self.SHOWN_S
        dots(plot, time[places[shown & over]], tops[shown & over], RED)
        plot.getAxis("bottom").enableAutoSIPrefix(False)
        plot.setXRange(0, self.SHOWN_S, padding=0.01)
        plot.setYRange(0, real[part].max() * 1.08, padding=0)
