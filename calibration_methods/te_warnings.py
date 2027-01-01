"""The warnings of the Transport Rate window, about the method that is shown."""
from __future__ import annotations

from app.drift import points_in
from core.checks.drift import WINDOW_S
from core.checks.spikes import points_in_piece
from calibration_methods.run_warnings import (
    CalibrationClosed,
    CalibrationDrift,
    CalibrationSpikes,
    CalibrationWarnings,
    NotLinearKind,
    Points,
    RunSignals,
)
from ui.widgets.amounts import amount
from calibration_methods.te_parameters import WINDOW_POINTS
from ui.warnings.drift import moving_window

SAMPLE, STANDARD, SIZE = "sample", "standard", "size"
"""What the key of a run or of a point begins with."""


class RunDrift(CalibrationDrift):
    """Slow drift inside the particle samples and the ionic standards of the method that is shown.

    The background of a particle sample can be followed by a moving window, as
    in the main window.
    """

    def _runs(self):
        method = self._window().method
        return {**{(SAMPLE, path): run for path, run in getattr(method, "samples", {}).items()},
                **{(STANDARD, path): run for path, run in getattr(method, "standards", {}).items()}}

    def signals(self):
        """RunSignals: The chosen isotope in every run."""
        isotope = getattr(self._window().method, "isotope", None)
        return RunSignals({key: run for key, run in self._runs().items() if isotope and run.signal is not None},
                          lambda run: [isotope.name], lambda run, name: run.signal)

    def place(self):
        """QWidget: The method that is shown."""
        return self._window().method

    def run_of(self, key):
        """Run | None: The one with this key."""
        return self._runs().get(key)

    def show(self, key, isotope):
        """Show the signal of a run.

        Returns:
            EnhancedPlotWidget: The plot.
        """
        kind, path = key
        method = self._window().method
        return method.show_run(path) if kind == SAMPLE else method.show_standard(path)

    def changed(self, key):
        """Use a run again, after a time range was left out or taken back."""
        window, (kind, path) = self._window(), key
        if kind == SAMPLE:
            window.method.use_settings(path, {})
        else:
            window.method.ionic.regions_changed()
            window.method.calculate_again()
        window.warnings.look()

    def solution(self, key, drift):
        """dict: See :meth:`CalibrationDrift.solution`."""
        kind, path = key
        if kind == STANDARD:
            return super().solution(key, drift)
        method, run = self._window().method, self.run_of(key)
        lowest, highest = WINDOW_POINTS
        points = min(max(points_in(WINDOW_S, run.dwell), lowest), highest)
        now = method.detection_params_table.settings_of(path)
        solved = bool(now["use_window_size"]) and now["window_size"] <= 1.5 * points
        return {**moving_window(points, points * run.dwell, solved), "solved": solved,
                "act": lambda _: self._change(key, points, now, solved)}

    def _change(self, key, points, now, solved):
        """Set the moving window of a sample, or take it away again."""
        place = key, "drift"
        if solved:
            settings = self._before.pop(place, None) or {"use_window_size": False}
        else:
            self._before[place] = {name: now[name] for name in ("use_window_size", "window_size")}
            settings = {"use_window_size": True, "window_size": points}
        self.use_settings(key, settings)

    def use_settings(self, key, settings):
        """Change the detection settings of a particle sample.

        Args:
            key (tuple[str, str]): Key of its run.
            settings (dict): The new values.
        """
        window = self._window()
        window.method.use_settings(key[1], settings)
        window.warnings.refresh()
        window.warnings.toasts.info("Calculate the transport rate again." if self.run_of(key).found else
                                    "It is used when you detect the particles.", 6000)


