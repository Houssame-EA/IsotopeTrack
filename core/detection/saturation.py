"""Detector non-linearity events: peak shape measures and time windows.

An event recorded under non-linear detector response stays wide at the top
instead of narrowing like a normal particle transient. These functions
measure a peak's width (FWHM), apex time and flat-top ratio, find the time
windows of such events across all isotopes of a sample, and split particles
into those outside and inside the windows. They hold no state and use no Qt;
:mod:`app.saturation` applies them to the samples of a project.
"""
from __future__ import annotations

import logging

import numpy as np

_itk_log = logging.getLogger("IsotopeTrack.core.detection.saturation")

TOP_FRAC_MIN = 0.50
TOP_FRAC_MAX = 0.99


def _bounds(particle, n):
    left = max(0, min(int(particle.get('left_idx', 0)), n - 1))
    right = max(left, min(int(particle.get('right_idx', left)), n - 1))
    return left, right


def particle_fwhm_s(particle, time_arr, signal=None):
    """FWHM of a particle event, in seconds.

    The value computed during detection (``'fwhm_s'``) is preferred. If it is
    absent, the FWHM is recomputed from the signal above a local background
    estimate. When neither is possible, 0.0 is returned so that the particle
    is never flagged from an unreliable width estimate.

    Args:
        particle (dict): Particle dictionary.
        time_arr (ndarray): Sample time axis, in seconds.
        signal (ndarray | None): Raw signal for the recomputation.

    Returns:
        float: FWHM in seconds, or 0.0 when it cannot be determined.
    """
    fwhm = particle.get('fwhm_s')
    if fwhm is not None:
        try:
            return float(fwhm)
        except (TypeError, ValueError):
            _itk_log.exception("Handled exception in particle_fwhm_s")
    try:
        n = len(time_arr)
        left, right = _bounds(particle, n)
        if signal is None or right <= left:
            return 0.0
        region = np.asarray(signal[left:right + 1], dtype=float)
        apex = int(np.argmax(region))
        edge = min(3, len(region))
        bkgd = float(np.median(np.concatenate((region[:edge], region[-edge:]))))
        if region[apex] <= bkgd:
            return 0.0
        half = bkgd + 0.5 * (region[apex] - bkgd)
        i = apex
        while i > 0 and region[i - 1] > half:
            i -= 1
        j = apex
        while j < len(region) - 1 and region[j + 1] > half:
            j += 1
        dwell = float(time_arr[1] - time_arr[0]) if n > 1 else 0.0
        return float(time_arr[left + j] - time_arr[left + i]) + dwell
    except Exception:
        _itk_log.exception("Handled exception in particle_fwhm_s")
        return 0.0


def particle_apex_time(particle, time_arr):
    """Apex time of a particle event, in seconds.

    Args:
        particle (dict): Particle dictionary.
        time_arr (ndarray): Sample time axis, in seconds.

    Returns:
        float: Apex time, or 0.0 when it cannot be determined.
    """
    t = particle.get('peak_time')
    if t is not None:
        try:
            return float(t)
        except (TypeError, ValueError):
            _itk_log.exception("Handled exception in particle_apex_time")
    try:
        left, right = _bounds(particle, len(time_arr))
        return float(time_arr[(left + right) // 2])
    except Exception:
        _itk_log.exception("Handled exception in particle_apex_time")
        return 0.0


def clamp_top_frac(top_frac):
    """The top level kept between 50 % and 99 % of the peak maximum.

    Args:
        top_frac (float): Requested level, as a fraction of the maximum.

    Returns:
        float: The level used.
    """
    return min(TOP_FRAC_MAX, max(TOP_FRAC_MIN, float(top_frac)))


def particle_flat_ratio(particle, time_arr, signal, top_frac=0.90):
    """Flat-top index of a peak: its width at *top_frac* of the maximum divided by its FWHM.

    A healthy single-particle transient narrows sharply toward the apex
    (Gaussian reference at the 90 % level: 0.39). A peak recorded under
    non-linear detector response stays wide at the top, pushing the ratio
    toward 1. The top width is measured between the outermost crossings
    within the event, so a mid-peak dip cannot hide the plateau.

    Args:
        particle (dict): Particle dictionary.
        time_arr (ndarray): Sample time axis, in seconds.
        signal (ndarray | None): Raw signal of the isotope.
        top_frac (float): Level of the top width, as a fraction of the
            maximum above background; kept between 0.50 and 0.99.

    Returns:
        float: Width ratio, or 0.0 when it cannot be computed.
    """
    try:
        if signal is None:
            return 0.0
        n = len(time_arr)
        left, right = _bounds(particle, n)
        if right <= left:
            return 0.0
        region = np.asarray(signal[left:right + 1], dtype=float)
        apex_val = float(np.max(region))
        edge = min(3, len(region))
        bkgd = float(np.median(np.concatenate((region[:edge], region[-edge:]))))
        if apex_val <= bkgd:
            return 0.0
        dwell = float(time_arr[1] - time_arr[0]) if n > 1 else 0.0
        lvl = bkgd + clamp_top_frac(top_frac) * (apex_val - bkgd)
        idx = np.where(region >= lvl)[0]
        if len(idx) == 0:
            return 0.0
        w_top = float(time_arr[left + idx[-1]] - time_arr[left + idx[0]]) + dwell
        fwhm = particle_fwhm_s(particle, time_arr, signal)
        return w_top / fwhm if fwhm > 0 else 0.0
    except Exception:
        _itk_log.exception("Handled exception in particle_flat_ratio")
        return 0.0


def merge_time_windows(windows):
    """Merge overlapping time intervals into their sorted union.

    Args:
        windows (list): ``(t0, t1)`` tuples, in seconds.

    Returns:
        list: Sorted, non-overlapping ``(t0, t1)`` tuples.
    """
    if not windows:
        return []
    windows = sorted(windows)
    merged = [list(windows[0])]
    for t0, t1 in windows[1:]:
        if t0 <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], t1)
        else:
            merged.append([t0, t1])
    return [(a, b) for a, b in merged]


