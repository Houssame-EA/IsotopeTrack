"""Calculated limits of the detector for the samples of a window, see :mod:`core.checks.three_isotopes`."""
from __future__ import annotations

import numpy as np

from app.limit_history import NU, TOFWERK, Day
from app.spectrum import is_tofwerk_path
from core.checks.three_isotopes import CENTRES, calculate, part_of
from core.model import Isotope


def instrument_of(window, sample):
    """str: :data:`~app.limit_history.NU` or :data:`~app.limit_history.TOFWERK`."""
    return TOFWERK if is_tofwerk_path(str(window.sample_to_folder_map.get(sample) or "")) else NU


def isotopes_in(window, sample):
    """The isotopes detected in a sample, also those of which all particles were filtered.

    Returns:
        list[str]: By mass.
    """
    names = {*(window.sample_detected_peaks.get(sample) or {}), *(window.saturation_filtered_peaks.get(sample) or {})}
    return sorted(names, key=Isotope.named)


def measured_in(window, sample):
    """The limits that a sample shows by itself.

    Returns:
        dict[str, float]: In counts above the background, for the isotope of
        each element that was looked at.
    """
    known, found = window.saturation_filter.measured, {}
    for name in isotopes_in(window, sample):
        isotope = Isotope.named(name)
        own = known.known(sample, isotope.element)
        if own is not None and abs(own.mass - isotope.mass) < 0.3:
            found[name] = own.net
    return found


def choices(window, sample):
    """The isotopes that can stand for each part of the mass range.

    Returns:
        dict[str, dict[str, float]]: By part, the limit of each; the one that
        is closest to the middle of the part first.
    """
    measured = measured_in(window, sample)
    masses = {name: Isotope.named(name).mass for name in measured}
    return {part: {name: measured[name] for name in sorted(masses, key=lambda name: abs(np.log(masses[name] / centre)))
                   if part_of(masses[name]) == part}
            for part, centre in CENTRES.items()}


def day_of(window, sample):
    """What a sample adds to the history.

    Returns:
        Day | None: None without a dwell time.
    """
    dwell = window.sample_dwell_times.get(sample)
    if not dwell:
        return None
    info = window.sample_run_info.get(sample) or {}
    try:
        accumulations = int(info["NumAccumulations1"] * info["NumAccumulations2"])
    except (KeyError, TypeError):
        accumulations = None
    about = window.sample_analysis_dates.get(sample)
    date = about.get("date") if isinstance(about, dict) else about
    limits = measured_in(window, sample)
    return Day(instrument_of(window, sample), str(date or "")[:10] or "Unknown", float(dwell), accumulations,
               {sample: limits} if limits else {})


def _background(window, sample, name):
    signal = (window.data_by_sample.get(sample) or {}).get(name)
    return 0.0 if signal is None or not len(signal) else float(np.nanmedian(signal[::max(len(signal) // 20_000, 1)]))


def calculate_for(window, sample, chosen, history):
    """The limits of the isotopes of a sample that do not show their own.

    Args:
        window (MainWindow): The window.
        sample (str): The sample.
        chosen (Iterable[str]): Isotopes that stand for a part of the mass range.
        history (app.limit_history.LimitHistory): Earlier days.

    Returns:
        dict[str, Calculated]: In counts above the background; nothing for a
        TOFWERK sample, for which this was not tested.
    """
    here = day_of(window, sample)
    if here is None or here.instrument == TOFWERK:
        return {}
    measured, known = measured_in(window, sample), window.saturation_filter.measured
    chosen = {name: measured[name] for name in chosen if name in measured}
    wanted = [name for name in isotopes_in(window, sample) if known.known(sample, Isotope.named(name).element) is None]
    if not chosen:
        return {}
    return calculate(chosen, [day.limits for day in history.like(here.instrument, here.dwell) if day.key != here.key], wanted)


def as_limits(window, sample, found):
    """Calculated limits as the filter needs them.

    Returns:
        dict[str, float]: In counts per point, with the background.
    """
    return {name: one.limit + _background(window, sample, name) for name, one in found.items()}