class RunSpikes(CalibrationSpikes):
    """Spikes inside the particle samples and the ionic standards of the method that is shown.

    In a particle sample the background can follow them with a short window, as in the main window.
    """

    def matters(self, key, moment):
        """bool: Whether a spike changes what is worked out from the run."""
        return key[0] == SAMPLE or super().matters(key, moment)

    def solution(self, key, moment):
        """dict: See :meth:`CalibrationSpikes.solution`."""
        kind, path = key
        if kind == STANDARD:
            return super().solution(key, moment)
        points = points_in_piece(self.drift.run_of(key).dwell)
        solved = self._window().method.detection_params_table.settings_of(path)["follow_spikes"]
        size = f"short window of {points:,} points ({points * self.drift.run_of(key).dwell:.2g} s)"
        return {"advice": f"✓ The background follows the spikes, with a {size}." if solved else
                f"Suggestion: a {size}, only in the spikes. The rest of the run stays as it is.",
                "action": "Remove window" if solved else "Apply window", "solved": solved,
                "action_tip": "It is “Spikes” in the column Window Size of the detection settings.",
                "act": lambda _: self.drift.use_settings(key, {"follow_spikes": not solved})}


class RunsClosed(CalibrationClosed):
    """The closed times in the particle samples and the standards of the method that is shown."""

    not_used = "The run cannot be used now."
    scope = "sample"


class MassNotLinear(NotLinearKind):
    """Ionic standards and particle sizes of the mass method that are not on the line of the others."""

    def place(self):
        """tuple[QWidget, Isotope | None]: The method that is shown, and its isotope."""
        method = self._window().method
        return method, getattr(method, "isotope", None)

    def lines(self):
        """Iterable[Points]: The line of the standards, and the one of the particles."""
        method = self._window().method
        ionic = getattr(method, "ionic", None)
        if ionic is None or method.isotope is None:
            return
        name = method.isotope.name
        used = ionic.used_points()
        if len(used) > 3:
            yield Points(name, *zip(*(((STANDARD, run.path), amount(x, "concentration"), x, y) for run, x, y in used)))
        sizes = method.used_sizes()
        if len(sizes) > 2:
            yield Points(name, *zip((None, "0", 0.0, 0.0), *(
                ((SIZE, size["diameter"], size.get("density")), amount(size["diameter"], "diameter"), size["mass"], size["mean"])
                for size in sizes)))

    def place_of(self, key):
        """str: Name of the standard, or what the sizes are from."""
        kind, path, *_ = key
        standards = self._window().method.ionic.standards
        return "the particle samples" if kind == SIZE else standards[path].name if path in standards else str(path)

    def effect(self, isotope, key):
        """tuple[float, float, float] | None: See :meth:`NotLinearKind.effect`."""
        kind, *what = key
        method = self._window().method
        return method.effect_without(*what) if kind == SIZE else method.ionic.effect_without(*what)

    def show(self, isotope, key):
        """Show the line of the standards, or the one of the particles."""
        self._window().method.show_line(key[0] == STANDARD)

    def is_left_out(self, isotope, key):
        """bool: Whether a point is left out."""
        kind, *what = key
        method = self._window().method
        return method.is_size_left_out(*what) if kind == SIZE else method.ionic.is_left_out(*what)

    def leave_out(self, isotopes, key, out):
        """Leave a point out of its line, or take it back. The transport rate is calculated again."""
        kind, *what = key
        method = self._window().method
        if kind == SIZE:
            method.leave_out_size(*what, out)
        else:
            method.ionic.leave_out(*what, out)
        method.calculate_again()


class TransportWarnings(CalibrationWarnings):
    """The warnings of the Transport Rate window.

    Args:
        window (TransportRateCalibrationWindow): The window.
        toolbar (QWidget): Its toolbar.
        add_button (callable): Puts a button into the toolbar.
        behind (QWidget): What fills the window.
    """

    def __init__(self, window, toolbar, add_button, behind):
        drift = RunDrift(window)
        super().__init__(window, toolbar, add_button, drift, MassNotLinear(window), RunsClosed(window, drift),
                         RunSpikes(window, drift), behind)
