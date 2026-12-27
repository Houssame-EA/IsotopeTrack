"""The fits of the Sensitivity window: of each isotope, and which one is used."""
from __future__ import annotations

import numpy as np

from core.calibration import sensitivity_checks
from core.calibration.regression import (
    compute_figures_of_merit,
    fit_zero,
    run_all_fits_on_subset,
    slope_uncertainty,
)
from core.calibration.sensitivity import DEFAULT_FIT, FITS
from core.checks.linearity import find_off_line
from core.model import Isotope
from core.model.elements import abundance_of, density_of

MANUAL = "Manual"
"""Name of the fit that is a slope typed by hand."""

BEST = "Auto (Best R²)"
"""What is chosen to take the best fit of every isotope."""

FITTED = {name: key for name, key in FITS.items() if name != MANUAL}
"""The fits that are worked out, with their keys in the results of an isotope."""

SMALLEST_SLOPE = 1e-6
"""The smallest slope that can be typed."""

LEAST_FOR_A_LINE = 4
"""Standards that are needed, at least, to tell which one is not on the line of the others."""

NOTHING = float("nan")


def _complete(results):
    """Results of an older version, with the points that it did not keep as empty lists."""
    for found in results.values():
        for key in ("x", "y", "y_std"):
            found.setdefault(key, [])
        if len(found.setdefault("folders", [])) != len(found["x"]):
            found["folders"] = [f"Point {number + 1}" for number in range(len(found["x"]))]
        for key in FITS.values():
            if found.get(key):
                found[key].setdefault("y_fit", [])
    return results


