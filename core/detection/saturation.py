"""Particles that go above the linear range of the detector, and the time that they take.

The detector (ADC) of a ToF under-counts a particle when one point of its
signal is higher than a limit that depends on the isotope and the sample, see
:mod:`core.checks.linear_range`. These functions hold no state and use no Qt;
:mod:`app.saturation` applies them to the samples of a project.
"""
from __future__ import annotations

import logging
from bisect import bisect_right

_itk_log = logging.getLogger("IsotopeTrack.core.detection.saturation")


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

    A point lasts for its whole dwell time, half before and half after its time
    on the axis. Without these halves a particle of a single point took no time.

    Args:
        detected (dict): ``{isotope: [particle, ...]}``.
        time_arr (ndarray): Sample time axis, in seconds.
        limits (dict): ``{isotope: counts per point or None}``.

    Returns:
        list: Merged ``(t0, t1)`` windows, in seconds.
    """
    n = len(time_arr)
    half = float(time_arr[-1] - time_arr[0]) / (n - 1) / 2 if n > 1 else 0.0
    windows = []
    for isotope, particles in detected.items():
        limit = limits.get(isotope)
        if limit is None:
            continue
        for p in particles or []:
            if above_limit(p, limit):
                left, right = _bounds(p, n)
                windows.append((float(time_arr[left]) - half, float(time_arr[right]) + half))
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
    windows = merge_time_windows(windows)
    starts = [start for start, _ in windows]
    kept, removed = [], []
    for p in particles:
        if p is None:
            continue
        t_apex = particle_apex_time(p, time_arr)
        last_before = bisect_right(starts, t_apex) - 1
        inside = last_before >= 0 and t_apex <= windows[last_before][1]
        (removed if inside else kept).append(p)
    return kept, removed
