"""The warnings of the Sensitivity window."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from calibration_methods.run_warnings import (
    CalibrationClosed,
    CalibrationDrift,
    CalibrationWarnings,
    NotLinearKind,
    Points,
    RunSignals,
)
from ui.widgets.amounts import amount
from core.calibration.sensitivity import FITS
from core.calibration.sensitivity_checks import repeat_standard_drift
from core.calibration.sensitivity_fits import MANUAL
from core.model import Isotope, isotopes_of
from ui.warnings.card import Message, percent
from ui.warnings.sketch import levels_sketch


def _used(fits, isotope):
    """Which standards of an isotope are used.

    Args:
        fits (core.calibration.sensitivity_fits.SensitivityFits): The fits.
        isotope (str): Name of the isotope.

    Returns:
        list[int]: Their numbers.
    """
    left_out = fits.left_out.get(isotope, ())
    return [number for number, path in enumerate(fits.results[isotope]["folders"]) if path not in left_out]


class StandardDrift(CalibrationDrift):
    """Drift inside the standards, and between those that were measured several times."""

    def __init__(self, window):
        super().__init__(window)
        self._repeats = None

    def signals(self):
        """RunSignals: The chosen isotopes in every standard."""
        window = self._window()
        isotopes = {isotope.name: isotope for isotope in isotopes_of(window.selected_isotopes)}
        return RunSignals(window.standards,
                          lambda standard: [name for name, isotope in isotopes.items()
                                            if standard.measured_mass(isotope) is not None],
                          lambda standard, name: standard.signal_of(isotopes[name]))

    def run_of(self, key):
        """Standard | None: The one with this path."""
        return self._window().standards.get(key)

    def show(self, key, isotope):
        """Show the signal of an isotope in a standard.

        Returns:
            EnhancedPlotWidget: The plot.
        """
        window = self._window()
        window.show_standard(key, isotope)
        return window.count_vs_time_widget

    def changed(self, key):
        """Calculate again, after a time range was left out or taken back."""
        self._window().regions_changed()

    def forget(self):
        """Compare the repeats again next time, because the fits changed."""
        self._repeats = None

    def messages(self):
        """list[ui.warnings.card.Message]: Between the repeats first, then inside the standards."""
        if self._repeats is None:
            self._repeats = self._between_repeats()
        return [*self._repeats, *super().messages()]

    def _between_repeats(self):
        """list[ui.warnings.card.Message]: One when standards that were repeated changed."""
        window = self._window()
        fits, drifts = window.fits, {}
        for isotope, found in fits.results.items():
            used = _used(fits, isotope)
            x, y = (np.asarray(values, dtype=float)[used] for values in (found["x"], found.get("y_raw", found["y"])))
            drift = repeat_standard_drift(x, y)
            if drift and drift["flag"]:
                drifts[isotope] = drift, y[np.isclose(x, drift["at_x"])]
        if not drifts:
            return []
        shown = window.results_tab.isotope
        lead = shown if shown in drifts else max(drifts, key=lambda isotope: abs(drifts[isotope][0]["max_drift_pct"]))
        drift, levels = drifts[lead]
        others = len(drifts) - 1
        name = amount(drift["at_x"], "concentration")
        return [Message(
            key="repeats", isotope=Isotope.named(lead).superscript, place=f"{name}, {drift['repeats']} times",
            value=percent(drift["max_drift_pct"] / 100), sketch=levels_sketch(levels), ends=("first", "last"),
            fact="between the repeats" + (f", with {others} more isotope{'s' if others > 1 else ''}" if others else ""),
            more="\n".join(f"{isotope}  {percent(one['max_drift_pct'] / 100)}" for isotope, (one, _) in drifts.items()),
            solved=fits.corrects_drift,
            advice="✓ Every standard is corrected for it, from the repeats." if fits.corrects_drift else
            "Suggestion: correct every standard for it, from the repeats.",
            action="Remove correction" if fits.corrects_drift else "Correct drift",
            action_tip="The same as “Drift correction” in the toolbar.", show=lambda: window.show_fit(lead),
            act=lambda _: window.drift_action.toggle())]


class StandardsNotLinear(NotLinearKind):
    """Standards that are not on the line of the others."""

    def lines(self):
        """Iterable[Points]: The line of each isotope, but not a slope typed by hand."""
        fits = self._window().fits
        for isotope, found in fits.results.items():
            used = _used(fits, isotope)
            if fits.chosen.get(isotope) == MANUAL or len(used) < 4:
                continue
            yield Points(isotope, *zip(*((
                found["folders"][number], amount(found["x"][number], "concentration"), found["x"][number], found["y"][number])
                for number in used)))

    def shown(self):
        """str | None: The isotope in the tab with the results."""
        return self._window().results_tab.isotope

    def place_of(self, key):
        """str: Name of the standard."""
        standard = self._window().standards.get(key)
        return Path(key).name if standard is None else standard.name

    def effect(self, isotope, key):
        """tuple[float, float, float] | None: See :meth:`NotLinearKind.effect`."""
        fits = self._window().fits
        name = FITS.get(fits.chosen.get(isotope), "simple")
        before, after = fits.results[isotope].get(name), (fits.without(isotope, key) or {}).get(name)
        if not before or not after or not before["slope"]:
            return None
        return before["r_squared"], after["r_squared"], after["slope"] / before["slope"] - 1

    def show(self, isotope, key):
        """Show the fit of an isotope."""
        self._window().show_fit(isotope)

    def is_left_out(self, isotope, key):
        """bool: Whether a standard is left out for an isotope."""
        return key in self._window().fits.left_out.get(isotope, ())

    def leave_out(self, isotopes, key, out):
        """Leave a standard out of the fits of isotopes, or take it back."""
        self._window().leave_out(isotopes, key, out)


class SensitivityWarnings(CalibrationWarnings):
    """The warnings of the Sensitivity window.

    Args:
        window (IonicCalibrationWindow): The window.
        toolbar (QWidget): Its toolbar.
        add_button (callable): Puts a button into the toolbar.
    """

    def __init__(self, window, toolbar, add_button):
        drift = StandardDrift(window)
        super().__init__(window, toolbar, add_button, drift, StandardsNotLinear(window),
                         CalibrationClosed(window, drift))
        window.count_vs_time_widget.sigRangeChanged.connect(self.board.card.look_behind_soon)
        window.tab_widget.currentChanged.connect(self.board.card.look_behind_soon)

    def refresh(self):
        """Show what is wrong now, because the fits changed."""
        self.drift.forget()
        super().refresh()
