"""Blanker windows and autoblank periods of a Nu Vitesse acquisition.

Qt-free helpers used to tell the user which masses the instrument blanked:

* fixed windows set by the method (``Blanker<N>EdgeTimesNs`` in ``run.info``),
* extra windows closed by autoblanking during the run, with how long each one
  lasted, see :mod:`loading.nu_autoblank`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from loading.nu_autoblank import closed_windows, edges_to_windows, subtract_windows
from loading.tofwerk_tuning import near_notch
from loading.vitesse_loading import collect_nu_autob_data, read_run_info

_log = logging.getLogger("IsotopeTrack.loading.nu_blanking")

MASS_TOL = 0.5


def _in_windows(mass, windows):
    return any(lo <= mass <= hi for lo, hi in windows)


def method_blanking(run_info):
    """Windows blanked by the method, from the run information alone.

    Args:
        run_info (dict | None): Content of ``run.info``.

    Returns:
        dict | None: As :func:`read_nu_blanking`, with ``auto`` None because
        the run information does not hold what was autoblanked. None when it
        does not hold the windows either.
    """
    try:
        seg = run_info["SegmentInfo"][0]
        sc, ec = run_info["BlMassCalStartCoef"], run_info["BlMassCalEndCoef"]
        used = run_info.get("BlankerUsed", 1) or 1
        edges = seg.get(f"Blanker{used}EdgeTimesNs") or seg.get("Blanker1EdgeTimesNs") or []
        return {"fixed": edges_to_windows(edges, sc, ec), "auto": None,
                "total_acquisitions": int(run_info.get("TotalAcquisitions") or 0)}
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return None


def read_nu_blanking(folder):
    """Fixed and autoblank windows of one Nu Vitesse folder.

    Args:
        folder (str | Path): Acquisition folder with ``run.info``.

    Returns:
        dict | None: ``fixed`` (list of windows), ``auto`` (list of
        ``(low, high, n_acquisitions)``) and ``total_acquisitions``; None
        when the folder has no usable ``run.info``.
    """
    root = Path(folder)
    info = read_run_info(root)
    blanking = method_blanking(info)
    if blanking is None:
        return None
    fixed = blanking["fixed"]
    sc, ec = info["BlMassCalStartCoef"], info["BlMassCalEndCoef"]
    acc = int(info.get("NumAccumulations1", 1) or 1) * int(info.get("NumAccumulations2", 1) or 1)

    try:
        with open(root / "autob.index", encoding="utf-8", errors="replace") as fp:
            events = collect_nu_autob_data(root, json.load(fp))
    except (OSError, ValueError, KeyError):
        _log.debug("No autoblank data in %s", root)
        events = []
    cycles = {int(event["cyc_number"][0]) for event in events}
    length = blanking["total_acquisitions"] // max(1, len(cycles))
    auto = [(low, high, closed.end - closed.first)
            for closed in closed_windows(events, acc, sc, ec, dict.fromkeys(cycles, length))
            for low, high in subtract_windows([(closed.low, closed.high)], fixed)]
    return {**blanking, "auto": auto}


def mass_flags(masses, blanking):
    """Blanking state of each mass.

    Args:
        masses (array-like): m/z values.
        blanking (dict | None): Output of :func:`read_nu_blanking`, or of
            :func:`loading.tofwerk_tuning.notch_blanking` for a TOFWERK sample.

    Returns:
        dict: ``{mass: {'blanked': bool, 'autoblank_fraction': float,
        'notched': bool}}``.
    """
    out = {}
    if not blanking:
        return out
    total = blanking.get("total_acquisitions") or 0
    notches = blanking.get("notches") or []
    for m in masses:
        m = float(m)
        n_auto = sum(n for lo, hi, n in blanking.get("auto") or [] if lo <= m <= hi)
        out[m] = {
            "blanked": _in_windows(m, blanking.get("fixed", [])),
            "autoblank_fraction": (n_auto / total) if total else 0.0,
            "notched": near_notch(m, notches),
        }
    return out


def isotope_flag(isotope_mass, flags, tol=MASS_TOL):
    """Blanking state of the measured mass closest to an isotope.

    Args:
        isotope_mass (float): Isotope mass.
        flags (dict): Output of :func:`mass_flags`.
        tol (float): Largest mass difference.

    Returns:
        dict | None: The matching entry, or None when no mass is close.
    """
    best, diff = None, tol
    for m, f in flags.items():
        d = abs(m - isotope_mass)
        if d <= diff:
            best, diff = f, d
    return best


def windows_text(windows, low=1.0, high=300.0):
    """Short text such as ``'m/z 27–33, 36.5–60'`` for windows inside a span.

    Args:
        windows (list[tuple]): Windows; extra tuple items are ignored.
        low (float): Ignore windows that start below this.
        high (float): Ignore windows that end above this.

    Returns:
        str: Text, empty when no window is inside the span.
    """
    parts = [f"{w[0]:.1f}–{w[1]:.1f}" for w in windows if w[0] >= low and w[1] <= high]
    return ("m/z " + ", ".join(parts)) if parts else ""
