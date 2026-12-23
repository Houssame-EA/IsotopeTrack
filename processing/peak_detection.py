import numpy as np
from PySide6.QtGui import QColor
import concurrent.futures
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import multiprocessing
from PySide6.QtWidgets import QWidget, QLabel, QApplication
from PySide6.QtCore import Qt
import os
from scipy.stats import poisson
from scipy.signal import find_peaks
import logging
_itk_log = logging.getLogger("IsotopeTrack.processing.peak_detection")
from tools.logging_utils import log_context
from processing import detection_registry

os.environ['NUMBA_THREADING_LAYER'] = 'workqueue'

try:
    from numba import jit, config
    config.THREADING_LAYER = 'workqueue'
    NUMBA_AVAILABLE = True
except ImportError:
    _itk_log.debug("Handled exception in <module>")
    NUMBA_AVAILABLE = False
    _itk_log.error("numba not available - install with 'pip install numba'")
    def jit(*args, **kwargs):
        def decorator(func):
            return func
        return decorator
    def prange(x):
        return range(x)

try:
    from scipy.ndimage import uniform_filter1d
    from scipy.interpolate import RegularGridInterpolator
    SCIPY_AVAILABLE = True
except ImportError:
    _itk_log.debug("Handled exception in <module>")
    SCIPY_AVAILABLE = False
    _itk_log.error("scipy not available - using fallback smoothing")

from scipy import stats, special
from numba import jit


# ----------------------------------------------------------------------------------------------------------
# ------------------------------------mathematical utility--------------------------------------------
# ----------------------------------------------------------------------------------------------------------

def erf(x: float | np.ndarray) -> float | np.ndarray:
    """
    Error function using SciPy's optimized implementation.

    Args:
        x (float | np.ndarray): Input value or array

    Returns:
        float | np.ndarray: Error function result
    """
    return special.erf(x)


def erfinv(x: float | np.ndarray) -> float | np.ndarray:
    """
    Inverse error function using SciPy's optimized implementation.

    Args:
        x (float | np.ndarray): Input value or array

    Returns:
        float | np.ndarray: Inverse error function result
    """
    return special.erfinv(x)


def lognormal_cdf(x: np.ndarray, mu: float, sigma: float) -> np.ndarray:
    """
    Optimized log-normal cumulative distribution function.

    Args:
        x (np.ndarray): Input values
        mu (float): Mean of log-normal distribution
        sigma (float): Standard deviation of log-normal distribution

    Returns:
        np.ndarray: CDF values
    """
    return stats.lognorm.cdf(x, s=sigma, scale=np.exp(mu))


def lognormal_quantile(quantile: np.ndarray, mu: float, sigma: float) -> np.ndarray:
    """
    Optimized log-normal quantile function.

    Args:
        quantile (np.ndarray): Quantile values
        mu (float): Mean of log-normal distribution
        sigma (float): Standard deviation of log-normal distribution

    Returns:
        np.ndarray: Quantile results
    """
    return stats.lognorm.ppf(quantile, s=sigma, scale=np.exp(mu))


@jit(nopython=True, cache=True)
def _poisson_pdf_numba(k, lam):
    """
    Numba-optimized Poisson probability mass function for single values.

    Args:
        k (int): Number of events
        lam (float): Lambda parameter

    Returns:
        float: Poisson PMF value
    """
    if k < 0:
        return 0.0
    if k == 0:
        return np.exp(-lam)
    log_pmf = k * np.log(lam) - lam
    for i in range(1, k + 1):
        log_pmf -= np.log(i)
    return np.exp(log_pmf)


def poisson_pdf(k: np.ndarray, lam: float) -> np.ndarray:
    """
    Optimized Poisson probability mass function.

    Args:
        k (np.ndarray): Number of events array
        lam (float): Lambda parameter

    Returns:
        np.ndarray: Poisson PMF values
    """
    k = np.asarray(k, dtype=int)
    assert np.all(k >= 0)
    if k.size < 100:
        return np.array([_poisson_pdf_numba(ki, lam) for ki in k.flat]).reshape(k.shape)
    return stats.poisson.pmf(k, lam)


def zero_trunc_quantile(lam: np.ndarray | float, y: np.ndarray | float) -> np.ndarray | float:
    """
    Calculate zero-truncated Poisson quantile.

    Args:
        lam (np.ndarray | float): Lambda parameter
        y (np.ndarray | float): Quantile values

    Returns:
        np.ndarray | float: Zero-truncated quantile values
    """
    k0 = np.exp(-lam)
    return np.maximum((y - k0) / (1.0 - k0), 0.0)


@jit(nopython=True, cache=True)
def sum_iid_lognormals(n: float, mu: float, sigma: float, method: str = "Fenton-Wilkinson") -> tuple[float, float]:
    """
    Sum of n identical independent log-normal distributions.

    Args:
        n (float): Number of distributions to sum
        mu (float): Mean parameter
        sigma (float): Standard deviation parameter
        method (str): Method to use ("Fenton-Wilkinson" or "Lo")

    Returns:
        tuple[float, float]: Resulting mu and sigma
    """
    if method == "Fenton-Wilkinson":
        sigma2_x = np.log((np.exp(sigma ** 2) - 1.0) / n + 1.0)
        mu_x = np.log(n) + mu + 0.5 * (sigma ** 2 - sigma2_x)
        return mu_x, np.sqrt(sigma2_x)
    else:
        exp_term = np.exp(mu + 0.5 * sigma ** 2)
        Sp = n * exp_term
        sigma2_s = n * sigma ** 2 * exp_term ** 2 / Sp ** 2
        return np.log(Sp) - 0.5 * sigma2_s, np.sqrt(sigma2_s)


@jit(nopython=True, cache=True)
def _standard_quantile_scalar(p):
    """
    Optimized scalar standard normal quantile function.

    Args:
        p (float): Probability value

    Returns:
        float: Standard normal quantile
    """
    if p <= 0:
        return -np.inf
    if p >= 1:
        return np.inf
    if p == 0.5:
        return 0.0
    a = np.array([-3.969683028665376e1, 2.209460984245205e2, -2.759285104469687e2,
                  1.383577518672690e2, -3.066479806614716e1, 2.506628277459239])
    b = np.array([-5.447609879822406e1, 1.615858368580409e2, -1.556989798598866e2,
                  6.680131188771972e1, -1.328068155288572e1, 1.0])
    c = np.array([-7.784894002430293e-3, -3.223964580411365e-1, -2.400758277161838,
                  -2.549732539343734, 4.374664141464968, 2.938163982698783])
    d = np.array([7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996,
                  3.754408661907416, 1.0])
    if p < 0.02425:
        z = np.sqrt(-2.0 * np.log(p))
        num = c[0]
        for i in range(1, 6):
            num = num * z + c[i]
        den = d[0]
        for i in range(1, 5):
            den = den * z + d[i]
        return num / den
    elif p > 0.97575:
        z = np.sqrt(-2.0 * np.log(1.0 - p))
        num = c[0]
        for i in range(1, 6):
            num = num * z + c[i]
        den = d[0]
        for i in range(1, 5):
            den = den * z + d[i]
        return -num / den
    else:
        z = (p - 0.5) ** 2
        num = a[0]
        for i in range(1, 6):
            num = num * z + a[i]
        den = b[0]
        for i in range(1, 6):
            den = den * z + b[i]
        return (p - 0.5) * num / den


def standard_quantile(p: float | np.ndarray) -> float | np.ndarray:
    """
    Optimized standard normal quantile function.

    Args:
        p (float | np.ndarray): Probability value or array

    Returns:
        float | np.ndarray: Standard normal quantile values
    """
    if np.isscalar(p):
        return _standard_quantile_scalar(float(p))
    p = np.asarray(p)
    if p.size < 50:
        return np.array([_standard_quantile_scalar(pi) for pi in p.flat]).reshape(p.shape)
    else:
        return stats.norm.ppf(p)


def compound_poisson_lognormal_quantile_approximation(q: float, lam: float, mu: float, sigma: float) -> float:
    """
    Compound Poisson log-normal quantile approximation.

    Args:
        q (float): Quantile value
        lam (float): Lambda parameter
        mu (float): Mean parameter
        sigma (float): Standard deviation parameter

    Returns:
        float: Approximated quantile
    """
    uk = int(poisson.ppf(1.0 - 1e-12, lam))
    k = np.arange(0, uk + 1, dtype=int)
    pdf = poisson.pmf(k, lam)
    valid = np.isfinite(pdf) & (pdf > 0)
    k, pdf = k[valid], pdf[valid]
    q0 = zero_trunc_quantile(lam, q)
    if q0 <= 0.0:
        return 0.0
    weights = pdf[1:] / pdf[1:].sum()
    k = k[1:]
    mus, sigmas = sum_iid_lognormals(k, np.log(1.0) - 0.5 * sigma ** 2, sigma)
    upper_q = lognormal_quantile(np.array([q0]), mus[-1], sigmas[-1])[0]

    if not np.isfinite(upper_q):
        upper_q = float(np.exp(mus[-1] + 8.0 * sigmas[-1]))
    xs = np.linspace(lam, upper_q, 10000)
    cdf = np.sum([w * lognormal_cdf(xs, m, s) for w, m, s in zip(weights, mus, sigmas)], axis=0)
    hits = np.flatnonzero(cdf > q0)
    if hits.size == 0:         
        return float(upper_q)
    return float(xs[hits[0]])


def compound_poisson_lognormal_quantile_approximation_fast(q: float, lam: float, mu: float, sigma: float) -> float:
    """
    Optimized compound Poisson log-normal quantile approximation.
    2000 linspace points + vectorized matrix multiply for CDF.

    Args:
        q (float): Quantile value
        lam (float): Lambda parameter
        mu (float): Mean parameter
        sigma (float): Standard deviation parameter

    Returns:
        float: Approximated quantile
    """
    uk = int(poisson.ppf(1.0 - 1e-12, lam))
    k = np.arange(0, uk + 1, dtype=int)
    pdf = poisson.pmf(k, lam)
    valid = np.isfinite(pdf) & (pdf > 0)
    k, pdf = k[valid], pdf[valid]
    q0 = zero_trunc_quantile(lam, q)
    if q0 <= 0.0:
        return 0.0
    weights = pdf[1:] / pdf[1:].sum()
    k = k[1:]
    mus, sigmas = sum_iid_lognormals(k, np.log(1.0) - 0.5 * sigma ** 2, sigma)
    upper_q = lognormal_quantile(np.array([q0]), mus[-1], sigmas[-1])[0]
    if not np.isfinite(upper_q):
        upper_q = float(np.exp(mus[-1] + 8.0 * sigmas[-1]))
    xs = np.linspace(lam, upper_q, 2000)
    cdf_matrix = np.column_stack([lognormal_cdf(xs, m, s) for m, s in zip(mus, sigmas)])
    cdf = cdf_matrix @ weights
    hits = np.flatnonzero(cdf > q0)
    if hits.size == 0:          
        return float(upper_q)
    return float(xs[hits[0]])


# ----------------------------------------------------------------------------------------------------------
# ------------------------------------compound poisson lognormal class---------------------------------------
# ----------------------------------------------------------------------------------------------------------

class CompoundPoissonLognormal:
    """
    Compound Poisson-Lognormal distribution using analytical approximation.

    Implements analytical approximation for compound Poisson distributions
    where individual events follow a log-normal distribution using the
    Fenton-Wilkinson approximation for summing log-normal distributions.
    """

    def get_threshold(self, lambda_bkgd, alpha, sigma=0.55):
        """
        Calculate compound Poisson threshold using log-normal approximation.

        Args:
            lambda_bkgd (float): Background signal mean
            alpha (float): Significance level
            sigma (float): Log standard deviation of single-ion signal

        Returns:
            float: Threshold value
        """
        lambda_bkgd = float(lambda_bkgd)
        if lambda_bkgd <= 0:
            return 0.0
        try:
            quantile = 1.0 - alpha
            mu = np.log(1.0) - 0.5 * sigma ** 2
            threshold = compound_poisson_lognormal_quantile_approximation(
                quantile, lambda_bkgd, mu, sigma
            )
            return float(threshold)
        except (ArithmeticError, ValueError) as e:
            _itk_log.exception("Handled exception in get_threshold")
            _itk_log.error(f"Lognormal approximation error: {e}, using simple approximation")
            return lambda_bkgd + 3.0 * np.sqrt(lambda_bkgd)


class CompoundPoissonLognormalOptimized:
    """
    Optimized Compound Poisson-Lognormal with dict cache
    keyed on rounded (lambda, alpha, sigma) + faster quantile approximation.
    """

    def __init__(self):
        self._threshold_cache = {}

    def get_threshold(self, lambda_bkgd, alpha, sigma=0.55):
        """
        Calculate compound Poisson threshold with caching.

        Args:
            lambda_bkgd (float): Background signal mean
            alpha (float): Significance level
            sigma (float): Log standard deviation of single-ion signal

        Returns:
            float: Threshold value
        """
        lambda_bkgd = float(lambda_bkgd)
        if lambda_bkgd <= 0:
            return 0.0
        cache_key = (round(float(lambda_bkgd), 2), alpha, sigma)
        if cache_key in self._threshold_cache:
            return self._threshold_cache[cache_key]
        try:
            quantile = 1.0 - alpha
            mu = np.log(1.0) - 0.5 * sigma ** 2
            threshold = compound_poisson_lognormal_quantile_approximation_fast(
                quantile, lambda_bkgd, mu, sigma
            )
            result = float(threshold)
            self._threshold_cache[cache_key] = result
            return result
        except (ArithmeticError, ValueError) as e:
            _itk_log.exception("Handled exception in get_threshold")
            _itk_log.error(f"Lognormal approximation error: {e}, using simple approximation")
            result = lambda_bkgd + 3.0 * np.sqrt(lambda_bkgd)
            self._threshold_cache[cache_key] = result
            return result

    def clear_cache(self):
        """Clear the threshold cache (e.g. when sigma changes)."""
        self._threshold_cache.clear()


