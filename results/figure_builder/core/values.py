"""Numbers for a chart: typed limits, values that can be drawn, and the edges of bins."""

from __future__ import annotations

import numpy as np


def float_or_none(v):
    """Parse an optional numeric field."""
    try:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def numbers(text) -> list[float]:
    """Parse a comma separated list of numbers, ignoring junk."""
    out = []
    for part in str(text or '').replace(';', ',').split(','):
        v = float_or_none(part)
        if v is not None:
            out.append(v)
    return out


def finite_mask(*arrays, log_flags=()):
    """Mask keeping rows finite in every array (and > 0 where log is set)."""
    mask = np.ones(len(arrays[0]), dtype=bool)
    for i, arr in enumerate(arrays):
        arr = np.asarray(arr, dtype=float)
        mask &= np.isfinite(arr)
        if i < len(log_flags) and log_flags[i]:
            mask &= arr > 0
    return mask


def nonzero_mask(panel, *arrays):
    """Mask hiding particles where a plotted value is exactly zero (not detected)."""
    mask = np.ones(len(arrays[0]), dtype=bool)
    if panel.get('drop_zeros', True):
        for arr in arrays:
            mask &= np.asarray(arr, dtype=float) != 0
    return mask


def bin_edges(values, bins, log):
    """Linear or logarithmic bin edges spanning ``values``."""
    lo, hi = float(np.min(values)), float(np.max(values))
    if hi <= lo:
        hi = lo + (abs(lo) * 0.1 or 1.0)
    if log:
        return np.logspace(np.log10(lo), np.log10(hi), bins + 1)
    return np.linspace(lo, hi, bins + 1)


def trim_bounds(v, pct):
    """``(low, high)`` keeping values between the ``100 − pct`` and ``pct`` percentiles, or None."""
    pct = float_or_none(pct)
    if not pct or pct >= 100 or pct <= 50 or v.size < 5:
        return None
    lo, hi = np.percentile(v, [100 - pct, pct])
    return float(lo), float(hi)


def compact(v) -> str:
    """Short form of a large number: 950, 1.2k, 3.4M, 5.6G."""
    a = abs(float(v))
    for div, suffix in ((1e9, 'G'), (1e6, 'M'), (1e3, 'k')):
        if a >= div:
            return f'{v / div:.2g}{suffix}'
    return f'{v:.3g}'


def edges_by_width(values, width, log):
    """Bin edges ``width`` apart (in decades on a log axis), aligned to round numbers."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v) & ((v > 0) if log else True)]
    width = float_or_none(width)
    if not v.size or not width or width <= 0:
        return None
    t = np.log10(v) if log else v
    lo = np.floor(t.min() / width) * width
    hi = np.ceil(t.max() / width) * width + width
    n = int(round((hi - lo) / width))
    if n < 1 or n > 2000:
        return None
    edges = lo + width * np.arange(n + 1)
    return 10 ** edges if log else edges
