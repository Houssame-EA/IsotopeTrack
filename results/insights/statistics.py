"""The tests behind the findings: correlation, false discoveries, and values with two peaks."""

from __future__ import annotations

import logging

import numpy as np
from scipy import stats as _stats

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


MIN_CORR_OVERLAP = 25
"""Co-detected particles a pair needs before its correlation is reported."""

FDR_Q = 0.05
"""Target false discovery rate for the pairwise correlation family."""

MIN_BIMODALITY_PARTICLES = 60
"""Particles an element needs before its distribution shape is worth testing."""

BIMODALITY_KDE_SAMPLE = 4000
"""Most values the density curve is fitted to; larger sets are subsampled.

Locating two modes needs a few thousand values at most, and fitting the curve
to every particle of a large run costs seconds for no change in the answer.
The subsample is drawn with a fixed seed, so a scan always gives the same
result.
"""

MIN_MODE_SEPARATION = 0.30
"""Minimum gap between two modes, in log10 units, so about a factor of two."""

MIN_MINOR_MODE_SHARE = 0.10
"""Smallest share of particles the lesser mode must hold to count as real."""

MIN_VALLEY_DEPTH = 0.40
"""How far the dip between two modes must fall below the lower peak."""


def correlate_pair(a: np.ndarray, b: np.ndarray,
                   min_overlap: int = MIN_CORR_OVERLAP) -> dict | None:
    """Correlate two element columns both parametrically and by rank.

    Pearson's r is taken on ``log1p`` values, since concentrations span orders
    of magnitude and are roughly log-normal. Spearman's rho is taken on the raw
    values, needs no distributional assumption, and is the coefficient used for
    ranking because it is far less swayed by a handful of extreme particles.

    Only particles detecting both elements contribute, which makes this a
    statement about the co-detected subset rather than the sample as a whole.
    The overlap count is returned so the caller can say so on the card.

    Args:
        a: Concentration array for the first element.
        b: Concentration array for the second element, aligned to *a*.
        min_overlap: Minimum co-detected particles required to report anything.

    Returns:
        A dict with ``pearson``, ``pearson_p``, ``spearman``, ``spearman_p``
        and ``overlap``, or ``None`` when the overlap is too small or either
        column is constant across it.
    """
    mask = (a > 0) & (b > 0)
    overlap = int(mask.sum())
    if overlap < min_overlap:
        return None

    xa, xb = a[mask], b[mask]
    if xa.std() == 0 or xb.std() == 0:
        return None

    try:
        pear = _stats.pearsonr(np.log1p(xa), np.log1p(xb))
        spear = _stats.spearmanr(xa, xb)
    except Exception:
        _itk_log.exception("[Insights] correlation failed")
        return None

    spearman = float(getattr(spear, "statistic", getattr(spear, "correlation", np.nan)))
    if not np.isfinite(spearman):
        return None

    return {
        "pearson": float(pear[0]),
        "pearson_p": float(pear[1]),
        "spearman": spearman,
        "spearman_p": float(spear[1]),
        "overlap": overlap,
    }


def fmt_q(q: float) -> str:
    """Write a corrected p-value for a card, without printing a bare zero.

    Args:
        q: The adjusted p-value.

    Returns:
        Text such as ``"q = 0.003"`` or ``"q < 1e-300"``.
    """
    if not np.isfinite(q) or q <= 0:
        return "q < 1e-300"
    return f"q = {q:.2g}"


def proportionality(a: np.ndarray, b: np.ndarray) -> float | None:
    """Measure how close two elements are to a fixed ratio.

    Uses the proportionality coefficient of Lovell et al. (2015) on log values
    of particles carrying both elements: one minus the variance of the log
    ratio over the summed variances of the two logs. It is 1 for a perfectly
    fixed ratio and falls towards 0, or below, when the elements merely rise
    together, as any two elements do in particles of varying size.

    Args:
        a: Concentration array for the first element.
        b: Concentration array for the second element, aligned to *a*.

    Returns:
        The coefficient, or ``None`` with fewer than ten co-detections or no
        variation.
    """
    both = (a > 0) & (b > 0)
    if int(both.sum()) < 10:
        return None
    la, lb = np.log10(a[both]), np.log10(b[both])
    denominator = float(la.var() + lb.var())
    if denominator <= 1e-12:
        return None
    return float(1.0 - (la - lb).var() / denominator)


def benjamini_hochberg(pvalues: list[float], q: float = FDR_Q) -> tuple[np.ndarray, np.ndarray]:
    """Control the false discovery rate across a family of tests.

    Testing every element pair means running hundreds of tests at once, where
    a handful will clear any fixed threshold through chance alone. The
    Benjamini-Hochberg procedure raises the bar in proportion to how many tests
    were run, so what survives is worth showing.

    Args:
        pvalues: One raw p-value per test.
        q: Target false discovery rate.

    Returns:
        A ``(significant, adjusted)`` pair of arrays aligned to *pvalues*, where
        *significant* flags the tests that pass and *adjusted* holds the
        corrected p-values suitable for display.
    """
    n = len(pvalues)
    if n == 0:
        return np.zeros(0, dtype=bool), np.zeros(0)

    p = np.asarray(pvalues, dtype=float)
    order = np.argsort(p)
    ranked = p[order]
    ranks = np.arange(1, n + 1)

    adjusted_sorted = np.minimum.accumulate((ranked * n / ranks)[::-1])[::-1]
    adjusted_sorted = np.clip(adjusted_sorted, 0.0, 1.0)

    adjusted = np.empty(n)
    adjusted[order] = adjusted_sorted

    significant = np.zeros(n, dtype=bool)
    passing = np.nonzero(ranked <= q * ranks / n)[0]
    if passing.size:
        significant[order[: passing.max() + 1]] = True

    return significant, adjusted


