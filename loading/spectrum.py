"""Resolved spectrum of a sample, whatever instrument wrote it.

A Nu run's spectrum is rebuilt from its ``.raw`` snapshots and needs the
run's ``run.info`` for its mass axis and integration windows. A TOFWERK
file stores the spectrum with its mass axis and the PeakTable windows, so
its entry carries them itself (``masses``, ``windows``, ``single_ion_area``).
These helpers give the Spectrum view one way to read either.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from loading.nu_raw_spectrum import (
    integration_window, integration_windows, read_nu_raw_spectrum, spectrum_masses)


def is_tofwerk_path(path) -> bool:
    """Whether a sample path is a TOFWERK .h5 file."""
    return bool(path) and str(path).lower().endswith(".h5")


def read_sample_spectrum(path):
    """Read the spectrum of a sample from its Nu run folder or TOFWERK file.

    Args:
        path (str | Path | None): Nu run folder or TOFWERK .h5 file.

    Returns:
        dict | None: The spectrum entry, or None without one.
    """
    if not path:
        return None
    if is_tofwerk_path(path):
        from loading.tofwerk_loading import read_tofwerk_spectrum
        return read_tofwerk_spectrum(path)
    if not Path(str(path)).is_dir():
        return None
    return read_nu_raw_spectrum(path)


def can_have_spectrum(path, run_info) -> bool:
    """Whether a sample's data can hold a resolved spectrum (Nu run or TOFWERK file)."""
    return is_tofwerk_path(path) or "MassCalCoefficients" in (run_info or {})


def has_axis(entry, run_info) -> bool:
    """Whether the mass of each point of an entry is known."""
    if not entry or entry.get("spectrum") is None:
        return False
    if entry.get("masses") is not None:
        return len(entry["masses"]) == len(entry["spectrum"])
    return "MassCalCoefficients" in (run_info or {})


def entry_masses(entry, run_info):
    """Return the m/z of every point of an entry.

    Args:
        entry (dict): Spectrum entry.
        run_info (dict | None): Nu run.info, used when the entry has no axis.

    Returns:
        np.ndarray: m/z of each point.
    """
    if entry.get("masses") is not None:
        return np.asarray(entry["masses"], dtype=np.float64)
    return spectrum_masses(run_info, len(entry["spectrum"]))


def entry_single_ion_area(entry, run_info):
    """Return the area of one ion in the entry's units, or None."""
    if entry.get("source") == "tofwerk":
        return entry.get("single_ion_area")
    return (run_info or {}).get("AverageSingleIonArea")


def entry_window(entry, run_info, target_mass):
    """Return the integration window closest to a mass.

    Args:
        entry (dict): Spectrum entry.
        run_info (dict | None): Nu run.info.
        target_mass (float): Isotope mass.

    Returns:
        dict | None: ``window`` as (start, end) in m/z, with ``baseline1``
        and ``baseline2`` for Nu runs; None without windows.
    """
    if entry.get("source") == "tofwerk":
        windows = entry.get("windows") or []
        if not windows:
            return None
        start, end, _mass = min(windows, key=lambda w: abs(w[2] - target_mass))
        return {"window": (start, end)}
    return integration_window(run_info, target_mass)


def entry_windows(entry, run_info):
    """Return one integration window per nominal mass, as (start, end) in m/z.

    A TOFWERK PeakTable can list several peaks at one nominal mass (an
    isotope and a molecular ion, such as 28Si and N2); their windows are
    joined so the signal at that mass is counted once.
    """
    if entry.get("source") == "tofwerk":
        joined = {}
        for start, end, mass in entry.get("windows") or []:
            key = int(round(mass))
            lo, hi = joined.get(key, (start, end))
            joined[key] = (min(lo, start), max(hi, end))
        return [joined[k] for k in sorted(joined)]
    return integration_windows(run_info)
