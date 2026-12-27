"""The calibration of a project, and what is worked out again when it changes.

The values are in the window's :class:`core.model.calibration.Calibration`.
The windows in which the user calibrates are opened by
:mod:`ui.dialogs.calibration`, and give their results to :func:`take_result`.
"""
from __future__ import annotations

from app.amounts import update_amounts
from app.window_attributes import forward_attributes
from calibration_methods import calibration_registry
from core.calibration.limits import detection_limits
from core.calibration.sensitivity import SENSITIVITY
from core.model import Isotope

install_window_attributes = forward_attributes("calibration", {
    "calibration_results": "results",
    "isotope_method_preferences": "chosen_fits",
    "selected_transport_rate_methods": "transport_methods",
    "average_transport_rate": "transport_rate",
    "sample_flow_rate_ul_s": "flow_rate_ul_s",
    "sample_flow_rate_unit": "flow_rate_unit",
})
"""Class decorator: the main window's calibration attributes, backed by ``calibration``."""


def take_result(window, method, found):
    """Keep the result of a calibration window and use it.

    Args:
        window (MainWindow): Window holding the project.
        method (str): Name the calibration window gives to its result, see
            :mod:`calibration_methods.calibration_registry`.
        found (float | dict): Transport rate in µL/s, or the ``results`` and the
            ``method_preferences`` of the sensitivity calibration.
    """
    calibration = window.calibration
    if calibration_registry.is_ionic(method):
        calibration.results[SENSITIVITY] = found["results"]
        calibration.chosen_fits = found["method_preferences"]
    elif calibration_registry.is_transport_signal(method):
        calibration.results[method] = {"transport_rate": found}
        if method not in calibration.transport_methods:
            calibration.transport_methods.append(method)
        calibration.transport_rate = calibration.average_transport_rate()
    update(window)


def take_compounds(window, found):
    """Keep the compounds of the mass fraction calculator and use them.

    Args:
        window (MainWindow): Window holding the project.
        found (dict): ``mass_fractions``, ``densities``, ``formulas`` and
            ``molecular_weights`` by element, and either ``apply_to_all`` or
            the ``selected_samples`` they are for.
    """
    fractions, densities = found["mass_fractions"], found["densities"]
    weights, formulas = found.get("molecular_weights", {}), found.get("formulas")
    service = window.mass_fraction_service
    if found["apply_to_all"]:
        service.set_element_infos(fractions, densities, weights, formulas)
        for isotope, results in window.calibration.sensitivity.items():
            element = Isotope.named(isotope).element
            if element in densities:
                results["density"] = densities[element]
                if weights.get(element):
                    results["molecular_weight"] = weights[element]
    else:
        service.set_sample_infos(fractions, densities, weights, found.get("selected_samples", []), formulas)
    update(window)


def update(window):
    """Work out again what depends on the calibration, after any change to it.

    Args:
        window (MainWindow): Window holding the project.
    """
    update_limits(window)
    if window.sample_particle_data.get(window.current_sample):
        update_amounts(window, window.current_sample)


def update_limits(window):
    """Work out the detection limits of every sample again.

    Args:
        window (MainWindow): Window holding the project.
    """
    calibration = window.calibration
    limits = {}
    for sample, thresholds in window.element_thresholds.items():
        dwell_s = (window.sample_dwell_times.get(sample) or 0) / 1000
        found = {}
        for isotope, values in (thresholds or {}).items():
            density = (calibration.sensitivity.get(isotope) or {}).get("density")
            found[isotope] = detection_limits(
                values, calibration.fit(isotope)[1], calibration.transport_rate, dwell_s, density)
        limits[sample] = {isotope: values for isotope, values in found.items() if values}
    window.element_limits = {sample: values for sample, values in limits.items() if values}