def _bimodality_coefficient(values: np.ndarray) -> float:
    """Score how two-humped a distribution looks, from skewness and kurtosis.

    Values above about 0.555, the figure for a uniform distribution, suggest
    two populations rather than one. This is only a prefilter: it is cheap
    enough to run on every element, but a heavy tail can push it up on its own,
    so anything it flags is confirmed by :func:`detect_bimodality`.

    The kurtosis term is *excess* kurtosis. Using the raw fourth moment inflates
    the denominator and drives the score below the threshold almost regardless
    of the data, which is a common way to get this formula wrong.

    Args:
        values: Positive measurements for a single element.

    Returns:
        The sample-corrected coefficient, or ``0.0`` when there are too few
        values or no variation at all.
    """
    values = values[values > 0]
    n = len(values)
    if n < 8:
        return 0.0
    std = values.std()
    if std == 0:
        return 0.0

    centred = values - values.mean()
    skew = float(np.mean(centred ** 3)) / (std ** 3 + 1e-30)
    kurtosis = float(np.mean(centred ** 4)) / (std ** 4 + 1e-30) - 3.0
    correction = 3.0 * ((n - 1) ** 2) / ((n - 2) * (n - 3) + 1e-9)
    return (skew ** 2 + 1.0) / (kurtosis + correction)


def detect_bimodality(values: np.ndarray, min_separation: float = MIN_MODE_SEPARATION
                      ) -> dict | None:
    """Look for two separated populations in one element's measurements.

    The test runs on log10 values, because particle measurements span orders of
    magnitude and a split that is obvious on a log axis is invisible on a
    linear one. A kernel density estimate is evaluated across the range, its
    local maxima are found, and the two tallest are kept.

    Three conditions must all hold before this reports a split, which together
    rule out the long right tail that is normal in this data:

    * the modes sit at least :data:`MIN_MODE_SEPARATION` apart in log10,
    * the dip between them falls at least :data:`MIN_VALLEY_DEPTH` below the
      lower of the two peaks,
    * the smaller population holds at least :data:`MIN_MINOR_MODE_SHARE` of the
      particles.

    Args:
        values: Positive measurements for a single element.
        min_separation: Smallest gap between the modes, in log10 units.
            Isotope ratios use a much smaller gap than sizes or masses.

    Returns:
        A dict describing the split, with ``modes`` in the original units,
        ``split`` at the dividing value, ``minor_share``, ``separation``,
        ``valley_depth`` and the prefilter ``bc``. ``None`` when the data is
        too small, too flat, or better described by a single population.
    """
    values = values[values > 0]
    if len(values) < MIN_BIMODALITY_PARTICLES:
        return None

    logged = np.log10(values)
    if logged.std() < 1e-9:
        return None

    bc = _bimodality_coefficient(logged)
    if bc < 0.555:
        return None

    fit_on = logged
    if len(logged) > BIMODALITY_KDE_SAMPLE:
        fit_on = np.random.default_rng(0).choice(logged, BIMODALITY_KDE_SAMPLE, replace=False)
    try:
        density = _stats.gaussian_kde(fit_on)
    except Exception:
        _itk_log.exception("[Insights] KDE failed")
        return None

    grid = np.linspace(logged.min(), logged.max(), 256)
    curve = density(grid)

    peaks = [i for i in range(1, len(curve) - 1)
             if curve[i] > curve[i - 1] and curve[i] >= curve[i + 1]]
    if len(peaks) < 2:
        return None

    peaks.sort(key=lambda i: -curve[i])
    first, second = sorted(peaks[:2])
    lower_peak = min(curve[first], curve[second])
    if lower_peak <= 0:
        return None

    separation = float(grid[second] - grid[first])
    if separation < min_separation:
        return None

    valley_index = first + int(np.argmin(curve[first:second + 1]))
    valley_depth = float(1.0 - curve[valley_index] / lower_peak)
    if valley_depth < MIN_VALLEY_DEPTH:
        return None

    split = float(grid[valley_index])
    below = float(np.mean(logged < split))
    minor_share = min(below, 1.0 - below)
    if minor_share < MIN_MINOR_MODE_SHARE:
        return None

    return {
        "modes": (float(10 ** grid[first]), float(10 ** grid[second])),
        "split": float(10 ** split),
        "minor_share": minor_share,
        "separation": separation,
        "valley_depth": valley_depth,
        "bc": bc,
        "n": int(len(values)),
    }
