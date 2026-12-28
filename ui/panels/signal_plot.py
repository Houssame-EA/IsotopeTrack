"""The Time view: the signal of an isotope over time, or one particle of the sample."""
from __future__ import annotations

import weakref

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor

from app.signals import trace_of
from core.detection.exclusions import after_editing, regions_of
from core.detection.points import highest_points, integrated_points, peaks_in
from ui.widgets.closed_bands import look_closed, show_closed
from ui.widgets.overlay import draw_overlays
from ui.widgets.signal_curves import (
    PROBLEM,
    PROBLEM_MS,
    add_line,
    add_points,
    draw_detection,
    fill_points,
    flash,
    label_plot,
    show_level,
)
from utils.contrast import visible_on
from utils.unit import units
from widget.colors import element_colors
from widget.custom_plot_widget import EnhancedPlotWidget

NO_TIME_AXIS = "No time axis is loaded for this sample yet; select the sample again to plot it."


class SignalPlot(EnhancedPlotWidget):
    """Shows the open isotope of the open sample, or a particle with all its isotopes.

    A signal is shown as a whole. A part that the user zoomed to stays in view
    for the other isotopes of the sample, but not the place of a peak or a
    particle that was chosen in the results.

    The user also draws the exclusion regions of the sample here, see
    :mod:`core.detection.exclusions`.
    """

    _edges = ()
    _peak = None
    _place = None
    """Start and end of the peak that was chosen last."""
    _shown = None
    """Sample and isotope of the signal, with the ranges of its times and counts."""
    _closed = ()
    """The ranges that leave out what the autoblanker closed."""
    shows_particle = False
    title_kind = "signal"

    def __init__(self, window):
        """Build the plot, still empty.

        Args:
            window (MainWindow): Window that the plot is part of; held weakly.
        """
        super().__init__()
        self._window = weakref.ref(window)
        self.exclusionRegionsChanged.connect(self._keep_regions)

    def refresh(self):
        """Show the open isotope of the open sample, or nothing when there is none."""
        window = self._window()
        sample, isotope = window.current_sample, window.open_isotope
        across, up = self._zoomed_part(sample, isotope)
        place = self._place
        self._empty()
        trace = trace_of(window, sample, isotope)
        if trace is not None and trace.time is None:
            window.status_label.setText(NO_TIME_AXIS)
            trace = None
        if trace is not None:
            self._shown = sample, isotope, _range_of(trace.time), _range_of(trace.signal)
            self._draw(trace)
            self.enableAutoRange()
            self.getPlotItem().getViewBox().autoRange()
            if across is not None:
                self.setXRange(*across, padding=0)
                self._place = place
            if up is not None:
                self.setYRange(*up, padding=0)
        self.show_regions()
        if trace is not None:
            self._closed = show_closed(self, trace.time, trace.signal)

    def _zoomed_part(self, sample, isotope):
        """What stays in view when an isotope of a sample is shown next.

        The place of a chosen peak stays only for the same isotope, such as
        after a new detection.

        Returns:
            tuple: The range of x and of y, None for one that shows everything.
        """
        if self._shown is None or sample != self._shown[0]:
            return None, None
        view = self.getPlotItem().viewRange()
        if isotope != self._shown[1] and self._place is not None:
            (left, right), (start, end) = view[0], self._place
            if left <= end and start <= right:
                return None, None
        return tuple(None if low <= first and last <= high else (low, high)
                     for (low, high), (first, last) in zip(view, self._shown[2:]))

    def _empty(self):
        self.clear()
        self.getPlotItem().getViewBox().setToolTip("")
        self._edges = ()
        self._peak = None
        self._place = None
        self._shown = None
        self._closed = ()
        self.shows_particle = False

    def _draw(self, trace):
        """Draw a signal, with its peaks when it was detected."""
        if trace.peaks is None:
            add_line(self, trace.time, trace.signal,
                     f"Raw Signal {trace.isotope.superscript}", "b")
            self.wear_look()
            return
        draw_detection(self, trace.time, trace.signal, trace.peaks, trace.background,
                       trace.threshold, f"Mass {trace.isotope.superscript}")
        self._mark_out_of_range(trace)
        label_plot(self, legend_size=20)

    def _mark_out_of_range(self, trace):
        """Mark the peaks that the linear-range filter found."""
        window = self._window()
        if not (window.saturation_filter_enabled and window.saturation_highlight):
            return
        own, others = window.saturation_filter.highlight_groups(
            window.current_sample, trace.isotope.name)
        for group, name, role, brush, pen, z in (
                (own, "Above linear range", "saturation_filtered",
                 (220, 20, 60, 255), pg.mkPen("w", width=1), 10),
                (others, "Removed with another isotope", "saturation_removed_other",
                 None, pg.mkPen(156, 163, 175, 255, width=2), 9)):
            reasons = {id(peak): reason for peak, reason in group}
            peaks = peaks_in(trace.signal, [peak for peak, _ in group])
            tops = highest_points(trace.signal, peaks)
            points = add_points(
                self, trace.time[tops], trace.signal[tops], name, role, brush, 12, pen,
                data=[reasons[id(peak)] for peak in peaks], hoverable=True, tip=_text_of_point)
            if points is not None:
                points.setZValue(z)

    def show_peak(self, start, end):
        """Zoom to a peak of the open isotope and draw it in red.

        A peak of a single point is drawn with the points next to it.

        Args:
            start (float): Its first point, in seconds.
            end (float): Its last point.
        """
        self.leave_particle()
        if self._peak is not None:
            self.removeItem(self._peak)
            self._peak = None
        window = self._window()
        trace = trace_of(window, window.current_sample, window.open_isotope)
        if trace is None or trace.time is None:
            return
        first, last = (_closest(trace.time, moment) for moment in (start, end))
        if first == last:
            first, last = max(first - 1, 0), min(last + 1, len(trace.time) - 1)
        time, counts = trace.time[first:last + 1], trace.signal[first:last + 1]
        self._peak = pg.PlotDataItem(time, counts, pen=pg.mkPen("r", width=1),
                                     name="Highlighted Peak", antialias=False)
        self._place = start, end
        self.addItem(self._peak)
        start, end, low, high = (float(value) for value in (
            time[0], time[-1], np.min(counts), np.max(counts)))
        beside, above = 0.5 * (end - start), 0.1 * (high - low) or 1.0
        self.setXRange(start - beside, end + beside)
        self.setYRange(low - above, high + above)

    def leave_particle(self):
        """Show the open isotope again when the plot shows a particle."""
        if self.shows_particle:
            self.refresh()

    def show_particle(self, start, end, counts):
        """Show a particle of the open sample, with the signals of all its isotopes.

        Args:
            start (float): Where it starts, in seconds.
            end (float): Where it ends.
            counts (dict[str, float]): Its counts by isotope, such as ``{"56Fe": 80.0}``.
        """
        window = self._window()
        self._empty()
        self.shows_particle = True
        around = max(0.3 * (end - start), 0.05)
        view = start - around, end + around
        first, last = (_closest(window.time_array, moment) for moment in view)
        part = slice(first, last + 1)
        self._mark_particle(start, end)
        self.legend = self.addLegend(offset=(15, 120))

        low, high = np.inf, -np.inf
        shown = [(window.isotope_named(name), value) for name, value in counts.items() if value > 0]
        for number, (isotope, value) in enumerate(entry for entry in shown if entry[0]):
            trace = trace_of(window, window.current_sample, isotope)
            if trace is None or trace.time is None:
                continue
            dark, light, _ = element_colors[number % len(element_colors)]
            signal = trace.signal[part]
            name = f"{isotope.superscript} ({units.text(value, 'counts', '.0f')} counts)"
            line = self.plot(trace.time[part], signal, pen=_pen_on(self.ground, dark), name=name, antialias=False)
            line.part = f"Particle {isotope.superscript}"
            line.by_ground = lambda ground, dark=dark: {"pen": _pen_on(ground, dark)}
            signal = signal[np.isfinite(signal)]
            if len(signal):
                low, high = min(low, float(signal.min())), max(high, float(signal.max()))
            if trace.peaks is not None:
                self._draw_peaks(trace, trace.peaks_of(start, end, value), dark, light)
                self._draw_threshold(trace, part, view, dark)

        self.setXRange(*view, padding=0)
        if high > low:
            self.setYRange(max(0, low - 0.1 * (high - low)), high + 0.1 * (high - low), padding=0)
        else:
            self.enableAutoRange()
        self.showGrid(x=False, y=False)
        label_plot(self)
        self.enableAutoRange(enable=False)
        flash(self, start, end)

    def _mark_particle(self, start, end):
        """Show where a particle starts and ends."""
        pen = pg.mkPen(100, 150, 200, 80, width=1, style=Qt.PenStyle.DashLine)
        self.addItem(pg.LinearRegionItem([start, end], movable=False,
                                         brush=pg.mkBrush(100, 150, 200, 30), pen=pen))
        self._edges = tuple(pg.InfiniteLine(pos=moment, angle=90) for moment in (start, end))
        for edge in self._edges:
            self.addItem(edge)

    def show_together(self, signals):
        """Show signals of several isotopes and samples on top of each other.

        The open isotope is shown again as soon as one is opened.

        Args:
            signals (list[ui.widgets.overlay.Overlay]): The signals.
        """
        self._empty()
        self.showGrid(x=False, y=False)
        draw_overlays(self, self._window(), signals)
        self.enableAutoRange()
        self.getPlotItem().getViewBox().autoRange()
        self.show_regions()

    def show_heights(self, limit=None):
        """Show the whole run from zero counts, and light up what is above a limit.

        Args:
            limit (float | None): In counts.
        """
        self.leave_particle()
        window = self._window()
        trace = trace_of(window, window.current_sample, window.open_isotope)
        if trace is None or trace.time is None or not len(trace.signal):
            return
        highest = 1.05 * float(np.nanmax(trace.signal))
        self.setXRange(float(trace.time[0]), float(trace.time[-1]), padding=0.01)
        self.setYRange(0, highest, padding=0)
        if limit is not None and limit < highest:
            flash(self, limit, highest, PROBLEM, PROBLEM_MS, "horizontal")

    def show_time(self, start, end, level, marked=None):
        """Zoom to a part of the run in which the background can be seen well.

        Args:
            start (float): Start of the part, in seconds.
            end (float): End of the part.
            level (float): Highest background there, in counts.
            marked (tuple[float, float] | None): Start and end of what lights
                up for a moment.
        """
        self.leave_particle()
        show_level(self, start, end, level, marked)

    def _draw_peaks(self, trace, peaks, dark, light):
        """Draw the points of an isotope's peaks in a particle, and say what each peak is."""
        color = QColor(light)
        color.setAlpha(210)
        summed = integrated_points(trace.signal, peaks, trace.background, trace.threshold)
        if len(summed):
            points = pg.ScatterPlotItem(
                x=trace.time[summed], y=trace.signal[summed], symbol="o", size=5, pen=pg.mkPen(None))
            fill_points(self, points, color)
            self.addItem(points)
        if peaks:
            tops = highest_points(trace.signal, peaks)
            self.addItem(pg.ScatterPlotItem(
                x=trace.time[tops], y=trace.signal[tops], symbol="o", size=12,
                brush=pg.mkBrush(dark), pen=pg.mkPen(255, 255, 255, 200, width=1),
                hoverable=True, hoverPen=pg.mkPen(255, 255, 255, 255, width=3),
                hoverBrush=pg.mkBrush(dark), tip=_text_of_point,
                data=[_about(trace, peak, top) for peak, top in zip(peaks, tops)]))

    def _draw_threshold(self, trace, part, view, color):
        """Draw the detection threshold of an isotope next to a particle."""
        pen = pg.mkPen(visible_on(color, self.ground), width=1, style=Qt.PenStyle.DotLine)
        if np.ndim(trace.threshold):
            self.plot(trace.time[part], trace.threshold[part], pen=pen, antialias=False)
        elif trace.threshold > 0:
            self.plot(list(view), [trace.threshold] * 2, pen=pen, antialias=False)

    def names_now(self):
        """The open sample and isotope while their signal is shown."""
        if self._shown is None:
            return {}
        sample, isotope = self._shown[:2]
        return {"isotope": isotope.superscript, "sample": sample}

    def wear_look(self):
        """Look as the user wants, also the edges of a particle."""
        super().wear_look()
        color = QColor(self.text_style().color)
        color.setAlpha(150)
        for edge in self._edges:
            edge.setPen(pg.mkPen(color, width=1.5, style=Qt.PenStyle.DashLine))

    def _open_isotope(self):
        isotope = self._window().open_isotope
        return isotope.name if isotope else None

    def show_regions(self):
        """Draw the exclusion regions of the open sample that count for the open isotope."""
        window = self._window()
        regions = window._exclusion_regions_by_sample.get(window.current_sample)
        with QSignalBlocker(self):
            self.set_exclusion_regions(regions_of(regions, self._open_isotope()))
        look_closed(self, self._closed)

    def _keep_regions(self):
        """Give the sample its exclusion regions, after the user changed one on the plot."""
        window = self._window()
        sample = window.current_sample
        if sample not in window.data_by_sample:
            return
        before = window._exclusion_regions_by_sample.get(sample) or []
        regions = after_editing(before, self.get_exclusion_regions(), self._open_isotope())
        if sorted(regions, key=str) != sorted(before, key=str):
            window._exclusion_regions_by_sample[sample] = regions
            window.unsaved_changes = True
            window.detection_panel.update_attention()


