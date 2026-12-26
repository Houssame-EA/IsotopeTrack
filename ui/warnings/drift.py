"""The warning about a background that does not stay where it was."""
from __future__ import annotations

import weakref

from app import drift as app_drift
from core.model import Isotope
from ui.warnings.board import Kind
from ui.warnings.card import Message, percent, some
from ui.warnings.sketch import levels_sketch


def drift_message(place, drift, isotopes, lead, **more):
    """What the card says about a drift.

    Args:
        place (str): Where it is, such as ``"in Sample 1"``.
        drift (core.checks.drift.Drift): The drift.
        isotopes (list[tuple[str, float]]): The isotopes to name, with their
            change.
        lead (str): The one whose curve is drawn.
        more (object): The other fields of the message.

    Returns:
        ui.warnings.card.Message: The message.
    """
    first, last = drift.view
    length = max(last - first, 1e-9)
    when = "during the run" if drift.slow else f"at {drift.start:.0f} s"
    others = len(isotopes) - 1
    return Message(
        isotope=Isotope.named(lead).superscript, place=place, value=percent(dict(isotopes)[lead]),
        sketch=levels_sketch(drift.curves[lead], None if drift.slow else (
            (drift.start - first) / length, (drift.end - first) / length)),
        ends=("start", "end of the run") if drift.slow else (f"{first:.0f} s", f"{last:.0f} s"),
        fact=f"{when}, with {others} more isotope{'s' if others > 1 else ''}" if others else when,
        more="\n".join(f"{name}  {percent(change)}" for name, change in isotopes), **more)


def moving_window(points, seconds, solved):
    """What the card says about a moving window for the background.

    Args:
        points (int): Its length.
        seconds (float): The same in seconds.
        solved (bool): It is set already.

    Returns:
        dict: Fields of :class:`ui.warnings.card.Message`.
    """
    size = f"moving window of {points:,} points ({seconds:.3g} s)"
    if solved:
        return {"advice": f"✓ The background follows the signal, with a {size}.", "action": "Remove window",
                "action_tip": "The background is one level for the whole run again."}
    return {"advice": f"Suggestion: a {size}, so that the background follows the signal.", "action": "Apply window",
            "action_tip": f"The background is worked out over {seconds:.3g} s around each point, not over the whole "
                          "run.\nIt is the Window Size in the detection settings. Particles have to be detected "
                          "again after that."}


class RunDriftKind(Kind):
    """Drift inside runs. Each window says where its signals are, and what helps.

    Attributes:
        found (dict[object, list[core.checks.drift.Drift]]): What was found in
            each run.

    Args:
        window (QWidget): The window; held weakly.
    """

    title = "Signal drift"

    def __init__(self, window):
        self._window = weakref.ref(window)
        self._search = app_drift.DriftSearch()
        self._before = {}
        self._seen = set()
        self.found = {}

    def signals(self):
        """Where the signals are.

        Returns:
            app.drift.SampleSignals: Or a class with the same methods.
        """
        raise NotImplementedError

    def clear(self):
        """Forget everything."""
        self._search.forget()
        self._before.clear()
        self.found = {}

    def steps(self):
        """Look at every run again.

        Returns:
            Iterator: For :class:`ui.warnings.steps.InSteps`.
        """
        self._seen = set()
        return self._search.run(self.signals())

    def take(self, result):
        """Keep what was found in a run.

        Args:
            result (tuple[object, list[core.checks.drift.Drift]]): Run and drifts.

        Returns:
            object: The run.
        """
        run, drifts = result
        self._seen.add(run)
        if drifts:
            self.found[run] = drifts
        else:
            self.found.pop(run, None)
        return run

    def end(self):
        """Forget the runs that are gone."""
        for run in set(self.found) - self._seen:
            del self.found[run]
        for key in [key for key in self._before if key[0] not in self._seen]:
            del self._before[key]


class DriftKind(RunDriftKind):
    """Drift in the open sample of a main window. A moving window for the background helps.

    Args:
        window (MainWindow): The window; held weakly.
    """

    def signals(self):
        """app.drift.SampleSignals: Those of the project."""
        return app_drift.SampleSignals(self._window())

    def place(self):
        """str | None: The open sample."""
        return self._window().current_sample

    def messages(self):
        """list[ui.warnings.card.Message]: One for each drift of the open sample."""
        window = self._window()
        sample = window.current_sample
        shown = window.open_isotope.name if window.open_isotope else None
        messages = []
        for drift in self.found.get(sample) or ():
            isotopes = app_drift.measured(window, sample, drift)
            if isotopes:
                lead = shown if shown in dict(isotopes) else isotopes[0][0]
                messages.append(self._message(window, sample, drift, isotopes, lead))
        return messages

    def _message(self, window, sample, drift, isotopes, lead):
        points = app_drift.window_points(window, sample, drift)
        solved = not app_drift.not_followed(window, sample, drift)
        return drift_message(
            f"in {sample}", drift, isotopes, lead, key=(drift.slow, round(drift.start, 1)), solved=solved,
            show=lambda: self._show(drift, lead), act=lambda _: self._change(sample, drift, solved),
            **moving_window(points, drift.window_s, solved))

    def _show(self, drift, isotope):
        """Open the isotope and zoom to the drift."""
        window = self._window()
        window.open_isotope_named(isotope)
        window.plot_panel.show_view("time")
        first, last = drift.view
        window.plot_widget.show_time(first, last, max(drift.curves[isotope]),
                                     None if drift.slow else (drift.start, drift.end))

    def _change(self, sample, drift, solved):
        """Set the moving window, or take it away again."""
        window, key = self._window(), (sample, drift.slow, round(drift.start, 1))
        if solved:
            app_drift.stop_following(window, sample, drift, self._before.pop(key, {}))
            text = "The moving window is removed"
        else:
            self._before[key] = app_drift.follow(window, sample, drift)
            text = f"A moving window is set for {some(len(self._before[key]), 'isotope')}"
        window.detection_panel.refresh()
        window.detection_panel.update_attention()
        window.warnings.refresh()
        window.notify(f"{text}. Click Detect Peaks again.", "info", 6000)