def find_saturation_windows(detected, time_arr, signal_for, max_fwhm_s, min_snr,
                            flat_ratio, top_frac):
    """Time windows of the non-linearity events of one sample, on any isotope.

    A peak flags its time window when it is large (SNR at or above
    *min_snr*), wide (FWHM above *max_fwhm_s*) and, when *flat_ratio* is
    above 0 and the signal is available, flat-topped (flat-top ratio at or
    above *flat_ratio*).

    Args:
        detected (dict): ``{(element, mass): [particle, ...]}``.
        time_arr (ndarray): Sample time axis, in seconds.
        signal_for (callable): ``signal_for((element, mass))`` returns the
            isotope's signal, or None; called at most once per isotope.
        max_fwhm_s (float): Widest normal peak, in seconds.
        min_snr (float): Smallest SNR that can be flagged.
        flat_ratio (float): Smallest flat-top ratio flagged; 0 disables it.
        top_frac (float): Level of the top width (see :func:`particle_flat_ratio`).

    Returns:
        list: Merged ``(t0, t1)`` windows, in seconds.
    """
    n = len(time_arr)
    windows = []
    for key, particles in detected.items():
        sig = None
        sig_loaded = False
        for p in particles or []:
            if p is None:
                continue
            snr = p.get('SNR')
            if snr is not None and float(snr) < min_snr:
                continue
            if not sig_loaded:
                sig = signal_for(key)
                sig_loaded = True
            if particle_fwhm_s(p, time_arr, sig) <= max_fwhm_s:
                continue
            if (sig is not None and flat_ratio > 0
                    and particle_flat_ratio(p, time_arr, sig, top_frac) < flat_ratio):
                continue
            left, right = _bounds(p, n)
            windows.append((float(time_arr[left]), float(time_arr[right])))
    return merge_time_windows(windows)


def split_by_windows(particles, windows, time_arr):
    """Split particles into those whose apex is outside or inside the windows.

    Args:
        particles (list): Particle dictionaries; None entries are dropped.
        windows (list): ``(t0, t1)`` windows, in seconds.
        time_arr (ndarray): Sample time axis, in seconds.

    Returns:
        tuple[list, list]: ``(kept, removed)``.
    """
    kept, removed = [], []
    for p in particles:
        if p is None:
            continue
        t_apex = particle_apex_time(p, time_arr)
        if any(t0 <= t_apex <= t1 for t0, t1 in windows):
            removed.append(p)
        else:
            kept.append(p)
    return kept, removed


def split_multi_by_windows(multi_particles, windows):
    """Split multi-element particles into those outside or overlapping the windows.

    Args:
        multi_particles (list): Multi-element particle dictionaries with
            ``start_time`` and ``end_time``.
        windows (list): ``(t0, t1)`` windows, in seconds.

    Returns:
        tuple[list, list]: ``(kept, removed)``.
    """
    kept, removed = [], []
    for mp in multi_particles:
        try:
            s = float(mp.get('start_time', 0.0))
            e = float(mp.get('end_time', s))
        except (TypeError, ValueError):
            _itk_log.exception("Handled exception in split_multi_by_windows")
            s = e = 0.0
        if any(s <= t1 and e >= t0 for t0, t1 in windows):
            removed.append(mp)
        else:
            kept.append(mp)
    return kept, removed