def _range_of(values):
    """The lowest and the highest of some values; every range has that of no values."""
    return float(np.nanmin(values, initial=np.inf)), float(np.nanmax(values, initial=-np.inf))


def _pen_on(ground, color):
    """The line of an isotope, in a colour that can be seen on the background."""
    return pg.mkPen(visible_on(color, ground), width=1)


def _closest(time, moment):
    """Index of the point closest to a moment, both in seconds."""
    return int(np.argmin(np.abs(time - moment)))


def _text_of_point(x, y, data):
    """The text shown when the mouse is over a point that has one."""
    return data or ""


def _about(trace, peak, top):
    """What a peak is, for the user who points at it.

    Args:
        trace (Trace): The signal that it is in.
        peak (dict): The peak.
        top (int): Index of its highest point.

    Returns:
        str: Isotope, height, height over threshold, background and threshold.
    """
    background, threshold = (level[top] if np.ndim(level) else level
                             for level in (trace.background, trace.threshold))
    height = trace.signal[top]
    ratio = peak.get("SNR", height / peak.get("threshold", 1))
    return (f"Element: {trace.isotope.superscript}\n"
            f"Peak Height: {units.text(height, 'counts', '.0f')} counts\n"
            f"SNR: {ratio:.2f}\n"
            f"Background: {units.text(background, 'counts', '.1f')} counts\n"
            f"Threshold: {units.text(threshold, 'counts', '.1f')} counts")
