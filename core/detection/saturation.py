"""Detector linear range: per-isotope count limits and the time windows above them.

The detector (ADC) of a ToF under-counts a particle when one point of its
signal is higher than a limit that depends on the isotope. The limit, for a
3 % loss at 8 accumulations per point, follows

    limit = LIMIT_COEFF * m ** LIMIT_MASS_EXP * k

fitted on Vitesse data from Si to Pb. ``k`` corrects for the state of the
instrument on the day: :func:`pair_limit` measures, in a project's large
particles, where the major isotope of an element stops following a minor one,
and the project's ``k`` is the median of measured / equation over those pairs
(1 when none can be measured). For another number of accumulations the limit
is scaled by :func:`accumulation_factor`, because the loss happens in each
extraction. These functions hold no state and use no Qt; :mod:`app.saturation`
applies them to the samples of a project.
"""
from __future__ import annotations

import logging
import math

import numpy as np

_itk_log = logging.getLogger("IsotopeTrack.core.detection.saturation")

LIMIT_COEFF = 204.0
LIMIT_MASS_EXP = 0.37
REF_ACCUMULATIONS = 8
TRANSIENT_FWHM_MS = 0.41
LOSS_LEVEL = 0.97
PAIR_MIN_RATIO = 1.5
PAIR_MIN_REF_COUNTS = 50.0
PAIR_MIN_POINTS = 10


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


def linear_limit(mass, factor=1.0, accumulations=REF_ACCUMULATIONS, period_ns=None):
    """Highest counts per point still in the detector's linear range.

    Args:
        mass (float): Isotope mass.
        factor (float): The project's day correction ``k``.
        accumulations (int | None): Extractions per stored point.
        period_ns (float | None): Time between extractions, in ns.

    Returns:
        float: Limit in counts per point.
    """
    base = LIMIT_COEFF * float(mass) ** LIMIT_MASS_EXP * float(factor or 1.0)
    return base * accumulation_factor(accumulations or REF_ACCUMULATIONS, period_ns)


def clean_isotopes(table):
    """Natural isotopes whose nominal mass no other element shares.

    Args:
        table (dict): ``{symbol: [(nominal mass, exact mass, abundance fraction), ...]}``.

    Returns:
        dict: Same layout, isobaric isotopes and elements with fewer than two
        isotopes left out, each list sorted by decreasing abundance.
    """
    owners = {}
    for symbol, isotopes in (table or {}).items():
        for nominal, _mass, _frac in isotopes:
            owners.setdefault(int(nominal), set()).add(symbol)
    out = {}
    for symbol, isotopes in (table or {}).items():
        keep = [(int(n), float(m), float(f)) for n, m, f in isotopes
                if f > 0 and owners.get(int(n)) == {symbol}]
        if len(keep) >= 2:
            out[symbol] = sorted(keep, key=lambda iso: -iso[2])
    return out


def isotope_pairs(table, elements):
    """Major and reference isotopes that can measure the day correction.

    The major is the element's most abundant clean isotope; each reference
    is another clean isotope at least :data:`PAIR_MIN_RATIO` times less
    abundant, so that it stays in the linear range when the major does not.
    A reference one mass unit above the major is left out: the major's
    hydride ion lands there and does not saturate with it.

    Args:
        table (dict): Natural isotope table, see :func:`clean_isotopes`.
        elements (iterable): Element symbols to use.

    Returns:
        list: ``(symbol, major mass, reference mass, abundance ratio)`` tuples.
    """
    clean = clean_isotopes(table)
    pairs = []
    for symbol in sorted(set(elements)):
        isotopes = clean.get(symbol)
        if not isotopes:
            continue
        n_major, major, f_major = isotopes[0]
        for n_ref, ref, f_ref in isotopes[1:]:
            ratio = f_major / f_ref
            if ratio >= PAIR_MIN_RATIO and n_ref != n_major + 1:
                pairs.append((symbol, major, ref, ratio))
    return pairs


def particle_points(signal, neighbours=1):
    """Indices of the points of a signal clearly above its background.

    Args:
        signal (ndarray): Counts per point.
        neighbours (int): Points added on each side of every selected point.

    Returns:
        tuple[ndarray, float]: Point indices, and the background (median).
    """
    y = np.asarray(signal, dtype=float)
    if y.size == 0:
        return np.zeros(0, dtype=int), 0.0
    bg = float(np.median(y))
    hot = y > bg + max(10.0, 5.0 * math.sqrt(max(bg, 1.0)))
    mask = hot.copy()
    for shift in range(1, neighbours + 1):
        mask[shift:] |= hot[:-shift]
        mask[:-shift] |= hot[shift:]
    return np.flatnonzero(mask), bg


