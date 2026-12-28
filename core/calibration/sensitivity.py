"""Which fit of the sensitivity calibration is used for an isotope.

The sensitivity window fits the standards of an isotope in several ways, and
the user can type a slope as well. One of these fits is chosen for each
isotope. Everything that turns its counts into an amount asks
:func:`fit_in_use`, so that tables, figures and exports always agree.
"""
from __future__ import annotations

from utils.numeric_format import as_scalar

SENSITIVITY = "Ionic Calibration"
"""Name of the sensitivity calibration among the calibration results."""

FITS = {
    "Force through zero": "zero",
    "Simple linear": "simple",
    "Weighted": "weighted",
    "Manual": "manual",
}
"""Name of each fit on screen, and its key in the results of an isotope."""

DEFAULT_FIT = "Force through zero"

INSTEAD = ("Weighted", "Simple linear", "Force through zero", "Manual")
"""What is used when an isotope does not have the chosen fit, in this order."""


def fit_in_use(results, chosen=None):
    """The fit used for an isotope: the chosen one, or the next one it has.

    Args:
        results (dict | None): Results of the isotope, with one entry per fit.
        chosen (str | None): Name of the chosen fit, :data:`DEFAULT_FIT` when
            None or not known.

    Returns:
        tuple[str, dict]: Name of the fit and its values, such as ``slope`` and
        ``r_squared``. An empty name and dictionary when there is no fit.
    """
    results = results or {}
    for name in (chosen if chosen in FITS else DEFAULT_FIT, *INSTEAD):
        if results.get(FITS[name]):
            return name, results[FITS[name]]
    return "", {}


def counts_per_fg(fit, transport_rate):
    """Counts given by 1 fg of an isotope that reaches the plasma.

    Args:
        fit (dict): Fit in use; its slope is in counts per second for 1 µg/L.
        transport_rate (float): Transport rate, µL/s.

    Returns:
        float | None: None without a slope or a transport rate.
    """
    rate = as_scalar(transport_rate)
    if not fit or "slope" not in fit or not rate or not rate > 0:
        return None
    return as_scalar(fit["slope"]) / (rate * 1000)