class SensitivityFits:
    """The sensitivity of each isotope, from its standards or typed by hand.

    Everything is kept by the name of the isotope, such as ``"56Fe"``.

    Attributes:
        results (dict[str, dict]): The fits by the keys of
            :data:`core.calibration.sensitivity.FITS`, the points as ``x``
            (ppb), ``y`` and ``y_std`` (counts/s), the paths of their standards
            as ``folders`` and the ``density`` of the element.
        chosen (dict[str, str]): Name of the fit that is used.
        typed (dict[str, dict]): The fits with a slope typed by hand.
        left_out (dict[str, set[str]]): Paths of the standards that are not in
            the fits.
        corrects_drift (bool): Correct the standards with one that was measured
            several times.
    """

    def __init__(self):
        self.results = {}
        self.chosen = {}
        self.typed = {}
        self.left_out = {}
        self.corrects_drift = False

    def use(self, results, chosen):
        """Work with fits that were made before.

        Args:
            results (dict[str, dict]): The fits of each isotope; they are
                changed from then on.
            chosen (dict[str, str]): Name of the fit that is used, likewise.
        """
        self.results, self.chosen = _complete(results), chosen
        self.typed.update((isotope, fits["manual"]) for isotope, fits in results.items() if fits.get("manual"))

    def calculate(self, points, loaded, fit):
        """Fit every isotope again. The chosen fits and the slopes typed by hand stay.

        Args:
            points (dict[str, list[tuple]]): Path, concentration in ppb, mean
                and standard deviation in counts/s of each standard, in the
                order of the measurement.
            loaded (Iterable[str]): Paths of all standards.
            fit (str): Name of the fit to use for an isotope that has none
                yet; :data:`core.calibration.sensitivity.DEFAULT_FIT` when that
                is a slope typed by hand.
        """
        loaded = set(loaded)
        self.left_out = {isotope: kept for isotope, paths in self.left_out.items() if (kept := paths & loaded)}
        found = {isotope: self._fitted(isotope, mine) for isotope, mine in points.items() if mine}
        self.results = {isotope: fits for isotope, fits in found.items() if fits}
        for isotope, found in self.results.items():
            if isotope in self.typed:
                self.typed[isotope] = found["manual"] = self._typed_fit(isotope, self.typed[isotope]["slope"])
                self.chosen.setdefault(isotope, MANUAL)
            else:
                self.chosen.setdefault(isotope, DEFAULT_FIT if fit == MANUAL else fit)

    def _fitted(self, isotope, points):
        """The results of an isotope, None when too few of its standards are left."""
        paths, *values = zip(*points)
        x, y, y_std = map(np.array, values)
        density = density_of(Isotope.named(isotope).element)
        density = "N/A" if density is None else density
        if len(paths) == 1:
            slope = fit_zero(x, y)["slope"]
            fit = {"slope": slope, "intercept": 0.0, "r_squared": 1.0, "y_fit": (slope * x).tolist(),
                   **compute_figures_of_merit(slope, 0.0, float(y_std[0]))}
            return {**{key: dict(fit) for key in FITTED.values()}, "x": x.tolist(), "y": y.tolist(),
                    "y_std": y_std.tolist(), "density": density, "folders": list(paths),
                    "excluded_folders": [], "single_point": True}
        return self._fit(isotope, x, y, y_std, paths, density)

    def _fit(self, isotope, x, y, y_std, paths, density):
        """Fit the standards of an isotope that are not left out, None when there are too few."""
        left_out = self.left_out.get(isotope, set())
        used = np.array([path not in left_out for path in paths])
        factors = sensitivity_checks.drift_factors(x, y, used) if self.corrects_drift else None
        by = 1.0 if factors is None else factors
        fits = run_all_fits_on_subset(x, y / by, y_std / by, used, density)
        if fits is None:
            return None
        if factors is not None:
            fits.update(y_raw=y.tolist(), y_std_raw=y_std.tolist(), drift_factors=factors.tolist())
        return {**fits, "folders": list(paths), "excluded_folders": sorted(left_out)}

    def refit(self, isotope):
        """Fit an isotope again, after its standards were left out or taken back.

        Args:
            isotope (str): Its name.

        Returns:
            bool: False when too few standards are left; nothing changes then.
        """
        old = self.results.get(isotope)
        if not old or not old.get("folders"):
            return False
        x, y, y_std = (np.asarray(old.get(f"{key}_raw", old.get(key, [])), dtype=float) for key in ("x", "y", "y_std"))
        new = self._fit(isotope, x, y, y_std, old["folders"], old.get("density", "N/A"))
        if new is None:
            return False
        self.results[isotope] = new
        if isotope in self.typed:
            self.typed[isotope] = new["manual"] = self._typed_fit(isotope, self.typed[isotope]["slope"])
        return True

    def without(self, isotope, path):
        """The fits of an isotope as they would be without a standard. Nothing is changed.

        Args:
            isotope (str): Its name.
            path (str): Path of the standard.

        Returns:
            dict | None: The fits; None when too few standards would be left.
        """
        found, before = self.results[isotope], self.left_out.get(isotope)
        x, y, y_std = (np.asarray(found.get(f"{key}_raw", found[key]), dtype=float) for key in ("x", "y", "y_std"))
        self.left_out[isotope] = {*(before or ()), path}
        try:
            return self._fit(isotope, x, y, y_std, found["folders"], found.get("density", "N/A"))
        finally:
            if before is None:
                del self.left_out[isotope]
            else:
                self.left_out[isotope] = before

    def toggle(self, isotope, number):
        """Leave a standard out of the fits of an isotope, or take it back.

        Args:
            isotope (str): Its name.
            number (int): Which of its standards.

        Returns:
            bool: False when it cannot be left out.
        """
        path = self.results[isotope]["folders"][number]
        before = self.left_out.get(isotope, set())
        self.left_out[isotope] = before ^ {path}
        if self.refit(isotope):
            return True
        self.left_out[isotope] = before
        return False

    def take_all_back(self, isotope):
        """Use all standards of an isotope again.

        Args:
            isotope (str): Its name.

        Returns:
            bool: False when none was left out.
        """
        return bool(self.left_out.pop(isotope, None)) and self.refit(isotope)

    def forget_standards(self, paths):
        """Take away the fits, after standards were removed.

        Args:
            paths (Iterable[str]): Paths of the removed standards.
        """
        self.results = {}
        for left_out in self.left_out.values():
            left_out.difference_update(paths)

    def first_slope(self, isotope, otherwise):
        """The slope that typing by hand starts from.

        Args:
            isotope (str): Its name.
            otherwise (float): What to take without a fit.

        Returns:
            float: The slope of the simple line, in counts/s per ppb.
        """
        slope = float(self.results.get(isotope, {}).get("simple", {}).get("slope") or 0.0)
        return slope if slope > 0 else max(otherwise, SMALLEST_SLOPE)

    def type_slope(self, isotope, slope):
        """Use a slope that was typed by hand.

        Args:
            isotope (str): Its name.
            slope (float): Counts/s per ppb.

        Returns:
            bool: False when it is not positive; nothing changes then.
        """
        if not np.isfinite(slope) or slope <= 0:
            return False
        self.typed[isotope] = self._typed_fit(isotope, slope)
        if isotope in self.results:
            self.results[isotope]["manual"] = self.typed[isotope]
        self.chosen[isotope] = MANUAL
        return True

    def _typed_fit(self, isotope, slope):
        """The fit with a slope typed by hand.

        The line goes through the origin. Its LOD and LOQ come from the noise of
        the lowest standard, as those of the other fits. It has no R², because
        it was not fitted.
        """
        found = self.results.get(isotope, {})
        x, y_std = (np.asarray(found.get(key, []), dtype=float) for key in ("x", "y_std"))
        limits = {"lod": NOTHING, "loq": NOTHING, "bec": 0.0}
        if len(x) and len(x) == len(y_std):
            left_out = self.left_out.get(isotope, set())
            used = [n for n, path in enumerate(found.get("folders", ())) if path not in left_out] or range(len(x))
            lowest = min(used, key=lambda n: x[n])
            limits = compute_figures_of_merit(slope, 0.0, float(y_std[lowest]))
        density = density_of(Isotope.named(isotope).element)
        return {"slope": float(slope), "intercept": 0.0, "r_squared": NOTHING, "y_fit": (slope * x).tolist(),
                "density": found.get("density", "N/A") if density is None else density, **limits}

    def forget_slope(self, isotope):
        """Use the best fit again instead of the slope that was typed by hand.

        Args:
            isotope (str): Its name.
        """
        self.typed.pop(isotope, None)
        self.results.get(isotope, {}).pop("manual", None)
        if self.chosen.get(isotope) == MANUAL:
            if isotope in self.results:
                self.chosen[isotope] = self.best(isotope)
            else:
                del self.chosen[isotope]

    def best(self, isotope):
        """The fit with the highest R².

        Args:
            isotope (str): Its name.

        Returns:
            str: Name of the fit.
        """
        fits = self.results[isotope]
        return max(FITTED, key=lambda name: fits.get(FITTED[name], {}).get("r_squared", 0))

    def choose(self, isotope, name, slope):
        """Choose the fit that is used for an isotope.

        Args:
            isotope (str): Its name.
            name (str): Name of the fit.
            slope (float): What typing by hand starts from without a fit.
        """
        self.chosen[isotope] = name
        if name == MANUAL and isotope not in self.typed and isotope in self.results:
            self.type_slope(isotope, self.first_slope(isotope, slope))

    def choose_for_all(self, name, isotopes, slope):
        """Choose the fit of every isotope.

        Those with a slope typed by hand keep it.

        Args:
            name (str): Name of the fit, or :data:`BEST`.
            isotopes (list[str]): The chosen isotopes.
            slope (float): What typing by hand starts from without a fit.
        """
        if name == BEST:
            self.chosen.clear()
        for isotope in isotopes if name == MANUAL else self.results:
            if isotope in self.typed:
                if name in (MANUAL, BEST):
                    self.chosen[isotope] = MANUAL
            elif name == MANUAL:
                self.type_slope(isotope, self.first_slope(isotope, slope))
            else:
                self.chosen[isotope] = self.best(isotope) if name == BEST else name

    def used(self, isotope):
        """The standards of an isotope that are not left out.

        Args:
            isotope (str): Its name.

        Returns:
            list[int]: Their numbers.
        """
        left_out = self.left_out.get(isotope, ())
        return [number for number, path in enumerate(self.results[isotope]["folders"]) if path not in left_out]

    def on_a_line(self, isotope):
        """The standards that must be on a line, for the message "Not linear" and for the checks.

        Args:
            isotope (str): Its name.

        Returns:
            list[int]: Numbers of the standards that are used; empty with fewer
            than four, or with a slope typed by hand.
        """
        used = self.used(isotope)
        return used if len(used) >= LEAST_FOR_A_LINE and self.chosen.get(isotope) != MANUAL else []

    def _linearity(self, isotope):
        """dict | None: Whether the standards are on a line: up to which one, or which one is not."""
        numbers = self.on_a_line(isotope)
        if not numbers:
            return None
        x, y = (np.asarray(self.results[isotope][key], dtype=float)[numbers] for key in ("x", "y"))
        off = find_off_line(x, y)
        return {"flag": off is not None, "up_to": float(x.max()), "at_x": off and float(x[off.number]),
                "deviation_pct": off and 100 * off.deviation}

    def checks(self, history):
        """Look for problems of the calibration.

        Args:
            history (sensitivity_checks.SensitivityHistory): The slopes of
                earlier days.

        Returns:
            list[dict]: The checks of each isotope, by mass, with the number of
            their ``warnings``.
        """
        rows, abundances = [], {}
        for name in sorted(self.results, key=Isotope.named):
            isotope, found = Isotope.named(name), self.results[name]
            fits = {key: found[key] for key in FITS.values() if found.get(key)}
            method = FITS.get(self.chosen.get(name), "simple")
            slope = float(fits.get(method, fits.get("simple", {})).get("slope", NOTHING))
            abundances[name] = isotope.element, slope, abundance_of(isotope.element, name)
            left_out = self.left_out.get(name, set())
            used = np.array([path not in left_out for path in found["folders"]], dtype=bool)
            x, y, y_std = (np.asarray(found[key], dtype=float)[used] for key in ("x", "y", "y_std"))
            measured = np.asarray(found.get("y_raw", found["y"]), dtype=float)[used]
            drift = sensitivity_checks.repeat_standard_drift(x, measured)
            if drift and found.get("drift_factors") is not None:
                drift.update(corrected=True, flag=False)
            rows.append({
                "isotope": name, "method": method, "slope": slope,
                "ci95": slope_uncertainty(x, y, y_std, method)["ci95"] if len(x) and method != "manual" else NOTHING,
                "linearity": self._linearity(name), "drift": drift,
                "blank": sensitivity_checks.blank_source(x), "history": history.compare(name, slope)})
        abundance = sensitivity_checks.abundance_check(abundances)
        for row in rows:
            row["abundance"] = abundance.get(row["isotope"])
            flagged = [row[key] and row[key]["flag"] for key in ("linearity", "drift", "history", "abundance")]
            row["warnings"] = sum(map(bool, flagged)) + bool(row["blank"] and not row["blank"]["is_blank"])
        return rows

    def state(self):
        """What a session or a project keeps.

        Returns:
            dict: The state.
        """
        return {"calibration_results": self.results, "sensitivity_overrides": self.typed,
                "isotope_method_preferences": self.chosen, "drift_correction": self.corrects_drift,
                "excluded_points": {isotope: list(paths) for isotope, paths in self.left_out.items()}}

    def restore(self, state):
        """Take over what a session or a project keeps.

        Args:
            state (dict): From :meth:`state`. What a session file does not
                have is taken from the results.
        """
        self.results = _complete(state.get("calibration_results") or {})
        self.chosen = state.get("isotope_method_preferences") or {}
        self.corrects_drift = bool(state.get("drift_correction"))
        left_out = state.get("excluded_points")
        if left_out is None:
            left_out = {isotope: found.get("excluded_folders") for isotope, found in self.results.items()}
        self.left_out = {isotope: set(paths) for isotope, paths in left_out.items() if paths}
        typed = state.get("sensitivity_overrides")
        if typed is None:
            typed = {isotope: found["manual"] for isotope, found in self.results.items() if found.get("manual")}
        self.typed = {isotope: self._typed_fit(isotope, float(fit["slope"])) for isotope, fit in typed.items()}
        for isotope, fit in self.typed.items():
            if isotope in self.results:
                self.results[isotope]["manual"] = fit
