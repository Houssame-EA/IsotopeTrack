"""The warnings inside the calibration windows: a signal that drifts or has spikes, and a point that is not on the line.

The Sensitivity window (:mod:`calibration_methods.ionic_warnings`) and the
Transport Rate window (:mod:`calibration_methods.te_warnings`) say here where
their runs and their points are. How a drift is found, the card and its buttons
are the ones of the main window, see :mod:`ui.warnings`.
"""
from __future__ import annotations

import weakref
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QEvent, QObject

from app.spikes import SpikeSearch
from core.checks.linearity import find_off_line
from core.detection.exclusions import kept_points, regions_of
from core.model import Isotope
from tools.toast import ToastManager
from ui.warnings.board import Kind, WarningBoard
from ui.warnings.closed import ClosedKind
from ui.warnings.card import Message, percent
from ui.warnings.drift import RunDriftKind, drift_message
from ui.warnings.runs import RunKind
from ui.warnings.sketch import points_sketch
from ui.warnings.spikes import spike_message
from ui.warnings.steps import InSteps
from ui.widgets.signal_curves import show_level


class RunSignals:
    """The signals of the runs of a calibration, for :class:`app.drift.DriftSearch`.

    Args:
        runs (dict[object, object]): The runs, with their ``time``, ``dwell``
            and ``regions``.
        names (callable): Gives the names of the isotopes to look at in a run.
        read (callable): Gives the counts of an isotope in a run, None when it
            was not measured.
    """

    def __init__(self, runs, names, read):
        self._runs, self._names, self._read = runs, names, read

    def runs(self):
        """list: The key of every run."""
        return list(self._runs)

    def first(self):
        """None: Every run is as important as the others."""

    def isotopes(self, key):
        """list[str]: The isotopes to look at in a run."""
        return self._names(self._runs[key])

    def clock(self, key):
        """tuple[float, float] | None: Time of the first point, and from one point to the next, in seconds."""
        dwell = self._runs[key].dwell
        return (0.0, dwell) if dwell > 0 else None

    def regions(self, key):
        """list[dict]: The time ranges that are left out."""
        return self._runs[key].regions

    def signal(self, key, name, used=True):
        """The counts of an isotope, see :meth:`app.drift.SampleSignals.signal`."""
        run = self._runs[key]
        signal = self._read(run, name)
        regions = regions_of(run.regions, name) if used else ()
        if signal is None or not regions:
            return signal
        return np.where(kept_points(run.time, regions), signal, np.nan)

    def beginning(self, key, name, points):
        """What tells whether a signal is still the same, see :meth:`app.drift.SampleSignals.beginning`."""
        signal = self._read(self._runs[key], name)
        return None if signal is None else (len(signal), signal[:points])


MEAN_CHANGE = 0.005
"""How much a spike changes the mean of a standard, at least, to be worth a warning."""


class CalibrationDrift(RunDriftKind):
    """Slow drift inside the runs of a calibration."""

    def run_of(self, key):
        """The run with this key, None when it is gone."""
        raise NotImplementedError

    def show(self, key, isotope):
        """Show the signal of an isotope in a run.

        Returns:
            pyqtgraph.PlotWidget: The plot with it.
        """
        raise NotImplementedError

    def changed(self, key):
        """Use a run again, after a time range was left out or taken back."""
        raise NotImplementedError

    def solution(self, key, drift):
        """What helps against a drift.

        Args:
            key (object): Key of the run.
            drift (core.checks.drift.Drift): The drift.

        Returns:
            dict: Fields of :class:`ui.warnings.card.Message`.
        """
        return {"advice": "Its mean is used, so this standard may be wrong. Leave out a part of the run on "
                          "the plot, or measure it again."}

    def messages(self):
        """list[ui.warnings.card.Message]: One for each drift of every run."""
        messages = []
        for key, drifts in self.found.items():
            run = self.run_of(key)
            for drift in drifts if run is not None else ():
                messages.append(self._message(key, run, drift, **self.solution(key, drift)))
        return messages

    def _message(self, key, run, drift, **more):
        lead = drift.changes[0][0]
        return drift_message(f"in {run.name}", drift, list(drift.changes), lead, key=(key, "drift"),
                             show=lambda: self._show(key, drift, lead), **more)

    def _show(self, key, drift, isotope):
        show_level(self.show(key, isotope), *drift.view, float(np.nanmax(drift.curves[isotope])))