def response_curve(major, reference, low, high=30000.0, n_bins=34, min_points=6):
    """Measured major isotope against the one expected from the reference, binned.

    Args:
        major (ndarray): Background-subtracted counts of the major isotope.
        reference (ndarray): Same points, reference isotope.
        low (float): Lowest expected signal; points from ``low`` to ``4*low``
            set the ratio between the two isotopes.
        high (float): Highest bin edge.
        n_bins (int): Number of logarithmic bin edges.
        min_points (int): Fewest points in a kept bin.

    Returns:
        tuple[ndarray, ndarray]: Median expected signal and summed measured /
        summed expected, per bin; empty when the ratio cannot be set.
    """
    a = np.asarray(major, dtype=float)
    b = np.asarray(reference, dtype=float)
    ok = (a > 0) & (b > 2)
    lin = ok & (a > low) & (a < 4.0 * low)
    if lin.sum() < 10 or b[lin].sum() <= 0:
        return np.zeros(0), np.zeros(0)
    expected = a[lin].sum() / b[lin].sum() * b
    edges = np.geomspace(low, high, n_bins)
    which = np.digitize(expected, edges)
    xs, ys = [], []
    for i in range(1, len(edges)):
        sel = ok & (which == i)
        if sel.sum() < min_points:
            continue
        xs.append(float(np.median(expected[sel])))
        ys.append(float(a[sel].sum() / expected[sel].sum()))
    return np.asarray(xs), np.asarray(ys)


def loss_point(major, reference, low, level=LOSS_LEVEL):
    """Expected signal at which the major isotope has lost ``1 - level`` of its counts.

    The curve of :func:`response_curve` must fall below 85 % of its start;
    its flat part, below 45 % of where that happens, is taken as 1, and the
    crossing of *level* above it is interpolated on a log scale.

    Args:
        major (ndarray): Background-subtracted counts of the major isotope.
        reference (ndarray): Same points, reference isotope.
        low (float): See :func:`response_curve`.
        level (float): Fraction still measured at the limit.

    Returns:
        float | None: Counts per point, or None when the curve does not show it.
    """
    xs, ys = response_curve(major, reference, low)
    if len(xs) < 4:
        return None
    start = float(np.median(ys[:3]))
    below = np.flatnonzero(ys < 0.85 * start)
    if not below.size:
        return None
    x85 = xs[below[0]]
    flat = ys[xs < 0.45 * x85]
    if flat.size < 2:
        return None
    y = ys / float(np.mean(flat))
    for i in range(1, len(xs)):
        if y[i] < level <= y[i - 1] and xs[i] > 0.45 * x85:
            return float(np.exp(np.interp(level, [y[i], y[i - 1]], [np.log(xs[i]), np.log(xs[i - 1])])))
    return None


def pair_limit(major_signal, reference_signal, major_mass, abundance_ratio,
               accumulations=REF_ACCUMULATIONS, period_ns=None):
    """Measured limit of a major isotope against a reference of the same element.

    Args:
        major_signal (ndarray): Counts per point of the major isotope, whole run.
        reference_signal (ndarray): Same run, reference isotope.
        major_mass (float): Mass of the major isotope.
        abundance_ratio (float): Natural major / reference abundance.
        accumulations (int | None): Extractions per stored point.
        period_ns (float | None): Time between extractions, in ns.

    Returns:
        tuple[float, float] | None: ``(measured limit, equation limit at k = 1)``,
        or None when the reference is too weak, too few points come near the
        limit or the loss cannot be seen.
    """
    equation = linear_limit(major_mass, 1.0, accumulations, period_ns)
    if equation / abundance_ratio < PAIR_MIN_REF_COUNTS:
        return None
    a = np.asarray(major_signal, dtype=float)
    b = np.asarray(reference_signal, dtype=float)
    if a.size == 0 or a.size != b.size:
        return None
    idx, bg_a = particle_points(a)
    if idx.size == 0:
        return None
    major = a[idx] - bg_a
    if int((major > 0.5 * equation).sum()) < PAIR_MIN_POINTS:
        return None
    reference = b[idx] - float(np.median(b))
    measured = loss_point(major, reference, max(20.0, 0.05 * equation))
    if measured is None:
        return None
    return measured, equation


def day_factor(pairs):
    """The project's day correction from the measured pairs.

    Args:
        pairs (list): ``(measured limit, equation limit at k = 1)`` tuples.

    Returns:
        float | None: Median of measured / equation, or None without pairs.
    """
    ratios = [m / e for m, e in pairs if e and m and m > 0]
    if not ratios:
        return None
    return float(np.median(ratios))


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
