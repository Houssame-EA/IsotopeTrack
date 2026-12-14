"""Detector linear range: per-isotope count limits and the time windows above them.

The detector (ADC) of a ToF under-counts a particle when one point of its
signal is higher than a limit that depends on the isotope. The limit was
measured on Vitesse data at 8 accumulations per point (3 % loss) and follows

    limit = LIMIT_COEFF * FWHM(m) * m ** LIMIT_MASS_EXP

with FWHM(m) the width of the isotope's peak in the stored spectrum, in ns.
Without a spectrum the mass-only fit ``MASS_ONLY_COEFF * m ** MASS_ONLY_EXP``
is used. For another number of accumulations the limit is scaled by
:func:`accumulation_factor`: the loss happens in each extraction, which a
test series at 2, 4, 8 and 16 accumulations confirmed (Sn and Si). These functions hold no state and use no Qt;
:mod:`app.saturation` applies them to the samples of a project.
"""
from __future__ import annotations

import logging
import math

import numpy as np

_itk_log = logging.getLogger("IsotopeTrack.core.detection.saturation")

LIMIT_COEFF = 110.0
LIMIT_MASS_EXP = 0.35
MASS_ONLY_COEFF = 61.0
MASS_ONLY_EXP = 0.66
REF_ACCUMULATIONS = 8
TRANSIENT_FWHM_MS = 0.41
PEAK_SEARCH_DA = 0.3
FWHM_RANGE_NS = (0.8, 8.0)


def _bounds(particle, n):
    left = max(0, min(int(particle.get('left_idx', 0)), n - 1))
    right = max(left, min(int(particle.get('right_idx', left)), n - 1))
    return left, right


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


def run_accumulations(run_info):
    """Number of extractions summed into one stored point.

    Args:
        run_info (dict | None): Nu run.info.

    Returns:
        int | None: Accumulations, or None when the run does not say.
    """
    try:
        return int(run_info['NumAccumulations1']) * int(run_info.get('NumAccumulations2', 1) or 1)
    except (KeyError, TypeError, ValueError):
        return None


def run_period_ns(run_info):
    """Time between two extractions, in ns.

    Args:
        run_info (dict | None): Nu run.info.

    Returns:
        float | None: Extraction period, or None when the run does not say.
    """
    try:
        return float(run_info['SegmentInfo'][0]['AcquisitionPeriodNs'])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def peak_fwhm_ns(spectrum, run_info, mass, half_width=PEAK_SEARCH_DA):
    """Width of the peak of a mass in a stored spectrum, in ns of flight time.

    The half-maximum crossings are interpolated between spectrum points and
    the lowest point of the search range is taken as the baseline.

    Args:
        spectrum (ndarray): Summed spectrum, one value per ADC channel.
        run_info (dict): Nu run.info, with ``MassCalCoefficients``,
            ``SampleRateGsSec`` and the segment's trigger delay.
        mass (float): Isotope mass.
        half_width (float): Search range around the mass, in Da.

    Returns:
        float | None: FWHM in ns, or None when no clean peak is found or the
        width is outside :data:`FWHM_RANGE_NS`.
    """
    try:
        a, b = run_info['MassCalCoefficients']
        rate = float(run_info.get('SampleRateGsSec') or 2.0)
        delay = float(run_info['SegmentInfo'][0]['AcquisitionTriggerDelayNs'])
        y = np.asarray(spectrum, dtype=float)
        t = delay + np.arange(y.size) / rate
        lo = (math.sqrt(max(mass - half_width, 0.0)) - a) / b
        hi = (math.sqrt(mass + half_width) - a) / b
        idx = np.nonzero((t >= lo) & (t <= hi))[0]
        if idx.size < 5:
            return None
        p = int(idx[np.argmax(y[idx])])
        base = float(np.min(y[idx]))
        if y[p] <= base:
            return None
        half = base + 0.5 * (y[p] - base)
        i = p
        while i > idx[0] and y[i - 1] > half:
            i -= 1
        j = p
        while j < idx[-1] and y[j + 1] > half:
            j += 1
        if i == idx[0] or j == idx[-1]:
            return None
        t_left = t[i - 1] + (half - y[i - 1]) / (y[i] - y[i - 1]) * (t[i] - t[i - 1])
        t_right = t[j] + (y[j] - half) / (y[j] - y[j + 1]) * (t[j + 1] - t[j])
        width = float(t_right - t_left)
    except Exception:
        _itk_log.exception("Handled exception in peak_fwhm_ns")
        return None
    if not FWHM_RANGE_NS[0] <= width <= FWHM_RANGE_NS[1]:
        return None
    return width


def accumulation_factor(accumulations, period_ns, transient_fwhm_ms=TRANSIENT_FWHM_MS):
    """How much the per-point limit changes from 8 accumulations to *accumulations*.

    The highest point of a Gaussian transient of width sigma, summed over N
    extractions spaced tau apart, holds
    ``S(N) = sigma*sqrt(2*pi)/tau * erf(N*tau / (2*sqrt(2)*sigma))``
    times the brightest extraction. The factor is ``S(N) / S(8)``: about
    N/8 for short points, levelling off when a point is as long as a particle.

    Args:
        accumulations (int): Extractions per stored point.
        period_ns (float): Time between extractions, in ns.
        transient_fwhm_ms (float): Width of a particle transient, in ms.

    Returns:
        float: Factor, 1.0 at 8 accumulations.
    """
    if not accumulations or not period_ns or accumulations == REF_ACCUMULATIONS:
        return 1.0
    sigma = transient_fwhm_ms * 1e6 / (2.0 * math.sqrt(2.0 * math.log(2.0)))

    def s(n):
        return math.erf(n * period_ns / (2.0 * math.sqrt(2.0) * sigma))

    return s(accumulations) / s(REF_ACCUMULATIONS)


def linear_limit(mass, fwhm_ns=None, accumulations=REF_ACCUMULATIONS, period_ns=None):
    """Highest counts per point still in the detector's linear range.

    Args:
        mass (float): Isotope mass.
        fwhm_ns (float | None): Peak width in the spectrum, in ns; the
            mass-only fit is used when None.
        accumulations (int | None): Extractions per stored point.
        period_ns (float | None): Time between extractions, in ns.

    Returns:
        float: Limit in counts per point.
    """
    if fwhm_ns:
        base = LIMIT_COEFF * fwhm_ns * mass ** LIMIT_MASS_EXP
    else:
        base = MASS_ONLY_COEFF * mass ** MASS_ONLY_EXP
    return base * accumulation_factor(accumulations or REF_ACCUMULATIONS, period_ns)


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


def above_limit(particle, limit):
    """Whether the highest point of a particle is above *limit*.

    Args:
        particle (dict | None): Particle dictionary with ``max_height``.
        limit (float | None): Counts per point; None means no limit.

    Returns:
        bool: True when the particle is above the linear range.
    """
    if particle is None or limit is None:
        return False
    try:
        return float(particle.get('max_height', 0.0)) > float(limit)
    except (TypeError, ValueError):
        return False


def find_saturation_windows(detected, time_arr, limits):
    """Time windows of the particles above the linear range, on any isotope.

    Args:
        detected (dict): ``{(element, mass): [particle, ...]}``.
        time_arr (ndarray): Sample time axis, in seconds.
        limits (dict): ``{(element, mass): counts per point or None}``.

    Returns:
        list: Merged ``(t0, t1)`` windows, in seconds.
    """
    n = len(time_arr)
    windows = []
    for key, particles in detected.items():
        limit = limits.get(key)
        if limit is None:
            continue
        for p in particles or []:
            if above_limit(p, limit):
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
