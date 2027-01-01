"""The warning about a background that goes slowly up or down during the run."""
from __future__ import annotations

from app import drift as app_drift
from core.checks.drift import WINDOW_S
from core.model import Isotope
from ui.warnings.card import Message, percent, some
from ui.warnings.runs import RunKind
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
    return Message(
        isotope=Isotope.named(lead).superscript, place=place, value=percent(dict(isotopes)[lead]),
        sketch=levels_sketch(drift.curves[lead]), ends=("start", "end of the run"),
        fact=f"during the run{and_others(isotopes)}",
        more="\n".join(f"{name}  {percent(change)}" for name, change in isotopes), **more)


def and_others(isotopes):
    """How many isotopes there are besides the one that is named.

    Args:
        isotopes (list): All of them.

    Returns:
        str: Such as ``", with 2 more isotopes"``, empty for one alone.
    """
    return f", with {some(len(isotopes) - 1, 'more isotope')}" if len(isotopes) > 1 else ""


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


class RunDriftKind(RunKind):
    """Slow drift inside runs. What helps depends on the window."""

    title = "Signal drift"

    def __init__(self, window):
        super().__init__(window, app_drift.DriftSearch())
        self._before = {}

    def clear(self):
        """Forget everything."""
        super().clear()
        self._before.clear()

    def end(self):
        """Forget the runs that are gone."""
        super().end()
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
        points = app_drift.window_points(window, sample)
        solved = not app_drift.not_followed(window, sample, drift)
        return drift_message(
            f"in {sample}", drift, isotopes, lead, key="drift", solved=solved,
            show=lambda: self._show(drift, lead), act=lambda _: self._change(sample, drift, solved),
            **moving_window(points, WINDOW_S, solved))

    def _show(self, drift, isotope):
        """Open the isotope and show its whole run."""
        window = self._window()
        window.open_isotope_named(isotope)
        window.plot_panel.show_view("time")
        window.plot_widget.show_time(*drift.view, max(drift.curves[isotope]))

    def _change(self, sample, drift, solved):
        """Set the moving window, or take it away again."""
        window, key = self._window(), (sample, "drift")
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