class CompoundPoissonLognormaltable:
    """
    Lookup-table based Compound Poisson-Lognormal threshold.

    Loads a pre-computed .npz table (cpln_quantiles.npz) of zero-truncated CPLN
    quantiles (Lockwood et al., JAAS 2025) and serves thresholds via
    trilinear interpolation in (log-λ, σ, y₀) space.

    Expected .npz keys:
        lambdas   shape (nL,)          background Poisson means
        sigmas    shape (nS,)          single-ion lognormal shape parameters
        ys        shape (nY,)          zero-truncated cumulative probabilities
        quantiles shape (nL, nS, nY)   quantile values, assuming single-ion
                                       lognormal with unit mean (μ = -σ²/2)

    Per the paper (Eqn 1), the desired probability y = 1 - α is first
    converted to its zero-truncated form before lookup:

        y₀ = (y - exp(-λ)) / (1 - exp(-λ))

    Routing:
        λ ≤ 0              → threshold = 0
        0 < λ ≤ table max  → table lookup (with Eqn-1 transform)
        λ > table max      → analytical CPLN (lognormal) fallback
        y₀ ≤ 0             → threshold = 0 (the (1-α) quantile lies
                              inside the zero atom)
        table not loaded   → analytical CPLN (lognormal) fallback

    The unit-mean convention matches CompoundPoissonLognormal and
    CompoundPoissonLognormalOptimized in this module, so callers can mix
    methods without rescaling.
    """

    _lut_cache: dict = {}

    def __init__(self, lut_path: str | None = None):
        self._ready   = False
        self._interp  = None
        self._lam_min = 0.0
        self._lam_max = 0.0
        self._sig_min = 0.0
        self._sig_max = 0.0
        self._y_min   = 0.0
        self._y_max   = 0.0
        self._fallback = CompoundPoissonLognormalOptimized()

        if lut_path is None:
            here     = os.path.dirname(os.path.abspath(__file__))
            lut_path = os.path.join(here, "cpln_quantiles.npz")

        self._lut_path = lut_path
        self._load_table(lut_path)

    def _load_table(self, path: str) -> None:
        """Load and build the RegularGridInterpolator from the .npz file."""
        if path in CompoundPoissonLognormaltable._lut_cache:
            (self._interp,
             self._lam_min, self._lam_max,
             self._sig_min, self._sig_max,
             self._y_min,   self._y_max) = CompoundPoissonLognormaltable._lut_cache[path]
            self._ready = True
            return

        if not os.path.isfile(path):
            _itk_log.warning(f"[CompoundPoissonLognormaltable] Table not found at {path} — "
                  f"using fallback (CompoundPoissonLognormalOptimized).")
            return

        try:
            d         = np.load(path)
            lambdas   = d['lambdas'].astype(np.float64)
            sigmas    = d['sigmas'].astype(np.float64)
            ys        = d['ys'].astype(np.float64)
            quantiles = d['quantiles'].astype(np.float32)

            self._interp = RegularGridInterpolator(
                (np.log(lambdas), sigmas, ys),
                quantiles,
                method='linear',
                bounds_error=False,
                fill_value=None,
            )

            self._lam_min = float(lambdas[0])
            self._lam_max = float(lambdas[-1])
            self._sig_min = float(sigmas[0])
            self._sig_max = float(sigmas[-1])
            self._y_min   = float(ys[0])
            self._y_max   = float(ys[-1])
            self._ready   = True

            CompoundPoissonLognormaltable._lut_cache[path] = (
                self._interp,
                self._lam_min, self._lam_max,
                self._sig_min, self._sig_max,
                self._y_min,   self._y_max,
            )
        except (OSError, ValueError, KeyError, EOFError) as exc:
            _itk_log.exception("Handled exception in _load_table")
            _itk_log.error(f"[CompoundPoissonLognormaltable] Failed to load table: {exc} "
                  f"— using fallback.")

    def get_threshold(self, lambda_bkgd: float, alpha: float, sigma: float = 0.55) -> float:
        """
        Return the CPLN detection threshold.

        Routing:
          λ ≤ 0              → 0
          0 < λ ≤ table max  → table lookup (with Eqn-1 transform)
          λ > table max      → analytical CPLN (lognormal) fallback
          σ outside table    → analytical CPLN (lognormal) fallback, logged once
          table not loaded   → analytical CPLN (lognormal) fallback

        The background is used in double precision. The mean of a float32
        signal is a float32, too coarse for 1 - alpha: thresholds then jumped
        by up to about 1 % between nearly equal backgrounds, and differently
        on each processor.

        Args:
            lambda_bkgd (float): Background Poisson mean (counts / dwell)
            alpha       (float): False-positive rate (significance level)
            sigma       (float): Log-std of single-ion area distribution

        Returns:
            float: Detection threshold (counts, units of single-ion mean)
        """
        lambda_bkgd = float(lambda_bkgd)
        if lambda_bkgd <= 0.0:
            return 0.0

        if not self._ready or lambda_bkgd > self._lam_max:
            return self._fallback.get_threshold(lambda_bkgd, alpha, sigma)

        if not (self._sig_min <= sigma <= self._sig_max):
            self._warn_sigma_out_of_range(sigma)
            return self._fallback.get_threshold(lambda_bkgd, alpha, sigma)

        e_lam = np.exp(-lambda_bkgd)
        denom = 1.0 - e_lam
        if denom <= 0.0:

            y0 = 1.0 - alpha
        else:
            y0 = ((1.0 - alpha) - e_lam) / denom

        if y0 <= 0.0:
            return 0.0

        lam_q = float(np.clip(lambda_bkgd, self._lam_min, self._lam_max))
        sig_q = float(np.clip(sigma,       self._sig_min, self._sig_max))
        y0_q  = float(np.clip(y0,          self._y_min,   self._y_max))

        try:
            result = float(self._interp([[np.log(lam_q), sig_q, y0_q]]).item())
            if np.isnan(result) or result < 0.0:
                return self._fallback.get_threshold(lambda_bkgd, alpha, sigma)
            return result
        except (ValueError, ArithmeticError, IndexError) as exc:
            _itk_log.exception("Handled exception in get_threshold")
            _itk_log.error(f"[CompoundPoissonLognormaltable] interp failed, falling back: {exc}")
            return self._fallback.get_threshold(lambda_bkgd, alpha, sigma)

    _sigma_warned: set = set()

    def _warn_sigma_out_of_range(self, sigma: float) -> None:
        """Log once per sigma value that the table range was exceeded.

        The table only covers sigma between its first and last grid values;
        outside that range the analytical CPLN is used instead of clipping
        sigma, which would silently give the threshold of the range edge.

        Args:
            sigma (float): Requested sigma.
        """
        key = round(float(sigma), 3)
        if key in CompoundPoissonLognormaltable._sigma_warned:
            return
        CompoundPoissonLognormaltable._sigma_warned.add(key)
        _itk_log.warning(
            f"CPLN table covers sigma {self._sig_min:.2f}–{self._sig_max:.2f}; "
            f"sigma = {sigma:.3f} is outside it, so the analytical CPLN is used "
            f"for this threshold. Check the single-ion distribution if this is unexpected.")

    def clear_cache(self) -> None:
        """No-op kept for interface compatibility with other classes."""


MAX_SAMPLE_WORKERS = 8
"""Samples searched for particles at the same time."""

INTEGRATION_METHODS = ["Background", "Threshold", "Midpoint"]

AUTO_WATERSHED = "Auto Watershed (Dev new)"

PEAK_SPLIT_METHODS = [
    "No Splitting",
    "1D Watershed",
    AUTO_WATERSHED,
]

AUTO_Z_LIMIT = 3.0
AUTO_NOISE_FACTOR = 0.75
AUTO_FLICKER = 0.05
_AUTO_SHAPES = (
    dict(tau_rise=159.0, beta_rise=1.0, tau_1=364.0, beta_1=1.0, tau_2=767.0, a=0.839),
    dict(tau_rise=141.0, beta_rise=1.21, tau_1=360.0, beta_1=1.65, tau_2=345.0, a=0.795),
)
_AUTO_WIDTHS = (0.6, 0.8, 1.0, 1.3, 1.7, 2.2, 2.8, 3.5)
_AUTO_CDF = None


def _auto_arrival_cdfs():
    """Fine time grid (µs) and cumulative ion arrival of one particle for each measured shape.

    The shapes were measured on a Nu Vitesse: a long-tailed one (Sn, Bi) and a
    short-tailed one (Al, Ti).

    Returns:
        tuple[ndarray, list[ndarray]]: Time grid and one cumulative distribution
        (with a leading 0) per shape.
    """
    global _AUTO_CDF
    if _AUTO_CDF is None:
        fine = np.arange(-3000.0, 9000.0, 1.0)
        t = np.abs(fine)
        cdfs = []
        for p in _AUTO_SHAPES:
            rise = np.exp(-(t / p["tau_rise"]) ** p["beta_rise"])
            decay = (p["a"] * np.exp(-(t / p["tau_1"]) ** p["beta_1"])
                     + (1.0 - p["a"]) * np.exp(-t / p["tau_2"]))
            cdf = np.cumsum(np.where(fine < 0, rise, decay))
            cdfs.append(np.r_[0.0, cdf / cdf[-1]])
        _AUTO_CDF = (fine, cdfs)
    return _AUTO_CDF


@jit(nopython=True, nogil=True)
def _several_maxima(signal, starts, ends, least):
    """Which events have at least two maxima, so that they might be split.

    Finds the same maxima as ``scipy.signal.find_peaks``: a point, or a flat
    top, higher than both its neighbours and not at the edge of the event.
    Both watershed methods keep an event whole when it has fewer than two.

    Args:
        signal (ndarray): Raw signal.
        starts (ndarray): First index of each event.
        ends (ndarray): Last index of each event, inclusive.
        least (ndarray): Height a maximum needs in each event.

    Returns:
        ndarray: True for each event to pass on to the split method.
    """
    out = np.zeros(len(starts), dtype=np.bool_)
    for k in range(len(starts)):
        last = min(ends[k], len(signal) - 1)
        found = 0
        i = starts[k] + 1
        while i < last:
            if signal[i - 1] < signal[i]:
                ahead = i + 1
                while ahead < last and signal[ahead] == signal[i]:
                    ahead += 1
                if signal[ahead] < signal[i]:
                    if signal[i] >= least[k]:
                        found += 1
                        if found == 2:
                            out[k] = True
                            break
                    i = ahead
            i += 1
    return out


@jit(nopython=True, nogil=True)
def _lowest_threshold(threshold, starts, ends):
    """Lowest value of a changing threshold within each event.

    Args:
        threshold (ndarray): Threshold at each point.
        starts (ndarray): First index of each event.
        ends (ndarray): Last index of each event, inclusive.

    Returns:
        ndarray: One value per event.
    """
    out = np.empty(len(starts))
    for k in range(len(starts)):
        lowest = threshold[starts[k]]
        for i in range(starts[k] + 1, min(ends[k] + 1, len(threshold))):
            if threshold[i] < lowest:
                lowest = threshold[i]
        out[k] = lowest
    return out


def events_to_split(signal, starts, ends, threshold):
    """Events that the watershed methods need to look at.

    The others have fewer than two maxima above the threshold and are always
    kept whole. The split methods compare maxima with the mean threshold of
    the event; its lowest value is used here, slightly reduced for rounding,
    which can only let more events through.

    Args:
        signal (ndarray): Raw signal, as float64.
        starts (Sequence[int]): First index of each event.
        ends (Sequence[int]): Last index of each event, inclusive.
        threshold (float | ndarray): Detection threshold.

    Returns:
        ndarray: True for each event that may be split.
    """
    starts = np.array(starts, dtype=np.int64)
    ends = np.array(ends, dtype=np.int64)
    if np.isscalar(threshold):
        least = np.full(len(starts), float(threshold))
    else:
        least = _lowest_threshold(np.asarray(threshold, dtype=np.float64), starts, ends)
        least = least - 1e-9 * np.abs(least)
    return _several_maxima(signal, starts, ends, least)


@jit(nopython=True, nogil=True)
def _pairwise_sum(values, first, count):
    """Sum of part of an array, added in the same order as ``np.sum``.

    The order decides the last digits of a sum, so this keeps the counts of
    every particle exactly as ``np.sum`` gives them.

    Args:
        values (ndarray): Values to add.
        first (int): Position of the first one.
        count (int): How many to add.

    Returns:
        float: The sum, in the precision of ``values``.
    """
    if count < 8:
        total = values[first]
        for i in range(first + 1, first + count):
            total += values[i]
        return total
    if count <= 128:
        r0, r1, r2, r3 = values[first], values[first + 1], values[first + 2], values[first + 3]
        r4, r5, r6, r7 = values[first + 4], values[first + 5], values[first + 6], values[first + 7]
        whole = count - count % 8
        for i in range(first + 8, first + whole, 8):
            r0 += values[i]
            r1 += values[i + 1]
            r2 += values[i + 2]
            r3 += values[i + 3]
            r4 += values[i + 4]
            r5 += values[i + 5]
            r6 += values[i + 6]
            r7 += values[i + 7]
        total = ((r0 + r1) + (r2 + r3)) + ((r4 + r5) + (r6 + r7))
        for i in range(first + whole, first + count):
            total += values[i]
        return total
    half = count // 2
    half -= half % 8
    return _pairwise_sum(values, first, half) + _pairwise_sum(values, first + half, count - half)