class CalibrationSpikes(RunKind):
    """Spikes inside the runs of a calibration.

    The time of a spike can be left out of a standard. It stays in the card
    then, so that it can be taken back. The runs and how they are shown are
    those of the kind that looks for drift.

    Args:
        window (QWidget): The window; held weakly.
        drift (CalibrationDrift): That kind.
    """

    title = "Spiked signal"

    def __init__(self, window, drift):
        super().__init__(window, SpikeSearch())
        self.drift = drift
        self._left_out = {}

    def signals(self):
        """RunSignals: The chosen isotopes in every run."""
        return self.drift.signals()

    def place(self):
        """object: What the window shows."""
        return self.drift.place()

    def matters(self, key, moment):
        """bool: Whether a spike changes what is worked out from the run."""
        run = self.drift.run_of(key)
        length = len(run.time) * run.dwell
        return max(abs(change) for _, change in moment.changes) * (moment.end - moment.start) >= MEAN_CHANGE * length

    def solution(self, key, moment):
        """What helps against a spike.

        Args:
            key (object): Key of the run.
            moment (core.checks.spikes.Moment): The moment.

        Returns:
            dict: Fields of :class:`ui.warnings.card.Message`.
        """
        return {"advice": f"Suggestion: leave out {_seconds(moment)}, so that the mean of the standard is right.",
                "action": "Leave out", "action_tip": "It is a grey range on the plot. You can move it there.",
                "act": lambda _: self._leave_out(key, moment)}

    def clear(self):
        """Forget everything."""
        super().clear()
        self._left_out.clear()

    def messages(self):
        """list[ui.warnings.card.Message]: One for each moment of every run."""
        messages = []
        for key, moments in self.found.items():
            run = self.drift.run_of(key)
            for moment in moments if run is not None else ():
                if self.matters(key, moment):
                    messages.append(self._message(key, run, moment, **self.solution(key, moment)))
        for key, kept in self._left_out.items():
            run = self.drift.run_of(key)
            for moment, region in kept if run is not None else ():
                if region in run.regions:
                    messages.append(self._message(
                        key, run, moment, solved=True, advice=f"✓ {_seconds(moment)} is left out.",
                        action="Take back", act=lambda _, key=key, region=region: self._take_back(key, region)))
        return messages

    def _message(self, key, run, moment, **more):
        lead = moment.changes[0][0]
        return spike_message(f"in {run.name}", moment, list(moment.changes), lead, key=(key, round(moment.start, 1)),
                             show=lambda: self._show(key, moment, lead), **more)

    def _show(self, key, moment, isotope):
        show_level(self.drift.show(key, isotope), *moment.view, float(np.nanmax(moment.curves[isotope])),
                   (moment.start, moment.end))

    def _leave_out(self, key, moment):
        """Leave the time of a spike out of a run, for all isotopes."""
        run, region = self.drift.run_of(key), {
            "bounds": (moment.start, moment.end), "scope": "sample", "element_key": None}
        run.regions = [*run.regions, region]
        self._left_out.setdefault(key, []).append((moment, region))
        self.found[key] = [other for other in self.found[key] if other is not moment]
        self.drift.changed(key)

    def _take_back(self, key, region):
        run = self.drift.run_of(key)
        run.regions = [other for other in run.regions if other != region]
        kept = self._left_out[key]
        self.found.setdefault(key, []).extend(moment for moment, own in kept if own == region)
        self._left_out[key] = [one for one in kept if one[1] != region]
        self.drift.changed(key)


