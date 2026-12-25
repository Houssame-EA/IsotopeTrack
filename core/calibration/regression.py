"""Lines through the standards of a calibration, and what follows from them.

The Sensitivity window and the ionic standards of the Transport Rate window use
the same fits.
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def fit_zero(x, y):
    """
    Force-through-zero (FTZ) linear regression.

    Finds the slope that minimises Σ(y - slope·x)² with intercept = 0.

    Equation
    --------
    slope = Σ(x·y) / Σ(x²)               [ordinary least squares, no intercept]
    R²    = 1 − Σ(y − ŷ)² / Σ(y²)        [denominator uses Σy² not Σ(y−ȳ)²
                                            because the model passes through 0]

    Args:
        x (np.ndarray): Concentration values (base unit, e.g. ppb).
        y (np.ndarray): Mean signal values (cps).

    Returns:
        dict with keys: slope, intercept (always 0), r_squared, y_fit.
    """
    slope = np.sum(x * y) / np.sum(x * x)
    y_fit = slope * x
    ss_res = np.sum((y - y_fit) ** 2)
    ss_tot = np.sum(y ** 2)
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0

    return {
        "slope": slope,
        "intercept": 0.0,
        "r_squared": r_squared,
        "y_fit": y_fit,
    }


def fit_simple(x, y):
    """
    Ordinary least squares (OLS) linear regression.

    Finds slope and intercept that minimise Σ(y − slope·x − intercept)².

    Equation
    --------
    [slope, intercept] = (XᵀX)⁻¹ Xᵀy   via np.linalg.lstsq
    R²  = 1 − Σ(y − ŷ)² / Σ(y − ȳ)²

    Args:
        x (np.ndarray): Concentration values.
        y (np.ndarray): Mean signal values (cps).

    Returns:
        dict with keys: slope, intercept, r_squared, y_fit.
    """
    A = np.vstack([x, np.ones(len(x))]).T
    slope, intercept = np.linalg.lstsq(A, y, rcond=None)[0]
    y_fit = slope * x + intercept
    ss_res = np.sum((y - y_fit) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0

    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": r_squared,
        "y_fit": y_fit,
    }


def fit_weighted(x, y, y_std):
    """
    Weighted least squares (WLS) linear regression.

    Points with lower variance receive higher weight, giving more influence
    to the most precise measurements.

    Equation
    --------
    wᵢ      = 1 / σᵢ²
    slope   = (Σw · Σwxy − Σwx · Σwy) / (Σw · Σwx² − (Σwx)²)
    intercept = (Σwx² · Σwy − Σwx · Σwxy) / (Σw · Σwx² − (Σwx)²)
    R²_w    = 1 − Σwᵢ(yᵢ − ŷᵢ)² / Σwᵢ(yᵢ − ȳ)²

    Falls back to OLS when the denominator is numerically zero (i.e. all
    points have equal / zero variance).

    Args:
        x (np.ndarray): Concentration values.
        y (np.ndarray): Mean signal values (cps).
        y_std (np.ndarray): Standard deviations of the signal.

    Returns:
        dict with keys: slope, intercept, r_squared, y_fit.
    """
    weights = 1.0 / (y_std ** 2)
    w_sum   = np.sum(weights)
    wx_sum  = np.sum(weights * x)
    wy_sum  = np.sum(weights * y)
    wxx_sum = np.sum(weights * x * x)
    wxy_sum = np.sum(weights * x * y)

    denominator = w_sum * wxx_sum - wx_sum * wx_sum

    if abs(denominator) > 1e-17:
        slope     = (w_sum * wxy_sum - wx_sum * wy_sum) / denominator
        intercept = (wxx_sum * wy_sum - wx_sum * wxy_sum) / denominator
        y_fit     = slope * x + intercept
        ss_res    = np.sum(weights * (y - y_fit) ** 2)
        ss_tot    = np.sum(weights * (y - np.mean(y)) ** 2)
        r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0
    else:
        ols = fit_simple(x, y)
        slope, intercept, y_fit = ols["slope"], ols["intercept"], ols["y_fit"]
        r_squared = ols["r_squared"]

    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": r_squared,
        "y_fit": y_fit,
    }


def compute_figures_of_merit(slope, intercept, sigma_blank):
    """
    Compute analytical figures of merit from regression results.

    Equations (IUPAC / Miller & Miller convention)
    -----------------------------------------------
    LOD = 3 · σ_blank / slope      [3-sigma limit of detection]
    LOQ = 10 · σ_blank / slope     [10-sigma limit of quantification]
    BEC = intercept / slope         [blank-equivalent concentration]
            (= LOD for FTZ, where intercept ≡ 0)

    All values are in the *base unit* (ppb by default) and are converted
    to the display unit separately before being shown in the UI.

    Args:
        slope (float): Calibration slope (cps / base_unit).
        intercept (float): Calibration intercept (cps).
        sigma_blank (float): Standard deviation of signal at lowest
            concentration standard (used as proxy for blank noise).

    Returns:
        dict with keys: lod, loq, bec.
            Values are np.nan when slope == 0.
    """
    if slope == 0:
        return {"lod": np.nan, "loq": np.nan, "bec": np.nan}

    lod = (3.0  * sigma_blank) / slope
    loq = (10.0 * sigma_blank) / slope
    bec = intercept / slope

    return {"lod": lod, "loq": loq, "bec": bec}


def slope_uncertainty(x, y, y_std=None, method='simple'):
    """
    Standard error and 95 % confidence half-width of a calibration slope.

    * ``zero``: s² = SSres/(n−1), SE = √(s²/Σx²)
    * ``simple``: s² = SSres/(n−2), SE = √(s²/Σ(x−x̄)²)
    * ``weighted``: wᵢ = 1/σᵢ², SE = √(Σw / (Σw·Σwx² − (Σwx)²))

    Args:
        x, y: Concentrations and mean signals of the included standards.
        y_std: Signal standard deviations (``weighted`` only).
        method: 'zero', 'simple' or 'weighted'.

    Returns:
        dict with ``se`` and ``ci95`` (NaN when there are too few points).
    """
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    n = len(x)
    nan = {'se': float('nan'), 'ci95': float('nan')}
    if method == 'zero':
        dof = n - 1
        sxx = float(np.sum(x * x))
        if dof < 1 or sxx == 0:
            return nan
        slope = float(np.sum(x * y)) / sxx
        s2 = float(np.sum((y - slope * x) ** 2)) / dof
        se = np.sqrt(s2 / sxx)
    elif method == 'weighted':
        dof = n - 2
        if y_std is None or dof < 1:
            return nan
        s = np.asarray(y_std, float)
        if np.any(s <= 0):
            return slope_uncertainty(x, y, method='simple')
        w = 1.0 / s ** 2
        d = float(np.sum(w) * np.sum(w * x * x) - np.sum(w * x) ** 2)
        if d <= 0:
            return nan
        se = np.sqrt(float(np.sum(w)) / d)
    else:
        dof = n - 2
        sxx = float(np.sum((x - x.mean()) ** 2))
        if dof < 1 or sxx == 0:
            return nan
        slope, intercept = np.polyfit(x, y, 1)
        s2 = float(np.sum((y - slope * x - intercept) ** 2)) / dof
        se = np.sqrt(s2 / sxx)
    return {'se': float(se), 'ci95': float(stats.t.ppf(0.975, dof) * se)}


def run_all_fits_on_subset(x, y, y_std, included_mask, density):
    """
    Run the three calibration fits on the subset of points selected by
    ``included_mask`` and return the full result record for one isotope.

    Fits use only the included points, but ``y_fit`` is evaluated at
    every original x so the residuals subplot can show the distance
    between every point (included or not) and the fit line.

    Args:
        x, y, y_std: parallel 1-D numpy arrays (all points).
        included_mask: bool array same shape as x. True = use in fit.
        density: element density for the results record.

    Returns:
        dict or None. ``None`` when fewer than 2 included points remain.
    """
    if int(np.sum(included_mask)) < 2:
        return None
    xi, yi, si = x[included_mask], y[included_mask], y_std[included_mask]
    sigma_blank = float(si[int(np.argmin(xi))])
    fits = {"zero": fit_zero(xi, yi), "simple": fit_simple(xi, yi), "weighted": fit_weighted(xi, yi, si)}
    for method, fit in fits.items():
        error = slope_uncertainty(xi, yi, si, method)
        fit["y_fit"] = (fit["slope"] * x + fit["intercept"]).tolist()
        fit.update(compute_figures_of_merit(fit["slope"], fit["intercept"], sigma_blank),
                   slope_se=error["se"], slope_ci95=error["ci95"])
    return {**fits, "x": x.tolist(), "y": y.tolist(), "y_std": y_std.tolist(), "density": density}


def compute_outlier_indices(y, y_fit, included_mask, z_threshold=1.5):
    """Flag included points whose standardized residual exceeds ``z_threshold``.

    Standardization uses the sample standard deviation of the *included*
    residuals (ddof=1). With too few points the flag is disabled.

    Args:
        y (array-like): Measured signal values.
        y_fit (array-like): Fitted signal values, evaluated at every point.
        included_mask (array-like): Bool mask, True where the point is in the fit.
        z_threshold (float): Standardized-residual cut-off.

    Returns:
        set[int]: indices into the full ``y`` array.
    """
    y = np.asarray(y, dtype=float)
    y_fit = np.asarray(y_fit, dtype=float)
    if y.shape != y_fit.shape or len(y) == 0:
        return set()

    included_idx = [i for i, m in enumerate(included_mask) if m]
    if len(included_idx) < 4:
        return set()

    residuals = y - y_fit
    s = float(np.std(residuals[included_idx], ddof=1))
    if not np.isfinite(s) or s <= 0:
        return set()

    return {
        i for i in included_idx
        if abs(residuals[i] / s) > z_threshold
    }