@jit(nopython=True, nogil=True)
def _measure_regions(signal, starts, ends, threshold, level, min_points):
    """Counts and highest point of many regions at once.

    Args:
        signal (ndarray): Raw signal.
        starts (ndarray): First index of each region.
        ends (ndarray): Last index of each region, inclusive.
        threshold (float): Detection threshold, in the precision to compare in.
        level (float): Integration level, in the precision to integrate in.
        min_points (int): Points in a row that must be above the threshold.

    Returns:
        tuple[ndarray, ndarray, ndarray]: Whether each region is a particle,
        its total counts and the index of its highest point.
    """
    n = len(starts)
    valid = np.zeros(n, dtype=np.bool_)
    counts = np.zeros(n)
    top = np.zeros(n, dtype=np.int64)
    longest = 1
    for k in range(n):
        longest = max(longest, ends[k] - starts[k] + 1)
    net = np.zeros(longest, dtype=(signal[:1] - level).dtype)
    for k in range(n):
        a, size = starts[k], ends[k] - starts[k] + 1
        run = best = 0
        peak = a
        for i in range(size):
            value = signal[a + i]
            run = run + 1 if value > threshold else 0
            best = max(best, run)
            if value > signal[peak]:
                peak = a + i
            net[i] = (value - level) * (value > level)
        if best < max(min_points, 1):
            continue
        total = np.float64(_pairwise_sum(net, 0, size))
        if total <= 0:
            continue
        valid[k] = True
        counts[k] = total
        top[k] = peak
    return valid, counts, top


@jit(nopython=True, nogil=True)
def _measure_widths(signal, time, starts, ends, top, background):
    """Full width at half maximum of many regions at once, in seconds.

    The half level is halfway between the background and the highest point.
    Crossings are interpolated in the precision of the signal.

    Args:
        signal (ndarray): Raw signal.
        time (ndarray): Time of each point, as float64.
        starts (ndarray): First index of each region.
        ends (ndarray): Last index of each region, inclusive.
        top (ndarray): Index of the highest point of each region.
        background (float): Background level.

    Returns:
        tuple[ndarray, ndarray]: Widths, and whether each one came from an
        interpolated crossing.
    """
    n = len(starts)
    widths = np.zeros(n)
    interpolated = np.zeros(n, dtype=np.bool_)
    one = signal[:1].copy()
    for k in range(n):
        height = np.float64(signal[top[k]]) - background
        if height <= 0:
            continue
        one[0] = background + 0.5 * height
        half = one[0]
        i = top[k]
        while i > starts[k] and signal[i - 1] > half:
            i -= 1
        j = top[k]
        while j < ends[k] and signal[j + 1] > half:
            j += 1
        left_edge, right_edge = i == starts[k], j == ends[k]
        if left_edge and right_edge:
            width = time[j] - time[i]
        else:
            one[0] = time[i]
            left = one[0]
            if not left_edge:
                one[0] = time[i] - time[i - 1]
                step = one[0]
                one[0] = time[i - 1]
                left = one[0] + (half - signal[i - 1]) / (signal[i] - signal[i - 1]) * step
            one[0] = time[j]
            right = one[0]
            if not right_edge:
                one[0] = time[j + 1] - time[j]
                step = one[0]
                one[0] = time[j]
                right = one[0] + (signal[j] - half) / (signal[j] - signal[j + 1]) * step
            width = np.float64(right - left)
            interpolated[k] = width > 0
        width = max(0.0, width)
        if width == 0.0 and len(time) > 1:
            width = time[1] - time[0]
        widths[k] = width
    return widths, interpolated


def auto_valley_z(peak_left, peak_right, valley, noise_factor=AUTO_NOISE_FACTOR,
                  flicker=AUTO_FLICKER):
    """Size of a valley dip in units of the noise expected there.

    The noise has a counting part, c per count, and a flicker part that grows
    with the signal (about 4-5 % on bright gold particles).

    Args:
        peak_left (float): Left maximum.
        peak_right (float): Right maximum.
        valley (float): Lowest point between them.
        noise_factor (float): Counting variance per count of the detector signal.
        flicker (float): Relative flicker of the signal.

    Returns:
        float: z = (P − V) / sqrt(c · (P + V) + f² · (P² + V²)), P the smaller maximum.
    """
    small = min(peak_left, peak_right)
    var = noise_factor * (small + valley) + flicker * flicker * (small * small + valley * valley)
    return (small - valley) / np.sqrt(max(var, 1e-12))


def share_counts_by_shape(signal, sub_regions, lambda_bkgd, integration_level, dwell_s,
                          noise_factor=AUTO_NOISE_FACTOR, return_curves=False):
    """Share the counts of a split event between its particles with fitted peak shapes.

    One peak shape (tail type, position, size and width) is fitted per particle to
    the whole event. Each dwell's counts above the integration level are then divided between
    the particles in proportion to their fitted shapes, so the event total is kept.

    Args:
        signal (ndarray): Raw signal.
        sub_regions (list[tuple[int, int]]): Split parts, in order.
        lambda_bkgd (float | ndarray): Background level.
        integration_level (float | ndarray): Integration baseline.
        dwell_s (float): Dwell time in seconds.
        noise_factor (float): Variance per count used to weight the fit.
        return_curves (bool): Also return the fitted shapes and the shared counts per dwell.

    Returns:
        list[float] | None: Counts of each part, or None when the fit fails. With
        ``return_curves``: ``(counts, fitted, shared)``, the last two of shape
        (parts, dwells) covering ``sub_regions[0][0]`` to ``sub_regions[-1][1]``.
    """
    k = len(sub_regions)
    if k < 2 or dwell_s <= 0:
        return None
    a, b = int(sub_regions[0][0]), int(sub_regions[-1][1])
    m = b - a + 1
    if m < 3:
        return None
    raw = np.asarray(signal[a:b + 1], dtype=np.float64)
    lam = (np.asarray(lambda_bkgd[a:b + 1], dtype=np.float64)
           if not np.isscalar(lambda_bkgd) else np.full(m, float(lambda_bkgd)))
    lvl = (np.asarray(integration_level[a:b + 1], dtype=np.float64)
           if not np.isscalar(integration_level) else np.full(m, float(integration_level)))
    y = raw - lam
    level = np.maximum(raw, 0.0)
    sw = 1.0 / np.sqrt(noise_factor * (level + lam) + (AUTO_FLICKER * level) ** 2 + 1.0)
    yw = y * sw
    dw = dwell_s * 1e6
    fine, cdfs = _auto_arrival_cdfs()
    edges = np.arange(m + 1) * dw

    widths = np.array(_AUTO_WIDTHS)
    options = []
    for s0, s1 in sub_regions:
        s0, s1 = int(s0) - a, int(s1) - a
        guess = (s0 + int(np.argmax(raw[s0:s1 + 1])) + 0.5) * dw
        pos = np.arange(guess - 2 * dw, guess + 2 * dw + 1e-9, dw / 5.0)
        idx = np.searchsorted(fine, (edges - pos[:, None, None]) / widths[:, None])
        options.append(np.concatenate(
            [(cs[idx[..., 1:]] - cs[idx[..., :-1]]).reshape(-1, m) for cs in cdfs]))

    choice = []
    for i, (s0, s1) in enumerate(sub_regions):
        s0, s1 = int(s0) - a, int(s1) - a
        T = options[i][:, s0:s1 + 1] * sw[s0:s1 + 1]
        num = T @ yw[s0:s1 + 1]
        den = np.einsum("ij,ij->i", T, T) + 1e-12
        choice.append(int(np.argmax(np.where(num > 0, num * num / den, -1.0))))

    W = [opt * sw for opt in options]

    def solve(idx):
        A = np.stack([W[j][idx[j]] for j in range(k)], 1)
        amp, *_ = np.linalg.lstsq(A, yw, rcond=None)
        return amp, float(np.sum((A @ amp - yw) ** 2))

    best_amp, best_sse = solve(choice)
    for _ in range(3):
        changed = False
        for i in range(k):
            others = [j for j in range(k) if j != i]
            B = np.stack([W[j][choice[j]] for j in others], 1)
            Bp = np.linalg.pinv(B)
            y_perp = yw - B @ (Bp @ yw)
            C = W[i]
            C_perp = C - (C @ Bp.T) @ B.T
            cc = np.einsum("ij,ij->i", C_perp, C_perp)
            cy = C_perp @ y_perp
            ok = cc > 1e-12
            amp_c = np.where(ok, cy / np.where(ok, cc, 1.0), 0.0)
            sse = float(y_perp @ y_perp) - np.where(ok, cy * cy / np.where(ok, cc, 1.0), 0.0)
            amp_o = (Bp @ yw)[None, :] - amp_c[:, None] * (C @ Bp.T)
            valid = ok & (amp_c >= 0) & np.all(amp_o >= 0, axis=1)
            if not np.any(valid):
                continue
            o = int(np.argmin(np.where(valid, sse, np.inf)))
            if o != choice[i] and sse[o] < best_sse - 1e-9:
                choice[i] = o
                best_amp, best_sse = solve(choice)
                changed = True
        if not changed:
            break
    if not np.all(best_amp >= 0):
        return None

    curves = np.array([best_amp[i] * options[i][choice[i]] for i in range(k)])
    total = curves.sum(0)
    owner = np.zeros(m, dtype=int)
    for i, (s0, s1) in enumerate(sub_regions):
        owner[int(s0) - a:int(s1) - a + 1] = i
    frac = np.zeros((k, m))
    good = total > 1e-12
    frac[:, good] = curves[:, good] / total[good]
    frac[owner[~good], np.where(~good)[0]] = 1.0
    net = np.where(raw > lvl, raw - lvl, 0.0)
    shared = frac * net
    if return_curves:
        return shared.sum(1).tolist(), curves, shared
    return shared.sum(1).tolist()


# ----------------------------------------------------------------------------------------------------------
# ------------------------------------module-level splitting helpers-----------------------------------------
# ----------------------------------------------------------------------------------------------------------

def _assignments_to_regions(assignments: np.ndarray, n_peaks: int, start_idx: int):
    """
    Convert per-sample peak-index assignments to a list of contiguous
    (global_start, global_end) index pairs — one per peak component.

    Points assigned to the same component are merged into the tightest
    contiguous block that covers all assigned indices. Empty components
    are silently dropped.

    Args:
        assignments (np.ndarray): per-sample peak index (0 … n_peaks-1)
        n_peaks     (int):        total number of components
        start_idx   (int):        global index of region[0]

    Returns:
        list[tuple[int,int]]: sorted list of (global_start, global_end)
    """
    sub_regions = []
    for peak_id in range(n_peaks):
        indices = np.where(assignments == peak_id)[0]
        if len(indices) == 0:
            continue
        sub_regions.append((start_idx + int(indices[0]),
                             start_idx + int(indices[-1])))
    sub_regions.sort(key=lambda r: r[0])
    return [(s, e) for s, e in sub_regions if e >= s]


# ----------------------------------------------------------------------------------------------------------
# ------------------------------------PeakDetection class---------------------------------------------------
# ----------------------------------------------------------------------------------------------------------

