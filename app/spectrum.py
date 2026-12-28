"""The resolved spectrum of a sample, and what it says about an isotope.

The spectrum is read with the sample. A project that was saved without it
gets it from the run folder when the user asks, see :func:`waits`.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from loading.nu_raw_spectrum import peak_check
from loading.spectrum import (
    can_have_spectrum,
    entry_masses,
    entry_single_ion_area,
    entry_window,
    has_axis,
    is_tofwerk_path,
    read_sample_spectrum,
)
from utils import interference_detection

_itk_log = logging.getLogger("IsotopeTrack.app.spectrum")

_NOT_YET = object()
SHOWN_ROWS = ("Share of ", "from ", "Best match")
"""The rows of the interference check that are always shown, by how they start."""


@dataclass(frozen=True)
class Spectrum:
    """The spectrum of a sample.

    Attributes:
        entry (dict): What was read, see :mod:`loading.spectrum`.
        run_info (dict | None): The run's ``run.info``.
        masses (np.ndarray): m/z of each point.
        signal (np.ndarray): Summed signal of each point.
        ion_area (float | None): Signal of a single ion, None when not known.
    """

    entry: dict
    run_info: dict | None
    masses: np.ndarray
    signal: np.ndarray
    ion_area: float | None


@dataclass(frozen=True)
class PeakCheck:
    """What the spectrum of a sample says about an isotope.

    Attributes:
        windows (list[tuple[float, float, str]]): Start and end in m/z of its
            integration ``"window"`` and of each ``"baseline"``.
        rows (list[tuple]): Name, value and alert of each line of the text.
        markers (list[tuple]): m/z, text and kind of each line in the plot.
    """

    windows: list
    rows: list
    markers: list


def folder_of(window, sample):
    """Where a sample was read from.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.

    Returns:
        tuple[str, str, bool]: The path, ``"file"`` or ``"run folder"``, and
        whether it can be reached now.
    """
    path = str(window.sample_to_folder_map.get(sample) or "")
    return path, "file" if is_tofwerk_path(path) else "run folder", bool(path) and Path(path).exists()


def _entry(window, sample):
    """What was read for a sample, None without a spectrum.

    A folder that has none is looked up once. The folder of a sample that
    waits for the user is not touched: it may be on a drive that is gone, and
    reading a whole run takes a while.
    """
    entry = window.sample_raw_spectrum.get(sample)
    if (entry is None and sample not in window._raw_spectrum_on_request
            and sample not in window._raw_spectrum_missing):
        entry = _read(window, sample)
    return entry


def _read(window, sample, read=read_sample_spectrum):
    """Read the spectrum of a sample from its run and keep it.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
        read (callable): Reads the path that it is called with.

    Returns:
        dict | None: The entry, None when the run has no spectrum.
    """
    path, _, found = folder_of(window, sample)
    try:
        entry = read(path)
    except Exception:
        _itk_log.exception("Could not read the spectrum of %s", sample)
        entry = None
    if entry:
        window.sample_raw_spectrum[sample] = entry
    elif found:
        window._raw_spectrum_missing.add(sample)
    return entry


def spectrum_of(window, sample):
    """The spectrum of a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.

    Returns:
        Spectrum | None: None without a spectrum, or while it waits for the user.
    """
    entry = _entry(window, sample) if sample else None
    run_info = window.sample_run_info.get(sample)
    if not has_axis(entry, run_info):
        return None
    return Spectrum(entry, run_info, entry_masses(entry, run_info),
                    np.asarray(entry["spectrum"], dtype=np.float64),
                    entry_single_ion_area(entry, run_info))


def waits(window, sample):
    """Whether the user can have the spectrum of a sample read from its run.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.

    Returns:
        bool: True in a project that was saved without this spectrum.
    """
    return (sample in window._raw_spectrum_on_request
            and not window.sample_raw_spectrum.get(sample)
            and can_have_spectrum(window.sample_to_folder_map.get(sample),
                                  window.sample_run_info.get(sample)))


def load(window, sample, read=read_sample_spectrum):
    """Read the spectrum of a sample that waits for it.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
        read (callable): Reads the path that it is called with.

    Returns:
        bool: Whether it was read. When its run cannot be reached, the sample
        goes on waiting.
    """
    if not folder_of(window, sample)[2]:
        return False
    entry = _read(window, sample, read)
    window._raw_spectrum_on_request.discard(sample)
    window._interference_by_sample.pop(sample, None)
    return bool(entry)


def check_peak(window, sample, spectrum, isotope):
    """Look for the peak of an isotope and for what interferes with it.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        spectrum (Spectrum): Its spectrum.
        isotope (Isotope): The isotope.

    Returns:
        PeakCheck: What was found.
    """
    places = entry_window(spectrum.entry, spectrum.run_info, isotope.mass) or {}
    windows = [(*places[place], kind) for place, kind in (
        ("window", "window"), ("baseline1", "baseline"), ("baseline2", "baseline"))
        if places.get(place)]

    peak = peak_check(spectrum.masses, spectrum.signal, isotope.mass, places.get("window"),
                      single_ion_area=spectrum.ion_area)
    rows = [("Isotope", isotope.superscript, False)]
    if peak is None:
        rows.append(("Peak centre", "no peak in the snapshots", True))
    elif peak["inside"] is not None:
        rows.append(("Peak in window", "yes", False) if peak["inside"]
                    else ("Peak in window", "NO — check the window", True))
    try:
        result = interference_detection.check_isotope(
            isotope.element, isotope.mass, _elements_in(window, sample, spectrum),
            interference_detection.default_elements(),
            raw=(spectrum.masses, spectrum.signal, spectrum.ion_area))
    except Exception:
        _itk_log.exception("Interference check failed")
        return PeakCheck(windows, rows, [])
    rows += [row for row in result["rows"] if row[2] or row[0].startswith(SHOWN_ROWS)]
    if result["verdict"]:
        alerts = {"clean": False, "minor": "warn", "major": True}
        rows.append(("", result["verdict"], alerts.get(result["severity"], "warn")))
    return PeakCheck(windows, rows, result["markers"])


def _elements_in(window, sample, spectrum):
    """The elements of a sample by its spectrum, worked out once.

    When a blank run is loaded, the sample is compared with the blank closest
    in time, see :func:`utils.interference_detection.pick_blank`. They are
    worked out again when another blank is.
    """
    blank = _blank_for(window, sample, spectrum.run_info)
    blank_entry = _entry(window, blank) if blank else None
    compared_with, elements = window._interference_by_sample.get(sample) or (_NOT_YET, None)
    if compared_with is not blank_entry:
        elements = interference_detection.identify_run(
            spectrum.entry, spectrum.run_info, blank_entry=blank_entry,
            blank_run_info=window.sample_run_info.get(blank))
        window._interference_by_sample[sample] = blank_entry, elements
    return elements


def _blank_for(window, sample, run_info):
    """The blank run to compare a sample with, of the same instrument, or None."""
    paths = window.sample_to_folder_map
    tofwerk = is_tofwerk_path(paths.get(sample))
    runs = {name: window.sample_run_info.get(name) or {} for name, path in paths.items()
            if is_tofwerk_path(path) == tofwerk and (tofwerk or window.sample_run_info.get(name))}
    runs[sample] = run_info
    return interference_detection.pick_blank(sample, runs)