class CalibrationClosed(ClosedKind):
    """The closed times in the runs of a calibration.

    The runs and how they are shown are those of the kind that looks for drift.

    Args:
        window (QWidget): The window; held weakly.
        drift (CalibrationDrift): That kind.
    """

    not_used = "Its mean cannot be used now."

    def __init__(self, window, drift):
        super().__init__(window)
        self.drift = drift

    def signals(self):
        """RunSignals: The chosen isotopes in every run."""
        return self.drift.signals()

    def place(self):
        """object: What the window shows."""
        return self.drift.place()

    def name_of(self, run):
        """str: Name of a run."""
        return self.drift.run_of(run).name

    def show(self, run, isotope):
        """Show the signal of an isotope in a run.

        Returns:
            pyqtgraph.PlotWidget: The plot with it.
        """
        return self.drift.show(run, isotope)

    def keep_regions(self, run, regions):
        """Give a run its time ranges, and use it again."""
        self.drift.run_of(run).regions = regions
        self.drift.changed(run)


def _seconds(moment):
    return f"{moment.start:.1f} to {moment.end:.1f} s"


@dataclass(frozen=True)
class Points:
    """The points of a calibration that a line goes through.

    Attributes:
        isotope (str): Name of the isotope.
        keys (tuple): What each point is, such as the path of its standard.
        names (tuple[str, ...]): Its amount as a text, such as ``"5 ppb"``.
        x (tuple[float, ...]): Its amount.
        y (tuple[float, ...]): Its signal.
    """

    isotope: str
    keys: tuple
    names: tuple
    x: tuple
    y: tuple


class NotLinearKind(Kind):
    """Points of a calibration that are not on the line of the others. They can be left out.

    A standard that is wrong in several isotopes gives one message. What was
    left out here stays in the card, so that it can be taken back.

    Args:
        window (QWidget): The window; held weakly.
    """

    title = "Not linear"

    def __init__(self, window):
        self._window = weakref.ref(window)
        self._messages = None
        self._done = {}

    def lines(self):
        """Every line of the window.

        Returns:
            Iterable[Points]: Only the points that are used.
        """
        raise NotImplementedError

    def place_of(self, key):
        """str: Where a point is, such as the name of its standard."""
        raise NotImplementedError

    def effect(self, isotope, key):
        """What leaving out a point does to the line.

        Returns:
            tuple[float, float, float] | None: R² with it and without it, and
            the change of the slope; None when it cannot be left out.
        """
        raise NotImplementedError

    def show(self, isotope, key):
        """Show the line of an isotope that has a point."""
        raise NotImplementedError

    def is_left_out(self, isotope, key):
        """bool: Whether a point is left out now."""
        raise NotImplementedError

    def leave_out(self, isotopes, key, out):
        """Leave a point out of the lines of isotopes, or take it back.

        Args:
            isotopes (list[str]): Their names.
            key (object): The point.
            out (bool): False to take it back.
        """
        raise NotImplementedError

    def shown(self):
        """str | None: The isotope that the window shows; the card shows its line."""

    def forget(self):
        """Look at the lines again next time, because they changed."""
        self._messages = None

    def clear(self):
        """Forget everything."""
        self.forget()
        self._done.clear()

    def messages(self):
        """list[ui.warnings.card.Message]: One for each point that is not on its line."""
        if self._messages is None:
            self._messages = self._look()
        return self._messages

    def _look(self):
        off = {}
        for points in self.lines():
            found = find_off_line(points.x, points.y)
            if found is not None and self.effect(points.isotope, points.keys[found.number]):
                off.setdefault(points.keys[found.number], []).append((points, found))
        messages = [self._message(key, mine) for key, mine in
                    sorted(off.items(), key=lambda one: -max(abs(found.deviation) for _, found in one[1]))]
        for (place, key), (isotopes, message) in list(self._done.items()):
            if place != self.place():
                continue
            if any(self.is_left_out(isotope, key) for isotope in isotopes):
                messages.append(message)
            else:
                del self._done[place, key]
        return messages

    def _message(self, key, mine):
        mine = sorted(mine, key=lambda one: (one[0].isotope != self.shown(), -abs(one[1].deviation)))
        points, found = mine[0]
        name, isotopes = points.names[found.number], [one.isotope for one, _ in mine]
        before, after, slope = self.effect(points.isotope, key)
        others = f", with {len(mine) - 1} more isotope{'s' if len(mine) > 2 else ''}" if len(mine) > 1 else ""
        order = sorted(range(len(points.x)), key=lambda number: points.x[number])
        about = {
            "key": key, "isotope": Isotope.named(points.isotope).superscript, "place": f"in {self.place_of(key)}",
            "value": percent(found.deviation),
            "sketch": points_sketch([found.deviations[number] for number in order], order.index(found.number), name),
            "ends": (points.names[order[0]], points.names[order[-1]]),
            "more": "\n".join(f"{one.isotope}  {percent(own.deviation)}" for one, own in mine),
            "show": lambda: self.show(points.isotope, key)}
        why = "The detector may count too little there. " if found.highest else ""
        result = f"R² {before:.4f} → {after:.4f}, slope {percent(slope)}."
        solved = Message(**about, fact=f"{name} was {'below' if found.deviation < 0 else 'above'} the line{others}",
                         advice=f"✓ {name} is left out. {result}", solved=True, action="Take back",
                         act=lambda _: self._change(isotopes, key, False))
        return Message(**about, fact=f"{name} is {'below' if found.deviation < 0 else 'above'} the line{others}",
                       advice=f"{why}Suggestion: leave out {name}. {result}", action=f"Leave out {name}",
                       action_tip="Only for the isotopes in this message.",
                       act=lambda _: self._change(isotopes, key, True, solved))

    def _change(self, isotopes, key, out, solved=None):
        if out:
            self._done[self.place(), key] = isotopes, solved
        else:
            self._done.pop((self.place(), key), None)
        self.leave_out(isotopes, key, out)