class PeakDetection:
    """
    Features:
    - Iterative threshold calculation with Aitken Δ² acceleration
    - Vectorized NumPy operations + Numba JIT
    - Batch threshold processing with caching
    - Rolling-window (dynamic) background
    - Analytical log-normal compound Poisson for ToF data
    - Multiple integration methods (Background, Threshold, Midpoint)
    - Five peak-splitting methods (see PEAK_SPLIT_METHODS)

    Threshold methods:
      "Automatic"                      - Gaussian when the background is above
                                         about 10 counts, CPLN table below (default)
      "Gaussian"                       - Background mean + z standard deviations
      "Compound Poisson LogNormal"     - Analytical CPLN (Fenton-Wilkinson)
      "CPLN table" - Pre-computed lookup table
                                         Falls back to LogNormal for lambda > 300.
      "Manual"                         - User-specified threshold

    Integration methods:
      "Background"  - signal - lambda_bkgd  (full peak region)
      "Threshold"   - signal - threshold    (only above threshold)
      "Midpoint"    - signal - midpoint     (only above midpoint)

    Peak splitting methods:
      "No Splitting"  - baseline, no change
      "1D Watershed"  - valley-depth ratio criterion (default, ratio=0.50)
    """

    def __init__(self):
        """Initialize PeakDetection instance."""
        self.iter_eps = 1e-3
        self.default_max_iters = 4
        self.compound_poisson_lognormal     = CompoundPoissonLognormalOptimized()
        self.compound_poisson_lognormal_lut = CompoundPoissonLognormaltable()
        self.incremental_enabled = True

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------performance-----------------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def optimize_data_types(self, signal):
        """
        Optimize signal data types to reduce memory usage.
        Skips f32 downcast when numba path will immediately cast back to f64.

        Args:
            signal (ndarray): Signal array

        Returns:
            ndarray: Optimized signal array
        """
        if NUMBA_AVAILABLE and len(signal) > 500:
            return signal
        if signal.dtype == np.float64:
            if np.all(np.abs(signal) < 1e6):
                return signal.astype(np.float32)
        return signal

    def prepare_signals_for_processing(self, signals_dict):
        """
        Prepare all signals for processing by optimizing data types.

        Args:
            signals_dict (dict): Dictionary of signals

        Returns:
            dict: Dictionary of optimized signals
        """
        return {key: self.optimize_data_types(sig) for key, sig in signals_dict.items()}

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------numba optimized------------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    @staticmethod
    @jit(nopython=True, nogil=True)
    def _find_particles_numba(raw_signal, threshold, region_level, min_continuous_points, integration_level):
        """
        JIT-compiled particle detection with configurable integration baseline.

        Args:
            raw_signal            (ndarray): Raw signal data
            threshold             (float):   Detection threshold
            region_level          (float):   Level a peak region starts and ends at
            min_continuous_points (int):     Minimum continuous points required
            integration_level     (float):   Baseline for integration

        Returns:
            tuple: Lists of particle starts, ends, heights, and counts
        """
        n = len(raw_signal)
        particles_start = []
        particles_end = []
        particles_height = []
        particles_counts = []

        i = 0
        while i < n:
            if raw_signal[i] > region_level:
                start_idx = i
                while i < n and raw_signal[i] > region_level:
                    i += 1
                end_idx = i - 1

                consecutive_count = 0
                max_consecutive = 0
                for j in range(start_idx, end_idx + 1):
                    if raw_signal[j] > threshold:
                        consecutive_count += 1
                        max_consecutive = max(max_consecutive, consecutive_count)
                    else:
                        consecutive_count = 0

                if max_consecutive >= min_continuous_points:
                    max_height = 0.0
                    total_counts = 0.0
                    for j in range(start_idx, end_idx + 1):
                        max_height = max(max_height, raw_signal[j])
                        if raw_signal[j] > integration_level:
                            total_counts += raw_signal[j] - integration_level

                    if total_counts > 0:
                        particles_start.append(start_idx)
                        particles_end.append(end_idx)
                        particles_height.append(max_height)
                        particles_counts.append(total_counts)
            else:
                i += 1
        return particles_start, particles_end, particles_height, particles_counts

    @staticmethod
    @jit(nopython=True, nogil=True)
    def _find_particles_numba_dynamic(raw_signal, threshold_arr, region_level_arr,
                                      min_continuous_points, integration_level_arr):
        """JIT-compiled particle detection for dynamic array thresholds (window)
        with configurable integration baseline array.

        ``region_level_arr`` is the level a peak region starts and ends at.
        """
        n = len(raw_signal)
        particles_start = []
        particles_end = []
        particles_height = []
        particles_counts = []

        i = 0
        while i < n:
            if raw_signal[i] > region_level_arr[i]:
                start_idx = i
                while i < n and raw_signal[i] > region_level_arr[i]:
                    i += 1
                end_idx = i - 1

                consecutive_count = 0
                max_consecutive = 0
                for j in range(start_idx, end_idx + 1):
                    if raw_signal[j] > threshold_arr[j]:
                        consecutive_count += 1
                        max_consecutive = max(max_consecutive, consecutive_count)
                    else:
                        consecutive_count = 0

                if max_consecutive >= min_continuous_points:
                    max_height = 0.0
                    total_counts = 0.0
                    for j in range(start_idx, end_idx + 1):
                        max_height = max(max_height, raw_signal[j])
                        if raw_signal[j] > integration_level_arr[j]:
                            total_counts += raw_signal[j] - integration_level_arr[j]

                    if total_counts > 0:
                        particles_start.append(start_idx)
                        particles_end.append(end_idx)
                        particles_height.append(max_height)
                        particles_counts.append(total_counts)
            else:
                i += 1
        return particles_start, particles_end, particles_height, particles_counts

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------threshold calculation-------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def calculate_iterative_threshold(self, signal, method, alpha=0.000001, max_iters=4,
                                      manual_threshold=10.0, element_key=None, sigma=0.55,
                                      use_window_size=False, window_size=5000):
        """
        Calculate threshold using iterative background refinement with
        Aitken Δ² acceleration for faster convergence.

        The iterative loop estimates the background (lambda) by excluding
        above-threshold points, then recomputes the threshold from the
        refined background. This is a fixed-point iteration:

            T_{n+1} = f(mean(signal[signal < T_n]))

        Standard iteration converges linearly. Aitken Δ² acceleration
        uses three consecutive iterates (T0, T1, T2) to extrapolate
        directly to the fixed point:

            T_accel = T0 - (T1 - T0)² / (T2 - 2·T1 + T0)

        Args:
            signal            (ndarray): Signal data
            method            (str):     Detection method
            alpha             (float):   Significance level
            max_iters         (int):     Maximum iterations (safety cap)
            manual_threshold  (float):   Manual threshold value
            element_key       (str):     Element identifier
            sigma             (float):   Sigma parameter for compound Poisson
            use_window_size   (bool):    Whether to apply rolling window
            window_size       (int):     Window size for background calculation

        Returns:
            dict: Threshold data including background and convergence info.
            ``history`` lists every step as ``(background, threshold, kind)``,
            kind being ``"step"`` or ``"aitken"``; means are used with a window.
        """
        overall_mean_signal = np.mean(signal)

        if detection_registry.get(method).is_manual:
            threshold = manual_threshold
            if use_window_size:
                lambda_bkgd = self._rolling_background(signal, threshold, window_size)
            else:
                below = signal[signal < threshold]
                lambda_bkgd = np.mean(below) if len(below) > 0 else overall_mean_signal
            return {
                'threshold': threshold,
                'background': lambda_bkgd,
                'LOD_counts': threshold,
                'LOD_MDL': np.maximum(0, threshold - np.mean(lambda_bkgd)
                                      if use_window_size else threshold - lambda_bkgd),
                'iterations': 1,
                'convergence': 'manual',
                'method_used': 'Manual',
                'window_applied': use_window_size,
                'window_size_used': window_size if use_window_size else None,
            }

        requested_method = method
        method = detection_registry.resolve(method, signal)
        uses_spread = detection_registry.get(method).uses_spread

        if use_window_size:
            kernel = np.ones(window_size) / window_size
            lambda_for_threshold = np.convolve(
                np.pad(signal, window_size // 2, mode='reflect'), kernel, mode='valid'
            )[:len(signal)]
            threshold = np.full_like(signal, np.inf)
            prev_threshold = np.full_like(signal, np.inf)
        else:
            lambda_for_threshold = overall_mean_signal
            threshold = np.inf
            prev_threshold = np.inf

        iters = 0
        iter_eps = 1e-3
        thresh_history = []
        history = []
        aitken_applied = False

        while iters < max_iters or iters == 0:
            if iters > 0:
                prev_threshold = threshold
                if use_window_size and not uses_spread:
                    lambda_for_threshold = self._rolling_background(signal, threshold, window_size)
                elif not uses_spread:
                    below = signal[signal < threshold]
                    lambda_for_threshold = np.mean(below) if len(below) > 0 else overall_mean_signal

            if uses_spread:
                lambda_for_threshold, threshold = self._gaussian_threshold(
                    signal, threshold, alpha, use_window_size, window_size)
                thresh_scalar = float(np.mean(threshold))
                max_diff = np.max(np.abs(prev_threshold - threshold)) if iters > 0 else np.inf
            elif use_window_size:
                threshold = self._calculate_array_threshold(lambda_for_threshold, method, alpha, sigma)
                thresh_scalar = float(np.mean(threshold))
                max_diff = np.max(np.abs(prev_threshold - threshold)) if iters > 0 else np.inf
            else:
                threshold = self._calculate_single_threshold(lambda_for_threshold, method, alpha, sigma)
                thresh_scalar = float(threshold)
                max_diff = np.abs(prev_threshold - threshold)

            thresh_history.append(thresh_scalar)
            history.append((float(np.mean(lambda_for_threshold)), thresh_scalar, "step"))
            iters += 1

            if max_diff <= iter_eps:
                break

            if len(thresh_history) >= 3 and not aitken_applied:
                t0, t1, t2 = thresh_history[-3], thresh_history[-2], thresh_history[-1]
                denom = t2 - 2.0 * t1 + t0
                if abs(denom) > 1e-15:
                    t_accel = t0 - (t1 - t0) ** 2 / denom
                    t_min = min(t0, t1, t2)
                    t_max = max(t0, t1, t2)
                    if t_accel > 0 and t_min * 0.8 <= t_accel <= t_max * 1.2:
                        if use_window_size:
                            scale = t_accel / thresh_scalar if thresh_scalar > 0 else 1.0
                            threshold = threshold * scale
                        else:
                            threshold = t_accel
                        aitken_applied = True
                        history.append((float(np.mean(lambda_for_threshold)), float(t_accel), "aitken"))
                        if abs(t_accel - thresh_scalar) <= iter_eps:
                            break

        lambda_bkgd = lambda_for_threshold
        mean_bg = np.mean(lambda_bkgd) if use_window_size else lambda_bkgd
        mean_thresh = np.mean(threshold) if use_window_size else threshold

        convergence_tag = (f'aitken_converged_after_{iters}'
                           if aitken_applied else f'converged_after_{iters}')

        return {
            'threshold': threshold,
            'background': lambda_bkgd,
            'LOD_counts': mean_thresh,
            'LOD_MDL': max(0, mean_thresh - mean_bg),
            'iterations': iters,
            'convergence': convergence_tag,
            'history': history,
            'method_used': method,
            'method_requested': requested_method,
            'window_applied': use_window_size,
            'window_size_used': window_size if use_window_size else None,
        }

    def _gaussian_threshold(self, signal, threshold, alpha, use_window_size, window_size):
        """Return the background and Gaussian threshold from the points below a threshold.

        The threshold is the mean of those points plus z times their standard
        deviation, z being the one-sided normal quantile of ``alpha``. With a
        window, the mean and the standard deviation are taken in a rolling
        window around each point.

        Args:
            signal (ndarray): Signal data.
            threshold (float | ndarray): Current threshold; infinite on the first pass.
            alpha (float): Significance level.
            use_window_size (bool): Whether to use a rolling window.
            window_size (int): Window size in points.

        Returns:
            tuple: ``(background, threshold)``, floats or arrays when windowed.
        """
        z = detection_registry.gaussian_z(alpha)
        valid = signal < threshold
        if not use_window_size:
            below = signal[valid]
            if below.size == 0:
                below = signal
            mean = float(np.mean(below, dtype=np.float64))
            spread = float(np.std(below, dtype=np.float64))
            return mean, mean + z * spread
        values = np.where(valid, signal, 0).astype(np.float64)
        share = uniform_filter1d(valid.astype(np.float64), size=window_size, mode='reflect')
        share = np.maximum(share, 1.0 / window_size)
        mean = uniform_filter1d(values, size=window_size, mode='reflect') / share
        mean_square = uniform_filter1d(values * values, size=window_size, mode='reflect') / share
        spread = np.sqrt(np.maximum(mean_square - mean * mean, 0.0))
        return mean, mean + z * spread

    def _rolling_background(self, signal, threshold, window_size):
        """Calculates a dynamic rolling background excluding peaks above threshold.
        Uses uniform_filter1d — O(n) regardless of window_size.
        """
        valid_mask = signal < threshold
        valid_signal = signal * valid_mask
        mask_float = valid_mask.astype(np.float64)
        mean_signal = uniform_filter1d(valid_signal.astype(np.float64), size=window_size, mode='reflect')
        mean_mask = uniform_filter1d(mask_float, size=window_size, mode='reflect')
        mean_mask = np.maximum(mean_mask, 1.0 / window_size)
        local_bg = mean_signal / mean_mask
        return local_bg[:len(signal)]

    def _calculate_array_threshold(self, lambda_bkgd_array, method, alpha, sigma=0.55):
        """Fast threshold calculation for moving window arrays.
        Adaptive interpolation grid size.
        """
        return detection_registry.get(method).array_threshold(
            self, lambda_bkgd_array, alpha, sigma)

    def _calculate_single_threshold(self, lambda_bkgd, method, alpha, sigma=0.55):
        """
        Calculate threshold for a single background value.
        Dispatches to the appropriate method engine.

        Args:
            lambda_bkgd (float): Background level
            method      (str):   Detection method
            alpha       (float): Significance level
            sigma       (float): Sigma parameter

        Returns:
            float: Calculated threshold
        """
        return detection_registry.get(method).single_threshold(self, lambda_bkgd, alpha, sigma)

    def calculate_thresholds_batch_safe(self, signals_dict, params_dict,
                                        method_groups=None, isotope_mapping=None):
        """
        Safe batch threshold calculation with iterative refinement and window size support.

        Args:
            signals_dict    (dict): Dictionary of signal arrays
            params_dict     (dict): Dictionary of parameter sets
            method_groups   (dict, optional): Grouped methods
            isotope_mapping (dict, optional): Isotope key mapping

        Returns:
            dict: Dictionary of threshold data for all elements
        """
        optimized_signals = self.prepare_signals_for_processing(signals_dict)

        if method_groups is None:
            method_groups = {}
            for element_key, params in params_dict.items():
                method = params['method']
                if method not in method_groups:
                    method_groups[method] = []
                method_groups[method].append(element_key)

        all_threshold_data = {}

        for method, element_keys in method_groups.items():
            for element_key in element_keys:
                params = params_dict[element_key]
                signal = optimized_signals[element_key]

                use_iterative = params.get('iterative', True)
                max_iters = params.get('max_iterations', 4) if use_iterative else 0
                alpha = params.get('alpha', 0.000001)
                if method == 'Automatic' and not params.get('alpha_user_set', False):
                    alpha = detection_registry.automatic_alpha(signal)
                    params['alpha'] = alpha
                manual_threshold = params.get('manual_threshold', 10.0)
                sigma = params.get('sigma', 0.55)
                use_window_size = params.get('use_window_size', False)
                window_size = params.get('window_size', 5000)
                isotope_key = (isotope_mapping.get(element_key, element_key)
                               if isotope_mapping else element_key)

                with log_context(element=element_key, method=method, isotope=isotope_key):
                    try:
                        threshold_data = self.calculate_iterative_threshold(
                            signal=signal,
                            method=method,
                            alpha=alpha,
                            max_iters=max_iters,
                            manual_threshold=manual_threshold,
                            element_key=isotope_key,
                            sigma=sigma,
                            use_window_size=use_window_size,
                            window_size=window_size,
                        )
                        threshold_data['isotope_key'] = isotope_key
                        threshold_data['iterative_used'] = use_iterative
                        all_threshold_data[element_key] = threshold_data

                    except (ArithmeticError, ValueError, KeyError) as e:
                        _itk_log.exception("Handled exception in calculate_thresholds_batch_safe")
                        _itk_log.error(f"Error calculating iterative threshold for {element_key} using {method}: {e}")
                        working_signal = self.apply_window_size(signal, use_window_size, window_size)
                        lambda_bkgd = np.mean(working_signal)
                        threshold = lambda_bkgd + 3.0 * np.sqrt(lambda_bkgd)
                        all_threshold_data[element_key] = {
                            'threshold': threshold,
                            'background': lambda_bkgd,
                            'LOD_counts': threshold,
                            'LOD_MDL': max(0, threshold - lambda_bkgd),
                            'iterations': 0,
                            'convergence': 'fallback_due_to_error',
                            'method_used': method,
                            'isotope_key': isotope_key,
                            'iterative_used': False,
                            'window_applied': use_window_size,
                            'window_size_used': window_size if use_window_size else None,
                        }

        return all_threshold_data

    def calculate_thresholds_batch(self, signals_dict, params_dict, method_groups=None):
        """Wrapper for safe batch threshold processing."""
        return self.calculate_thresholds_batch_safe(signals_dict, params_dict, method_groups)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------integration helpers---------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    @staticmethod
    def _compute_integration_level(lambda_bkgd, threshold, integration_method):
        """
        Compute the integration baseline level based on the chosen method.

        Integration methods:
          "Background" : baseline = lambda_bkgd   (full peak, most inclusive)
          "Threshold"  : baseline = threshold      (most conservative)
          "Midpoint"   : baseline = (lambda_bkgd + threshold) / 2

        Works with both scalar and array inputs.

        Args:
            lambda_bkgd        (float | ndarray): Background level
            threshold          (float | ndarray): Detection threshold
            integration_method (str):             One of INTEGRATION_METHODS

        Returns:
            float | ndarray: Integration baseline level
        """
        if integration_method == "Threshold":
            return threshold
        elif integration_method == "Midpoint":
            return (lambda_bkgd + threshold) / 2.0
        else:
            return lambda_bkgd

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------peak splitting section------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def split_peak_region(self, signal, start_idx, end_idx,
                          lambda_bkgd, threshold,
                          split_method="1D Watershed", sigma=0.55,
                          **kwargs):
        """
        Dispatcher: apply the chosen splitting method to a single peak region
        [start_idx, end_idx] (inclusive) and return a list of
        (sub_start, sub_end) pairs.

        Each sub-region is guaranteed to satisfy  sub_end >= sub_start.
        Falls back to [(start_idx, end_idx)] on any error.

        Args:
            signal            (ndarray):          Full raw signal array
            start_idx         (int):              Left boundary (inclusive)
            end_idx           (int):              Right boundary (inclusive)
            lambda_bkgd       (float | ndarray):  Background level
            threshold         (float | ndarray):  Detection threshold
            split_method      (str):              One of PEAK_SPLIT_METHODS
            sigma             (float):            Log-normal sigma (unused, kept for API compat)

        Returns:
            list[tuple[int,int]]: List of (sub_start, sub_end) pairs
        """
        try:
            if split_method == "No Splitting" or split_method is None:
                return [(start_idx, end_idx)]
            elif split_method == "1D Watershed":
                return self._split_watershed_1d(
                    signal, start_idx, end_idx, lambda_bkgd, threshold,
                    **kwargs)
            elif split_method == AUTO_WATERSHED:
                return self._split_auto_watershed_1d(
                    signal, start_idx, end_idx, lambda_bkgd, threshold)
            else:
                return [(start_idx, end_idx)]
        except (ValueError, IndexError, ArithmeticError) as exc:
            _itk_log.exception("Handled exception in split_peak_region")
            _itk_log.error(f"split_peak_region ({split_method}) error: {exc}")
            return [(start_idx, end_idx)]


    # ── Method 1 — No Splitting ───────────────────────────────────────────────

    @staticmethod
    def _split_no_split(signal, start_idx, end_idx, **kwargs):
        """Baseline: return the region unchanged."""
        return [(start_idx, end_idx)]

    # ── Method 2 — 1D Watershed ──────────────────────────────────────────────

    @staticmethod
    def _split_watershed_1d(signal, start_idx, end_idx,
                            lambda_bkgd, threshold,
                            min_valley_ratio=0.50,
                            min_peak_distance=2,
                            _depth=0,
                            **kwargs):
        """
        1D Watershed peak splitting — operates directly on the raw signal
        with no pre-smoothing.

        Finds local maxima above threshold, then checks each valley between
        consecutive maxima:
          - valley_val / min(peak_left, peak_right) < min_valley_ratio
        If the criterion is met the region is split at the valley minimum.
        Recursion handles nested doublets.

        Args:
            signal            (ndarray): Full raw signal array
            start_idx         (int):     Left boundary (inclusive)
            end_idx           (int):     Right boundary (inclusive)
            lambda_bkgd       (float | ndarray): Background level
            threshold         (float | ndarray): Detection threshold
            min_valley_ratio  (float):   Valley-to-peak ratio below which a
                                         split is triggered (default 0.50)
            min_peak_distance (int):     Minimum samples between two peaks

        Returns:
            list[tuple[int,int]]: (sub_start, sub_end) pairs
        """
        if _depth > 10:
            return [(start_idx, end_idx)]

        raw_region = signal[start_idx:end_idx + 1]
        n = len(raw_region)
        if n < 3:
            return [(start_idx, end_idx)]

        thresh_val = (float(np.mean(threshold[start_idx:end_idx + 1]))
                      if not np.isscalar(threshold) else float(threshold))

        peaks, _ = find_peaks(raw_region, height=thresh_val,
                              distance=max(1, min_peak_distance))

        if len(peaks) <= 1:
            return [(start_idx, end_idx)]

        # ── Find qualifying split valleys ──────────────────────────────────
        split_points = []
        keep = [peaks[0]]
        for i in range(1, len(peaks)):
            li, ri = keep[-1], peaks[i]
            valley_val = float(raw_region[li:ri + 1].min())
            left_peak  = float(raw_region[li])
            right_peak = float(raw_region[ri])
            min_peak   = min(left_peak, right_peak)

            ratio = valley_val / min_peak if min_peak > 0 else 0.0
            if ratio < min_valley_ratio:
                valley_local = int(np.argmin(raw_region[li:ri + 1]))
                split_points.append(li + valley_local)
                keep.append(peaks[i])
            else:
                if right_peak > left_peak:
                    keep[-1] = peaks[i]

        if not split_points:
            return [(start_idx, end_idx)]

        # ── Build sub-regions and recurse ──────────────────────────────────
        sub_regions = []
        prev = start_idx
        for sp in split_points:
            g = start_idx + sp
            sub_regions.append((prev, g))
            prev = g + 1
        sub_regions.append((prev, end_idx))
        sub_regions = [(s, e) for s, e in sub_regions if e >= s]

        result = []
        for s, e in sub_regions:
            result.extend(
                PeakDetection._split_watershed_1d(
                    signal, s, e, lambda_bkgd, threshold,
                    min_valley_ratio, min_peak_distance,
                    _depth=_depth + 1,
                )
            )
        return result if result else [(start_idx, end_idx)]


    @staticmethod
    def _split_auto_watershed_1d(signal, start_idx, end_idx, lambda_bkgd, threshold,
                                 z_limit=AUTO_Z_LIMIT, noise_factor=AUTO_NOISE_FACTOR,
                                 min_peak_distance=2, _depth=0):
        """
        1D watershed with a noise test instead of a fixed valley ratio.

        A valley between two maxima splits the region when the dip is larger
        than ``z_limit`` times the counting noise expected there (see
        :func:`auto_valley_z`). Recursion handles three or more particles.

        Args:
            signal            (ndarray):         Full raw signal array
            start_idx         (int):             Left boundary (inclusive)
            end_idx           (int):             Right boundary (inclusive)
            lambda_bkgd       (float | ndarray): Background level
            threshold         (float | ndarray): Detection threshold
            z_limit           (float):           Dip size, in noise units, needed to split
            noise_factor      (float):           Variance per count of the signal
            min_peak_distance (int):             Minimum samples between two peaks

        Returns:
            list[tuple[int,int]]: (sub_start, sub_end) pairs
        """
        if _depth > 10:
            return [(start_idx, end_idx)]
        raw_region = signal[start_idx:end_idx + 1]
        if len(raw_region) < 3:
            return [(start_idx, end_idx)]
        thresh_val = (float(np.mean(threshold[start_idx:end_idx + 1]))
                      if not np.isscalar(threshold) else float(threshold))
        peaks, _ = find_peaks(raw_region, height=thresh_val,
                              distance=max(1, min_peak_distance))
        if len(peaks) <= 1:
            return [(start_idx, end_idx)]
        split_points = []
        keep = [peaks[0]]
        for i in range(1, len(peaks)):
            li, ri = keep[-1], peaks[i]
            valley_val = float(raw_region[li:ri + 1].min())
            left_peak = float(raw_region[li])
            right_peak = float(raw_region[ri])
            if auto_valley_z(left_peak, right_peak, valley_val, noise_factor) > z_limit:
                split_points.append(li + int(np.argmin(raw_region[li:ri + 1])))
                keep.append(peaks[i])
            elif right_peak > left_peak:
                keep[-1] = peaks[i]
        if not split_points:
            return [(start_idx, end_idx)]
        sub_regions = []
        prev = start_idx
        for sp in split_points:
            g = start_idx + sp
            sub_regions.append((prev, g))
            prev = g + 1
        sub_regions.append((prev, end_idx))
        result = []
        for s, e in sub_regions:
            if e >= s:
                result.extend(PeakDetection._split_auto_watershed_1d(
                    signal, s, e, lambda_bkgd, threshold, z_limit, noise_factor,
                    min_peak_distance, _depth=_depth + 1))
        return result if result else [(start_idx, end_idx)]

    @staticmethod
    def _apply_shared_counts(time, signal, sub_regions, parts, lambda_bkgd, integration_level):
        """Replace the cut totals of split particles with counts shared by fitted shapes.

        Args:
            time (ndarray): Time array.
            signal (ndarray): Raw signal.
            sub_regions (list[tuple[int, int]]): Split parts.
            parts (list[dict | None]): Particle of each part, or None if it was rejected.
            lambda_bkgd (float | ndarray): Background level.
            integration_level (float | ndarray): Integration baseline.
        """
        if len(sub_regions) < 2 or len(time) < 2:
            return
        try:
            shares = share_counts_by_shape(signal, sub_regions, lambda_bkgd, integration_level,
                                           float(time[1] - time[0]))
        except (ValueError, IndexError, ArithmeticError, np.linalg.LinAlgError):
            _itk_log.exception("Handled exception in _apply_shared_counts")
            return
        if shares is None:
            return
        for p, share in zip(parts, shares):
            if p is not None and share > 0:
                p['cut_counts'] = p['total_counts']
                p['total_counts'] = float(share)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------particle metrics helper-----------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    @staticmethod
    def _particle_from_region(time, signal, start_idx, end_idx,
                               lambda_bkgd, threshold, integration_level,
                               min_continuous_points, integration_method):
        """
        Extract particle metrics from a single [start_idx, end_idx] sub-region.

        Returns a particle dict, or None if:
          • the region does not contain enough consecutive above-threshold points
          • integrated counts are non-positive

        Args:
            time                  (ndarray):         Time array
            signal                (ndarray):         Raw signal
            start_idx             (int):             Sub-region left boundary
            end_idx               (int):             Sub-region right boundary
            lambda_bkgd           (float|ndarray):   Background level
            threshold             (float|ndarray):   Detection threshold
            integration_level     (float|ndarray):   Integration baseline
            min_continuous_points (int):             Minimum consecutive points
            integration_method    (str):             Integration method label

        Returns:
            dict | None: Particle dict or None
        """
        raw_region = signal[start_idx:end_idx + 1]

        local_thresh = (threshold[start_idx:end_idx + 1]
                        if not np.isscalar(threshold) else threshold)
        local_intlvl = (integration_level[start_idx:end_idx + 1]
                        if not np.isscalar(integration_level) else integration_level)

        above_thresh = raw_region > (local_thresh
                                     if np.isscalar(local_thresh)
                                     else np.asarray(local_thresh))
        if min_continuous_points > 1:
            kernel = np.ones(min_continuous_points)
            conv = np.convolve(above_thresh.astype(int), kernel, mode='valid')
            if len(conv) == 0 or int(np.max(conv)) < min_continuous_points:
                return None
        elif not np.any(above_thresh):
            return None

        above_intlvl = raw_region > (local_intlvl
                                      if np.isscalar(local_intlvl)
                                      else np.asarray(local_intlvl))
        total_counts = float(np.sum((raw_region - local_intlvl) * above_intlvl))
        if total_counts <= 0:
            return None

        peak_local_idx = int(np.argmax(raw_region))
        peak_global_idx = start_idx + peak_local_idx
        max_height = float(raw_region[peak_local_idx])

        peak_thresh = (float(threshold[peak_global_idx])
                       if not np.isscalar(threshold) else float(threshold))
        snr = max_height / peak_thresh if peak_thresh > 0 else 0.0

        # --- FWHM (above local background, interpolated crossings) ----
        bkgd_at_peak = (float(lambda_bkgd[peak_global_idx])
                        if not np.isscalar(lambda_bkgd) else float(lambda_bkgd))
        fwhm_s = 0.0
        height_above_bkgd = max_height - bkgd_at_peak
        if height_above_bkgd > 0:
            half_level = bkgd_at_peak + 0.5 * height_above_bkgd
            n_pts = len(raw_region)
            # left half-max crossing (interpolated)
            i = peak_local_idx
            while i > 0 and raw_region[i - 1] > half_level:
                i -= 1
            if i == 0:
                t_left = float(time[start_idx])
            else:
                y0, y1 = raw_region[i - 1], raw_region[i]
                frac = (half_level - y0) / (y1 - y0) if y1 != y0 else 0.0
                t0 = float(time[start_idx + i - 1])
                t1 = float(time[start_idx + i])
                t_left = t0 + frac * (t1 - t0)
            # right half-max crossing (interpolated)
            j = peak_local_idx
            while j < n_pts - 1 and raw_region[j + 1] > half_level:
                j += 1
            if j == n_pts - 1:
                t_right = float(time[start_idx + j])
            else:
                y0, y1 = raw_region[j], raw_region[j + 1]
                frac = (y0 - half_level) / (y0 - y1) if y0 != y1 else 0.0
                t0 = float(time[start_idx + j])
                t1 = float(time[start_idx + j + 1])
                t_right = t0 + frac * (t1 - t0)
            fwhm_s = max(0.0, t_right - t_left)
            if fwhm_s == 0.0 and len(time) > 1:
                # single-point peak: assign one dwell period
                fwhm_s = float(time[1] - time[0])

        return {
            'peak_time': time[peak_global_idx],
            'max_height': max_height,
            'total_counts': total_counts,
            'SNR': snr,
            'left_idx': start_idx,
            'right_idx': end_idx,
            'peak_valid': snr >= 3,
            'integration_method': integration_method,
            'fwhm_s': fwhm_s,
        }

    def _particles_from_regions(self, time, signal, regions, lambda_bkgd, threshold,
                                integration_level, min_continuous_points, integration_method):
        """Particles of many regions, equal to :meth:`_particle_from_region` for each.

        With one background and threshold for the whole signal all regions are
        measured together in compiled code. Levels that change along the
        signal are still measured region by region.

        Args:
            time (ndarray): Time array.
            signal (ndarray): Raw signal.
            regions (list[tuple[int, int]]): First and last index of each region.
            lambda_bkgd (float | ndarray): Background level.
            threshold (float | ndarray): Detection threshold.
            integration_level (float | ndarray): Integration baseline.
            min_continuous_points (int): Minimum consecutive points.
            integration_method (str): Integration method label.

        Returns:
            list[dict | None]: One particle per region, None where the region
            is not a particle.
        """
        levels = (lambda_bkgd, threshold, integration_level)
        if (not all(np.isscalar(v) for v in levels) or not regions
                or signal.dtype not in (np.float32, np.float64)):
            return [self._particle_from_region(
                time, signal, start, end, lambda_bkgd, threshold, integration_level,
                min_continuous_points, integration_method) for start, end in regions]

        def as_compared(value):
            """The level in the precision numpy uses for it next to the signal."""
            return np.result_type(signal, value).type(value)

        bounds = np.array(regions, dtype=np.int64)
        starts, ends = bounds[:, 0].copy(), bounds[:, 1].copy()
        valid, counts, top = _measure_regions(
            signal, starts, ends, as_compared(threshold), as_compared(integration_level),
            int(min_continuous_points))
        kept = np.flatnonzero(valid)
        widths, interpolated = _measure_widths(
            signal, np.asarray(time, dtype=np.float64), starts[kept], ends[kept], top[kept],
            float(lambda_bkgd))

        particles = [None] * len(regions)
        height_needed = float(threshold)
        precision = signal.dtype.type
        for k, total, height, moment, width, exact in zip(
                kept.tolist(), counts[kept].tolist(), signal[top[kept]].tolist(),
                time[top[kept]], widths.tolist(), interpolated.tolist()):
            snr = height / height_needed if height_needed > 0 else 0.0
            start, end = regions[k]
            particles[k] = {
                'peak_time': moment,
                'max_height': height,
                'total_counts': total,
                'SNR': snr,
                'left_idx': start,
                'right_idx': end,
                'peak_valid': snr >= 3,
                'integration_method': integration_method,
                'fwhm_s': precision(width) if exact else width,
            }
        return particles

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------core detection-------------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def find_particles_safe(self, time, raw_signal, lambda_bkgd, threshold,
                            min_width=3, min_continuous_points=1,
                            integration_method="Background",
                            split_method="1D Watershed",
                            sigma=0.55,
                            min_valley_ratio=0.50,
                            share_split_counts=True):
        """
        Threading-safe particle detection with configurable integration method
        and peak splitting.

        A particle region starts and ends where the signal crosses the
        integration level of the chosen method: the background, the threshold
        or their midpoint. A region must hold enough points above the
        threshold to be a particle.

        Args:
            time                  (ndarray):        Time array
            raw_signal            (ndarray):        Raw signal
            lambda_bkgd   (float|ndarray):          Background level
            threshold     (float|ndarray):          Detection threshold
            min_width             (int):            Minimum particle width (samples)
            min_continuous_points (int):            Minimum consecutive above-threshold points
            integration_method    (str):            "Background", "Threshold", or "Midpoint"
            split_method          (str):            One of PEAK_SPLIT_METHODS
            sigma                 (float):          Log-normal sigma (unused, kept for API compat)
            share_split_counts    (bool):           Give each split particle the counts hidden
                                                    under its neighbour (fitted peak shapes)

        Returns:
            list[dict]: Detected particle dictionaries
        """
        signal = self.optimize_data_types(raw_signal)
        integration_level = self._compute_integration_level(
            lambda_bkgd, threshold, integration_method
        )

        if NUMBA_AVAILABLE and len(signal) > 500:
            signal_f64 = signal.astype(np.float64)

            if np.isscalar(threshold):
                starts, ends, heights, counts = self._find_particles_numba(
                    signal_f64,
                    float(threshold),
                    float(integration_level),
                    min_continuous_points,
                    float(integration_level),
                )
            else:
                integration_level_arr = np.asarray(integration_level, dtype=np.float64)
                starts, ends, heights, counts = self._find_particles_numba_dynamic(
                    signal_f64,
                    threshold.astype(np.float64),
                    integration_level_arr,
                    min_continuous_points,
                    integration_level_arr,
                )

            may_split = events_to_split(signal_f64, starts, ends, threshold)

            regions = []
            split_events = []
            for s_idx, e_idx, look in zip(starts, ends, may_split.tolist()):
                if look:
                    parts = self.split_peak_region(
                        signal_f64, s_idx, e_idx,
                        lambda_bkgd, threshold,
                        split_method=split_method, sigma=sigma,
                        min_valley_ratio=min_valley_ratio,
                    )
                    if len(parts) > 1:
                        split_events.append((len(regions), parts))
                    regions.extend(parts)
                else:
                    regions.append((s_idx, e_idx))

            particles = self._particles_from_regions(
                time, signal, regions, lambda_bkgd, threshold, integration_level,
                min_continuous_points, integration_method)
            if share_split_counts:
                for first, parts in split_events:
                    self._apply_shared_counts(time, signal_f64, parts,
                                              particles[first:first + len(parts)],
                                              lambda_bkgd, integration_level)
            return [p for p in particles if p is not None]

        return self.find_particles_vectorized(
            time, signal,
            lambda_bkgd, threshold,
            min_width, min_continuous_points,
            integration_method,
            split_method=split_method,
            sigma=sigma,
            min_valley_ratio=min_valley_ratio,
            share_split_counts=share_split_counts,
        )

    def find_particles_vectorized(self, time, raw_signal, lambda_bkgd, threshold,
                                  min_width=3, min_continuous_points=1,
                                  integration_method="Background",
                                  split_method="1D Watershed",
                                  sigma=0.55,
                                  min_valley_ratio=0.50,
                                  share_split_counts=True):
        """
        Vectorized particle detection using NumPy with configurable integration
        and peak splitting.

        Args:
            (same as find_particles_safe)

        Returns:
            list[dict]: Detected particle dictionaries
        """
        integration_level = self._compute_integration_level(
            lambda_bkgd, threshold, integration_method
        )

        above_level = raw_signal > (integration_level
                                    if np.isscalar(integration_level)
                                    else np.asarray(integration_level))
        padded = np.concatenate(([False], above_level, [False]))
        changes = np.diff(padded.astype(int))
        starts_arr = np.where(changes == 1)[0]
        ends_arr = np.where(changes == -1)[0]

        if len(starts_arr) == 0 or len(ends_arr) == 0:
            return []

        min_len = min(len(starts_arr), len(ends_arr))
        starts_arr = starts_arr[:min_len]
        ends_arr = ends_arr[:min_len]

        particles = []

        for raw_start, raw_end in zip(starts_arr, ends_arr):
            raw_end = min(raw_end, len(raw_signal) - 1)
            if raw_end <= raw_start:
                continue

            raw_region = raw_signal[raw_start:raw_end + 1]
            local_thresh = (threshold[raw_start:raw_end + 1]
                            if not np.isscalar(threshold) else threshold)
            above_threshold = raw_region > (local_thresh
                                             if np.isscalar(local_thresh)
                                             else np.asarray(local_thresh))

            if min_continuous_points > 1:
                kernel = np.ones(min_continuous_points)
                conv = np.convolve(above_threshold.astype(int), kernel, mode='valid')
                if len(conv) == 0 or int(np.max(conv)) < min_continuous_points:
                    continue
            elif not np.any(above_threshold):
                continue

            sub_regions = self.split_peak_region(
                raw_signal, raw_start, raw_end,
                lambda_bkgd, threshold,
                split_method=split_method, sigma=sigma,
                min_valley_ratio=min_valley_ratio,
            )

            kept_regions, parts = [], []
            for (ss, se) in sub_regions:
                se = min(se, len(raw_signal) - 1)
                if se <= ss:
                    continue
                kept_regions.append((ss, se))
                parts.append(self._particle_from_region(
                    time, raw_signal, ss, se,
                    lambda_bkgd, threshold, integration_level,
                    min_continuous_points, integration_method,
                ))
            if share_split_counts:
                self._apply_shared_counts(time, raw_signal, kept_regions, parts,
                                          lambda_bkgd, integration_level)
            particles.extend(p for p in parts if p is not None)

        return particles

    def find_particles(self, time, raw_signal, lambda_bkgd, threshold,
                       min_width=3, min_continuous_points=1,
                       integration_method="Background",
                       split_method="1D Watershed",
                       sigma=0.55,
                       min_valley_ratio=0.50,
                       share_split_counts=True):
        """Wrapper for safe particle detection."""
        return self.find_particles_safe(
            time, raw_signal, lambda_bkgd, threshold,
            min_width, min_continuous_points,
            integration_method,
            split_method=split_method,
            sigma=sigma,
            min_valley_ratio=min_valley_ratio,
            share_split_counts=share_split_counts,
        )

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------processing------------------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def process_single_sample_safe(self, main_window, sample_name):
        """Threading-safe sample processing with iterative calculation."""
        try:
            local_data = main_window.data_by_sample[sample_name]
            local_time = main_window.time_array_by_sample[sample_name]
            sample_params = main_window.sample_parameters.get(sample_name, {})

            signals_for_batch = {}
            params_for_batch = {}
            isotope_mapping = {}
            valid_elements = []

            for element, isotopes in main_window.selected_isotopes.items():
                for isotope in isotopes:
                    element_key = f"{element}-{isotope:.4f}"
                    if element_key in sample_params and sample_params[element_key].get('include', True):
                        isotope_key = main_window.find_closest_isotope(
                            isotope, local_data)
                        if isotope_key is not None and isotope_key in local_data:
                            signals_for_batch[element_key] = local_data[isotope_key]
                            params_for_batch[element_key] = sample_params[element_key]
                            isotope_mapping[element_key] = isotope_key
                            valid_elements.append((element, isotope, element_key, isotope_key))

            if not signals_for_batch:
                return None

            batch_threshold_data = self.calculate_thresholds_batch_safe(
                signals_for_batch, params_for_batch, isotope_mapping=isotope_mapping
            )

            detected_peaks_for_sample = {}
            all_particles = []
            results_data = []
            local_thresholds = {}

            for element, isotope, element_key, isotope_key in valid_elements:
                if element_key not in batch_threshold_data:
                    continue

                signal = local_data[isotope_key]
                params = params_for_batch[element_key]
                threshold_data = batch_threshold_data[element_key]
                integration_method = params.get('integration_method', 'Background')
                split_method = params.get('split_method', '1D Watershed')
                sigma = params.get('sigma', 0.55)
                min_valley_ratio = params.get('valley_ratio', 0.50)
                share_split_counts = params.get('share_split_counts', True)

                with log_context(sample=sample_name, element=element, isotope=f"{isotope:.4f}"):
                    try:
                        detected_particles = self.find_particles_safe(
                            local_time, signal,
                            threshold_data['background'], threshold_data['threshold'],
                            min_continuous_points=int(params['min_continuous']),
                            integration_method=integration_method,
                            split_method=split_method,
                            sigma=sigma,
                            min_valley_ratio=min_valley_ratio,
                            share_split_counts=share_split_counts,
                        )

                        detected_peaks_for_sample[(element, isotope)] = detected_particles
                        local_thresholds[element_key] = threshold_data

                        display_label = main_window.get_formatted_label(element_key)
                        if detected_particles:
                            all_particles.append({
                                'element': element,
                                'isotope': isotope,
                                'signal': signal,
                                'clusters': [(p['left_idx'], p['right_idx']) for p in detected_particles],
                            })
                            for particle in detected_particles:
                                if particle is None:
                                    continue
                                results_data.append([
                                    display_label,
                                    f"{local_time[particle['left_idx']]:.4f}",
                                    f"{local_time[particle['right_idx']]:.4f}",
                                    f"{particle['total_counts']:.0f}",
                                    f"{particle['max_height']:.0f}",
                                    f"{particle['SNR']:.2f}",
                                ])

                    except (ValueError, KeyError, IndexError, ArithmeticError) as e:
                        _itk_log.exception("Handled exception in process_single_sample_safe")
                        _itk_log.error(f"Error processing {element}-{isotope}: {e!s}")
                        continue

            return {
                'sample_name': sample_name,
                'detected_peaks': detected_peaks_for_sample,
                'results_data': results_data,
                'all_particles': all_particles,
                'thresholds': local_thresholds,
            }

        except Exception as e:
            _itk_log.exception("Handled exception in process_single_sample_safe")
            _itk_log.error(f"Error processing sample {sample_name}: {e!s}")
            return None

    def process_single_sample(self, main_window, sample_name):
        return self.process_single_sample_safe(main_window, sample_name)

    def detect_peaks_with_poisson(self, signal, alpha=0.000001,
                                  sample_name=None, element_key=None,
                                  method="CPLN table",
                                  manual_threshold=10.0, element_thresholds=None,
                                  current_sample=None,
                                  sigma=0.55, iterative=True,
                                  use_window_size=False, window_size=5000):
        """Detect peaks using Poisson-based methods with iterative calculation.

        Args:
            signal            (ndarray): Raw signal array
            alpha             (float):   Significance level (default 1e-6)
            sample_name       (str):     Sample name (unused, kept for API compat)
            element_key       (str):     Element identifier for caching
            method            (str):     "Automatic", "Gaussian", "Compound Poisson LogNormal",
                                         "CPLN table", or "Manual"
            manual_threshold  (float):   Threshold value when method == "Manual"
            element_thresholds (dict):   Pre-calculated thresholds (unused here)
            current_sample    (str):     Current sample name (unused, kept for API compat)
            sigma             (float):   Log-normal sigma for CPLN (default 0.55)
            iterative         (bool):    Enable iterative background refinement (default True)
            use_window_size   (bool):    Use rolling-window background (default False)
            window_size       (int):     Window size for rolling background (default 5000)

        Returns:
            tuple: (signal, lambda_bkgd, threshold, mean_nonzero, threshold_data)
        """
        max_iters = self.default_max_iters if iterative else 1
        try:
            threshold_data = self.calculate_iterative_threshold(
                signal=signal,
                method=method,
                alpha=alpha,
                max_iters=max_iters,
                manual_threshold=manual_threshold,
                element_key=element_key,
                sigma=sigma,
                use_window_size=use_window_size,
                window_size=window_size,
            )
            lambda_bkgd = threshold_data['background']
            threshold = threshold_data['threshold']

        except (ArithmeticError, ValueError, KeyError) as e:
            _itk_log.exception("Handled exception in detect_peaks_with_poisson")
            working_signal = self.apply_window_size(signal, use_window_size, window_size)
            lambda_bkgd = np.mean(working_signal) if len(working_signal) > 0 else 0

            if detection_registry.get(method).is_manual:
                threshold = manual_threshold
                threshold_data = {
                    'threshold': threshold,
                    'background': lambda_bkgd,
                    'LOD_counts': threshold,
                    'iterations': 0,
                    'convergence': 'manual',
                    'method_used': method,
                    'window_applied': use_window_size,
                    'window_size_used': window_size if use_window_size else None,
                }
            elif detection_registry.get(method).id == "Compound Poisson LogNormal":
                threshold = self.compound_poisson_lognormal.get_threshold(lambda_bkgd, alpha, sigma=sigma)
                threshold_data = {
                    'threshold': threshold,
                    'background': lambda_bkgd,
                    'LOD_counts': threshold,
                    'iterations': 1,
                    'convergence': 'lognormal_approximation',
                    'method_used': method,
                    'window_applied': use_window_size,
                    'window_size_used': window_size if use_window_size else None,
                }

        mean_nonzero = np.mean(signal[signal > 0]) if len(signal[signal > 0]) > 0 else 0
        return signal, lambda_bkgd, threshold, mean_nonzero, threshold_data

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------incremental detection-------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def detect_particles_incremental(self, main_window):
        """Incremental particle detection for changed elements only."""
        original_sample = main_window.current_sample
        overlay = None

        try:
            overlay = QWidget(main_window)
            overlay.setGeometry(main_window.rect())
            overlay.setStyleSheet("background-color: rgba(0, 0, 0, 50);")

            message_label = QLabel("Incremental iterative peak detection in progress...", overlay)
            message_label.setStyleSheet(
                "color: white; background-color: rgba(0, 0, 0, 0); "
                "font-size: 16px; font-weight: bold;"
            )
            message_label.setAlignment(Qt.AlignCenter)
            message_label.setGeometry(overlay.rect())
            overlay.show()
            QApplication.processEvents()

            main_window.progress_bar.setVisible(True)
            main_window.progress_bar.setValue(0)

            total_changed_elements = 0
            samples_to_process = {}

            for sample_name in main_window.data_by_sample.keys():
                main_window.load_or_initialize_parameters(sample_name)
                changed_elements, _ = self.get_changed_elements(main_window, sample_name)
                if changed_elements:
                    samples_to_process[sample_name] = changed_elements
                    total_changed_elements += len(changed_elements)

            if total_changed_elements == 0:
                main_window.status_label.setText("No changes detected - skipping detection")
                main_window.progress_bar.setVisible(False)
                if overlay:
                    overlay.hide()
                    overlay.deleteLater()
                return

            main_window.status_label.setText(
                f"Processing {total_changed_elements} changed elements "
                f"across {len(samples_to_process)} samples"
            )
            QApplication.processEvents()

            processed_elements = 0

            for sample_name, result in self._detect_samples(main_window, samples_to_process):
                changed_elements = samples_to_process[sample_name]
                if result:
                    self.merge_detection_results(main_window, sample_name, result, changed_elements)
                    processed_elements += len(changed_elements)
                    progress = int((processed_elements / total_changed_elements) * 100)
                    main_window.progress_bar.setValue(progress)

                    if overlay and message_label:
                        message_label.setText(
                            f"Incremental detection: {progress}% complete\n"
                            f"Processed {processed_elements}/{total_changed_elements} elements"
                        )
                    QApplication.processEvents()

            if original_sample in samples_to_process:
                self.update_current_sample_display(main_window, original_sample)

            main_window.progress_bar.setVisible(False)
            main_window.status_label.setText(
                f"Incremental detection complete! Processed {total_changed_elements} changed elements"
            )

        except Exception as e:
            _itk_log.exception("Handled exception in detect_particles_incremental")
            _itk_log.error(f"Error in incremental detect_particles: {e!s}")
            import traceback
            traceback.print_exc()
            main_window.status_label.setText("Error during incremental detection")
            main_window.progress_bar.setVisible(False)
        finally:
            if overlay:
                overlay.hide()
                overlay.deleteLater()

        main_window.unsaved_changes = True

    def _detect_samples(self, main_window, samples_to_process):
        """Detect several samples at the same time and return them in order.

        Thresholds are calculated here, one sample after the other, because
        some methods remember earlier thresholds. The particle search does not
        depend on other samples, so it runs on several processor cores.

        Args:
            main_window (Any): The main window, only used from this thread.
            samples_to_process (dict[str, list]): Changed elements per sample.

        Yields:
            tuple[str, dict | None]: Sample name and its results, None when
            the sample failed.
        """
        workers = max(1, min(len(samples_to_process), (os.cpu_count() or 2) - 1, MAX_SAMPLE_WORKERS))
        pool = ThreadPoolExecutor(max_workers=workers)
        waiting = deque()
        try:
            for sample_name, changed_elements in samples_to_process.items():
                plan = self._plan_sample(main_window, sample_name, changed_elements)
                waiting.append((sample_name, pool.submit(self._find_in_sample, plan)))
                while waiting and (len(waiting) > workers or waiting[0][1].done()):
                    name, job = waiting.popleft()
                    yield name, job.result()
            while waiting:
                name, job = waiting.popleft()
                yield name, job.result()
        finally:
            pool.shutdown(wait=True, cancel_futures=True)

    def process_sample_incremental(self, main_window, sample_name, changed_elements):
        """Process only changed elements for a sample incrementally."""
        return self._find_in_sample(self._plan_sample(main_window, sample_name, changed_elements))

    def _plan_sample(self, main_window, sample_name, changed_elements):
        """Collect the signals and thresholds needed to detect one sample.

        Args:
            main_window (Any): The main window.
            sample_name (str): Sample to detect.
            changed_elements (list[tuple]): ``(element, isotope, key, change)``.

        Returns:
            dict | None: Everything :meth:`_find_in_sample` needs, without the
            main window, or None when it could not be prepared.
        """
        try:
            local_data = main_window.data_by_sample[sample_name]
            local_time = main_window.time_array_by_sample[sample_name]
            sample_params = main_window.sample_parameters.get(sample_name, {})

            signals_for_batch = {}
            params_for_batch = {}
            valid_elements = []
            excluded_elements = []

            no_parameters = []
            no_signal = []
            for element, isotope, element_key, change_type in changed_elements:
                if element_key not in sample_params:
                    no_parameters.append(element_key)
                    continue
                if not sample_params[element_key].get('include', True):
                    excluded_elements.append((element, isotope, element_key))
                    continue
                isotope_key = main_window.find_closest_isotope(
                    isotope, local_data)
                if isotope_key is None or isotope_key not in local_data:
                    no_signal.append(element_key)
                    continue
                signals_for_batch[element_key] = local_data[isotope_key]
                params_for_batch[element_key] = sample_params[element_key]
                valid_elements.append(
                    (element, isotope, element_key, isotope_key, change_type))

            if no_signal:
                _itk_log.warning(
                    "%s: %d element(s) skipped, this sample has no channel for "
                    "them: %s. It holds %d channel(s): %s",
                    sample_name, len(no_signal), no_signal[:6],
                    len(local_data), sorted(local_data.keys())[:8])
            if no_parameters:
                _itk_log.warning(
                    "%s: %d element(s) skipped, no detection parameters were "
                    "initialised for them: %s",
                    sample_name, len(no_parameters), no_parameters[:6])

            searches = []
            if signals_for_batch:
                batch_threshold_data = self.calculate_thresholds_batch_safe(
                    signals_for_batch, params_for_batch
                )

                searches = [
                    (element, isotope, element_key, local_data[isotope_key],
                     dict(params_for_batch[element_key]), batch_threshold_data[element_key],
                     main_window.get_formatted_label(element_key))
                    for element, isotope, element_key, isotope_key, _ in valid_elements
                    if element_key in batch_threshold_data]

            return {
                'sample_name': sample_name,
                'time': local_time,
                'searches': searches,
                'excluded': excluded_elements,
                'changed_elements': (
                    [f"{e}-{i:.4f}" for e, i, _, _, _ in valid_elements] +
                    [f"{e}-{i:.4f}" for e, i, _ in excluded_elements]
                ),
            }

        except Exception as e:
            _itk_log.exception("Handled exception in _plan_sample")
            _itk_log.error(f"Error in incremental processing for {sample_name}: {e!s}")
            return None

    def _find_in_sample(self, plan):
        """Find the particles of one planned sample; safe to run in a thread.

        Args:
            plan (dict | None): Result of :meth:`_plan_sample`.

        Returns:
            dict | None: Peaks, table rows and thresholds of the sample, or
            None when it failed.
        """
        if plan is None:
            return None
        sample_name = plan['sample_name']
        local_time = plan['time']
        detected_peaks_updates = {}
        results_data_updates = []
        threshold_updates = {}
        try:
            for element, isotope, element_key, signal, params, threshold_data, display_label in plan['searches']:
                integration_method = params.get('integration_method', 'Background')
                split_method = params.get('split_method', '1D Watershed')
                sigma = params.get('sigma', 0.55)
                min_valley_ratio = params.get('valley_ratio', 0.50)
                share_split_counts = params.get('share_split_counts', True)

                try:
                    detected_particles = self.find_particles_safe(
                        local_time, signal,
                        threshold_data['background'], threshold_data['threshold'],
                        min_continuous_points=int(params['min_continuous']),
                        integration_method=integration_method,
                        split_method=split_method,
                        sigma=sigma,
                        min_valley_ratio=min_valley_ratio,
                        share_split_counts=share_split_counts,
                    )

                    detected_peaks_updates[(element, isotope)] = detected_particles
                    threshold_updates[element_key] = threshold_data

                    if detected_particles:
                        for particle in detected_particles:
                            if particle is None:
                                continue
                            results_data_updates.append([
                                display_label,
                                f"{local_time[particle['left_idx']]:.4f}",
                                f"{local_time[particle['right_idx']]:.4f}",
                                f"{particle['total_counts']:.0f}",
                                f"{particle['max_height']:.0f}",
                                f"{particle['SNR']:.2f}",
                            ])

                except (ValueError, KeyError, IndexError, ArithmeticError) as e:
                    _itk_log.exception("Handled exception in _find_in_sample")
                    _itk_log.error(f"Error processing {element}-{isotope}: {e!s}")
                    continue

            for element, isotope, element_key in plan['excluded']:
                detected_peaks_updates[(element, isotope)] = []
                threshold_updates[element_key] = {
                    'threshold': 0, 'background': 0, 'LOD_counts': 0, 'LOD_MDL': 0,
                    'iterations': 0, 'convergence': 'element_excluded',
                    'method_used': 'Excluded', 'window_applied': False,
                    'window_size_used': None,
                }

            return {
                'sample_name': sample_name,
                'detected_peaks_updates': detected_peaks_updates,
                'results_data_updates': results_data_updates,
                'threshold_updates': threshold_updates,
                'changed_elements': plan['changed_elements'],
            }

        except Exception as e:
            _itk_log.exception("Handled exception in _find_in_sample")
            _itk_log.error(f"Error in incremental processing for {sample_name}: {e!s}")
            return None

    def merge_detection_results(self, main_window, sample_name, new_results, changed_elements):
        """Merge new detection results with existing results."""
        try:
            if sample_name not in main_window.sample_detected_peaks:
                main_window.sample_detected_peaks[sample_name] = {}
            if sample_name not in main_window.element_thresholds:
                main_window.element_thresholds[sample_name] = {}
            if sample_name not in main_window.sample_results_data:
                main_window.sample_results_data[sample_name] = []

            for element_isotope_key, particles in new_results['detected_peaks_updates'].items():
                main_window.sample_detected_peaks[sample_name][element_isotope_key] = particles

            for element_key, threshold_data in new_results['threshold_updates'].items():
                main_window.element_thresholds[sample_name][element_key] = threshold_data

            existing_results = main_window.sample_results_data[sample_name]
            changed_element_labels = set()

            for element, isotope, element_key, change_type in changed_elements:
                display_label = main_window.get_formatted_label(element_key)
                changed_element_labels.add(display_label)

            filtered_results = [row for row in existing_results
                                 if row[0] not in changed_element_labels]
            filtered_results.extend(new_results['results_data_updates'])
            main_window.sample_results_data[sample_name] = filtered_results

            all_particles = []
            for (element, isotope), particles in main_window.sample_detected_peaks[sample_name].items():
                if particles:
                    element_key = f"{element}-{isotope:.4f}"
                    isotope_key = main_window.find_closest_isotope(
                        isotope, main_window.data_by_sample[sample_name])
                    if isotope_key and isotope_key in main_window.data_by_sample[sample_name]:
                        signal = main_window.data_by_sample[sample_name][isotope_key]
                        all_particles.append({
                            'element': element,
                            'isotope': isotope,
                            'signal': signal,
                            'clusters': [(p['left_idx'], p['right_idx']) for p in particles if p],
                        })

            updated_multi_element_particles = self.process_multi_element_particles(
                all_particles,
                main_window.time_array_by_sample[sample_name],
                {sample_name: main_window.sample_detected_peaks[sample_name]},
                main_window.selected_isotopes,
                main_window.get_formatted_label,
                sample_name,
                {sample_name: main_window.element_thresholds[sample_name]},
                main_window.parameters_table,
            )
            main_window.sample_particle_data[sample_name] = updated_multi_element_particles

        except (KeyError, ValueError, IndexError) as e:
            _itk_log.exception("Handled exception in merge_detection_results")
            _itk_log.error(f"Error merging results for {sample_name}: {e!s}")
            import traceback
            traceback.print_exc()

    def update_current_sample_display(self, main_window, sample_name):
        """Update display for currently selected sample."""
        if sample_name == main_window.current_sample:
            main_window.detected_peaks = main_window.sample_detected_peaks.get(sample_name, {})
            if sample_name in main_window.sample_particle_data:
                main_window.multi_element_particles = main_window.sample_particle_data[sample_name]
                main_window.update_multi_element_table()
            current_row = main_window.parameters_table.currentRow()
            if current_row >= 0:
                main_window.parameters_table_clicked(current_row, 0)

    def apply_window_size(self, signal, use_window_size, window_size):
        """Apply window size limitation to signal if enabled."""
        if not use_window_size or window_size <= 0:
            return signal
        signal_length = len(signal)
        if window_size >= signal_length:
            return signal
        start_idx = max(0, (signal_length - window_size) // 2)
        end_idx = min(signal_length, start_idx + window_size)
        return signal[start_idx:end_idx]

    def get_changed_elements(self, main_window, sample_name):
        """Determine which elements need reprocessing for a sample."""
        changed_elements = []
        new_file_elements = []

        if sample_name in main_window.needs_initial_detection:
            for element, isotopes in main_window.selected_isotopes.items():
                for isotope in isotopes:
                    element_key = f"{element}-{isotope:.4f}"
                    new_file_elements.append((element, isotope, element_key, 'new_file'))
            main_window.needs_initial_detection.discard(sample_name)
            return new_file_elements, []

        for element, isotopes in main_window.selected_isotopes.items():
            for isotope in isotopes:
                element_key = f"{element}-{isotope:.4f}"
                current_hash = main_window.get_parameter_hash(sample_name, element_key)
                stored_hash = main_window.element_parameter_hashes.get(sample_name, {}).get(element_key)

                if (stored_hash != current_hash or
                        main_window.detection_states.get(sample_name, {}).get(element_key) == 'changed'):
                    changed_elements.append((element, isotope, element_key, 'changed'))

                    if sample_name not in main_window.element_parameter_hashes:
                        main_window.element_parameter_hashes[sample_name] = {}
                    main_window.element_parameter_hashes[sample_name][element_key] = current_hash

                    if sample_name in main_window.detection_states:
                        main_window.detection_states[sample_name].pop(element_key, None)

        return changed_elements, []

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------multi-element particle processing-------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def process_multi_element_particles(self, all_particles, time_array, sample_detected_peaks,
                                        selected_isotopes, get_formatted_label_func,
                                        current_sample, element_thresholds, parameters_table,
                                        min_overlap_percentage=75.0):
        """Process and identify multi-element particles."""
        multi_element_particles = []

        included_elements = {}
        for row in range(parameters_table.rowCount()):
            include_checkbox = parameters_table.cellWidget(row, 1)
            element_item = parameters_table.item(row, 0)
            if element_item and include_checkbox and include_checkbox.isChecked():
                display_label = element_item.text()
                for element, isotopes in selected_isotopes.items():
                    for isotope in isotopes:
                        element_key = f"{element}-{isotope:.4f}"
                        if get_formatted_label_func(element_key) == display_label:
                            included_elements[(element, isotope)] = True
                            break

        detected_peaks = sample_detected_peaks.get(current_sample, {})
        all_ranges = []

        for particle_data in all_particles:
            element = particle_data['element']
            isotope = particle_data['isotope']

            if not included_elements.get((element, isotope), False):
                continue

            element_key = f"{element}-{isotope:.4f}"
            display_label = get_formatted_label_func(element_key)
            element_particles = detected_peaks.get((element, isotope), [])

            clusters_to_particles = {}
            if element_particles:
                for particle in element_particles:
                    if particle is None:
                        continue
                    particle_range = (particle['left_idx'], particle['right_idx'])
                    clusters_to_particles[particle_range] = particle

            for i, cluster in enumerate(particle_data['clusters']):
                start_time = time_array[cluster[0]]
                end_time = time_array[cluster[1]]

                particle = clusters_to_particles.get(cluster)

                if particle is None:
                    for p in element_particles:
                        if p is None:
                            continue
                        if ((p['left_idx'] <= cluster[0] <= p['right_idx']) or
                                (p['left_idx'] <= cluster[1] <= p['right_idx']) or
                                (cluster[0] <= p['left_idx'] and cluster[1] >= p['right_idx'])):
                            particle = p
                            break

                if particle is not None and 'total_counts' in particle:
                    counts = particle['total_counts']
                else:
                    signal = particle_data['signal']
                    background = 0
                    if current_sample in element_thresholds:
                        thresholds = element_thresholds[current_sample]
                        if element_key in thresholds:
                            background = thresholds[element_key].get('background', 0)
                    counts = np.sum(signal[cluster[0]:cluster[1] + 1] - background)
                    counts = max(counts, 0)

                all_ranges.append({
                    'start_time': start_time,
                    'end_time': end_time,
                    'display_label': display_label,
                    'counts': counts,
                })

        all_ranges.sort(key=lambda x: x['start_time'])

        for range_data in all_ranges:
            if not multi_element_particles or not self.is_overlapping(
                    range_data, multi_element_particles[-1], min_overlap_percentage):
                multi_element_particles.append({
                    'start_time': range_data['start_time'],
                    'end_time': range_data['end_time'],
                    'elements': {range_data['display_label']: range_data['counts']},
                })
            else:
                current_particle = multi_element_particles[-1]
                current_particle['end_time'] = max(current_particle['end_time'], range_data['end_time'])
                current_particle['start_time'] = min(current_particle['start_time'], range_data['start_time'])
                if range_data['display_label'] in current_particle['elements']:
                    current_particle['elements'][range_data['display_label']] += range_data['counts']
                else:
                    current_particle['elements'][range_data['display_label']] = range_data['counts']

        return multi_element_particles

    def is_overlapping(self, particle, multi_particle, min_overlap_percentage=75.0):
        """Check if particles overlap by at least `min_overlap_percentage` percent.
        Args:
            particle (Any): The particle.
            multi_particle (Any): The multi particle.
            min_overlap_percentage (float): Minimum overlap (as a percentage of
                either particle's duration) required to merge the two.
        Returns:
            bool: True if the time ranges overlap sufficiently.
        """
        start1, end1 = particle['start_time'], particle['end_time']
        start2, end2 = multi_particle['start_time'], multi_particle['end_time']

        overlap_start = max(start1, start2)
        overlap_end = min(end1, end2)

        if overlap_start >= overlap_end:
            return False

        overlap_duration = overlap_end - overlap_start
        duration1 = end1 - start1
        duration2 = end2 - start2

        if duration1 <= 0 or duration2 <= 0:
            return False

        overlap_percent1 = (overlap_duration / duration1) * 100
        overlap_percent2 = (overlap_duration / duration2) * 100
        return max(overlap_percent1, overlap_percent2) >= min_overlap_percentage

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------main detection-------------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def detect_particles(self, main_window):
        """Main threading-safe particle detection function."""
        original_sample = main_window.current_sample
        overlay = None

        try:
            overlay = QWidget(main_window)
            overlay.setGeometry(main_window.rect())
            overlay.setStyleSheet("background-color: rgba(0, 0, 0, 50);")

            message_text = (
                "iterative particle detection in progress...\n"
                "Using: Iterative Background Calculation, Numba JIT (safe), "
                "Vectorization, Batch Processing, Caching"
            )
            message_label = QLabel(message_text, overlay)
            message_label.setStyleSheet(
                "color: white; background-color: rgba(0, 0, 0, 0); "
                "font-size: 16px; font-weight: bold;"
            )
            message_label.setAlignment(Qt.AlignCenter)
            message_label.setGeometry(overlay.rect())
            overlay.show()
            QApplication.processEvents()

            main_window.progress_bar.setVisible(True)
            main_window.progress_bar.setValue(0)
            main_window.status_label.setText("Initializing iterative detection...")
            QApplication.processEvents()

            for sample_name in main_window.data_by_sample.keys():
                main_window.load_or_initialize_parameters(sample_name)

            max_workers = max(1, multiprocessing.cpu_count() - 1)
            total_samples = len(main_window.data_by_sample)
            completed_samples = 0

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_sample = {
                    executor.submit(self.process_single_sample_safe, main_window, sample_name): sample_name
                    for sample_name in main_window.data_by_sample.keys()
                }

                for future in concurrent.futures.as_completed(future_to_sample):
                    sample_name = future_to_sample[future]
                    try:
                        result = future.result()
                        if result:
                            temp_multi_element_particles = self.process_multi_element_particles(
                                result['all_particles'],
                                main_window.time_array_by_sample[sample_name],
                                {sample_name: result['detected_peaks']},
                                main_window.selected_isotopes,
                                main_window.get_formatted_label,
                                sample_name,
                                {sample_name: result['thresholds']},
                                main_window.parameters_table,
                            )

                            main_window.sample_detected_peaks[sample_name] = result['detected_peaks']
                            main_window.sample_results_data[sample_name] = result['results_data']
                            main_window.sample_particle_data[sample_name] = temp_multi_element_particles.copy()
                            main_window.element_thresholds[sample_name] = result['thresholds']

                            if sample_name == main_window.current_sample:
                                detected_peaks = result['detected_peaks']
                                if detected_peaks:
                                    last_element = list(detected_peaks.keys())[-1]
                                    main_window.update_results_table(
                                        detected_peaks[last_element],
                                        main_window.data_by_sample[sample_name][
                                            main_window.find_closest_isotope(
                                                last_element[1],
                                                main_window.data_by_sample[sample_name])],
                                        last_element[0],
                                        last_element[1],
                                    )

                                for row in range(main_window.parameters_table.rowCount()):
                                    display_label = main_window.parameters_table.item(row, 0).text()
                                    for element, isotopes in main_window.selected_isotopes.items():
                                        for isotope in isotopes:
                                            if (element, isotope) in detected_peaks:
                                                status_item = main_window.parameters_table.item(row, 9)
                                                if status_item:
                                                    status_item.setText(
                                                        f"Found {len(detected_peaks[(element, isotope)])} peaks"
                                                    )

                                main_window.update_multi_element_table()

                            completed_samples += 1
                            progress = int((completed_samples / total_samples) * 100)
                            main_window.progress_bar.setValue(progress)
                            main_window.status_label.setText(
                                f"Processing... ({completed_samples}/{total_samples})"
                            )
                            QApplication.processEvents()

                    except Exception as e:
                        _itk_log.exception("Handled exception in detect_particles")
       
                        _itk_log.error(f"Error processing {sample_name}: {e!s}")
                        del e 

                del future_to_sample

            if original_sample in main_window.data_by_sample:
                main_window.current_sample = original_sample
                main_window.data = main_window.data_by_sample[original_sample]
                main_window.time_array = main_window.time_array_by_sample[original_sample]
                main_window.detected_peaks = main_window.sample_detected_peaks.get(original_sample, {})

                if original_sample in main_window.sample_detected_peaks:
                    for row in range(main_window.parameters_table.rowCount()):
                        display_label = main_window.parameters_table.item(row, 0).text()
                        for element, isotopes in main_window.selected_isotopes.items():
                            for isotope in isotopes:
                                element_key = f"{element}-{isotope:.4f}"
                                if main_window.get_formatted_label(element_key) == display_label:
                                    if (element, isotope) in main_window.sample_detected_peaks[original_sample]:
                                        detected_particles = main_window.sample_detected_peaks[original_sample][
                                            (element, isotope)]
                                        status_item = main_window.parameters_table.item(row, 9)
                                        if status_item:
                                            status_item.setText(f"Found {len(detected_particles)} peaks")

            main_window.progress_bar.setVisible(False)
            main_window.status_label.setText("Iterative peak detection completed successfully!")
            main_window.update_calibration_display()

            if hasattr(main_window, 'color_parameters_table_rows'):
                main_window.color_parameters_table_rows()

            if hasattr(main_window, 'calculate_mass_limits'):
                main_window.calculate_mass_limits()

        except Exception as e:
            _itk_log.exception("Handled exception in detect_particles")
            _itk_log.error(f"Error in detect_particles: {e!s}")
            main_window.status_label.setText("Error during iterative peak detection")
            main_window.progress_bar.setVisible(False)
        finally:
            if overlay:
                overlay.hide()
                overlay.deleteLater()

        main_window.unsaved_changes = True

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------visual---------------------------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def get_snr_color(self, snr):
        """Get color based on signal-to-noise ratio."""
        if snr <= 1.1:
            return QColor(231, 76, 60)
        elif snr <= 1.2:
            return QColor(243, 156, 18)
        elif snr <= 1.5:
            return QColor(241, 196, 15)
        else:
            return QColor(46, 204, 113)