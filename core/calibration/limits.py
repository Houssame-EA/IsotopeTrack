"""Detection limits of an isotope in mass, size and concentration."""
from __future__ import annotations

import math

import numpy as np

from core.calibration.amounts import sphere_diameter
from core.calibration.sensitivity import counts_per_fg
from utils.numeric_format import as_scalar

QUANTIFICATION = 10 / 3
"""A quantification limit is this many times the detection limit."""


def detection_limits(found, fit, transport_rate, dwell_s=0.0, density=None):
    """Turn the detection limit of an isotope from counts into amounts.

    With a moving window the background is a value per point of the signal;
    its mean is used.

    Args:
        found (dict): What detection found for the isotope: ``LOD_MDL``, the
            counts above the background, or ``threshold`` and ``background``.
        fit (dict): Sensitivity fit in use, see
            :func:`core.calibration.sensitivity.fit_in_use`.
        transport_rate (float): Transport rate, µL/s.
        dwell_s (float): Dwell time in s, 0 when it is not known.
        density (float | None): Density of the particles, g/cm³.

    Returns:
        dict: ``MDL`` and ``MQL`` in fg, ``SDL`` and ``SQL`` in nm (NaN without
        a density), ``background_ppt``, ``background_sd_ppt`` and
        ``background_cps``. Empty when the isotope is not calibrated.
    """
    per_fg = counts_per_fg(fit, transport_rate)
    background = found.get("background", 0)
    net = as_scalar(found.get("LOD_MDL")) or max(
        0.0, float(np.mean(found.get("threshold", 0))) - float(np.mean(background)))
    if not per_fg or not per_fg > 0 or not net > 0:
        return {}
    per_second = dwell_s if dwell_s > 0 else 1
    slope = as_scalar(fit["slope"])
    background_cps = float(np.mean(background)) / per_second
    background_sd_cps = float(np.mean(np.sqrt(background))) / per_second
    mdl = net / per_fg
    mql = mdl * QUANTIFICATION
    density = density if density and density > 0 else math.nan
    return {
        "MDL": mdl,
        "MQL": mql,
        "SDL": sphere_diameter(mdl, density),
        "SQL": sphere_diameter(mql, density),
        "background_ppt": background_cps / slope * 1000,
        "background_sd_ppt": background_sd_cps / slope * 1000,
        "background_cps": background_cps,
    }