class CalibrationWarnings(QObject):
    """The warnings of a calibration window. Nothing is looked for while the window is hidden.

    Attributes:
        closed (CalibrationClosed): Isotopes that the autoblanker closed.
        drift (CalibrationDrift): Signals that change slowly.
        spikes (CalibrationSpikes): Signals that change for a moment.
        lines (NotLinearKind): Points that are not on a line.
        board (WarningBoard): What shows them.
        toasts (ToastManager): The small messages of the window.

    Args:
        window (QWidget): The window.
        toolbar (QWidget): Its toolbar, which the card leaves free.
        add_button (callable): Puts a button into the toolbar.
        drift (CalibrationDrift): Finds signals that change slowly.
        lines (NotLinearKind): Finds points that are not on a line.
        closed (CalibrationClosed): Finds what the autoblanker closed.
        spikes (CalibrationSpikes): Finds signals that change for a moment.
        behind (QWidget | None): See :class:`ui.warnings.board.WarningBoard`.
    """

    def __init__(self, window, toolbar, add_button, drift, lines, closed, spikes, behind=None):
        super().__init__(window)
        self.closed, self.drift, self.lines, self.spikes = closed, drift, lines, spikes
        self.toasts = ToastManager(window, toolbar)
        self.board = WarningBoard(window, self.toasts, add_button, [closed, drift, spikes, lines], behind)
        self._searches = [InSteps(self, kind.steps, lambda result, kind=kind: self._take(kind, result),
                                  lambda kind=kind: self._end(kind)) for kind in (closed, drift, spikes)]
        self._signals_changed = self._waiting = False
        window.installEventFilter(self)

    @property
    def is_looking(self):
        """bool: Whether the search goes on."""
        return any(search.is_running for search in self._searches)

    def look(self):
        """Look at all runs again, because there are other signals."""
        self._signals_changed = True
        self.refresh()

    def refresh(self):
        """Show what is wrong now, because the lines changed."""
        self.lines.forget()
        self._waiting = not self.parent().isVisible()
        if self._waiting:
            return
        self.board.refresh()
        if self._signals_changed:
            self._signals_changed = False
            for search in self._searches:
                search.start()

    def clear(self):
        """Forget everything, such as when another project is opened."""
        for search in self._searches:
            search.stop()
        self.closed.clear()
        self.drift.clear()
        self.spikes.clear()
        self.lines.clear()
        self.board.clear()

    def eventFilter(self, window, event):
        """Do what was waiting, once the window can be seen."""
        if event.type() == QEvent.Type.Show and self._waiting:
            self.refresh()
        return False

    def _take(self, kind, result):
        kind.take(result)
        self.board.refresh()

    def _end(self, kind):
        kind.end()
        self.board.refresh()
