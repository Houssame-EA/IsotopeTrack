# `peak_detection.py`

---

## Constants

| Name | Value |
|------|-------|
| `MAX_SAMPLE_WORKERS` | `8` |
| `INTEGRATION_METHODS` | `['Background', 'Threshold', 'Midpoint']` |
| `AUTO_WATERSHED` | `'Auto Watershed (Dev new)'` |
| `PEAK_SPLIT_METHODS` | `['No Splitting', '1D Watershed', AUTO_WATERSHED]` |
| `AUTO_Z_LIMIT` | `3.0` |
| `AUTO_NOISE_FACTOR` | `0.75` |
| `AUTO_FLICKER` | `0.05` |
| `_AUTO_SHAPES` | `(dict(tau_rise=159.0, beta_rise=1.0, tau_1=364.0, beta_1=…` |
| `_AUTO_WIDTHS` | `(0.6, 0.8, 1.0, 1.3, 1.7, 2.2, 2.8, 3.5)` |
| `_AUTO_CDF` | `None` |

## Classes

### `CompoundPoissonLognormal`

Compound Poisson-Lognormal distribution using analytical approximation.

Implements analytical approximation for compound Poisson distributions
where individual events follow a log-normal distribution using the
Fenton-Wilkinson approximation for summing log-normal distributions.

| Method | Signature | Description |
|--------|-----------|-------------|
| `get_threshold` | `(self, lambda_bkgd, alpha, sigma=0.55)` | Calculate compound Poisson threshold using log-normal approximation. |

### `CompoundPoissonLognormalOptimized`

Optimized Compound Poisson-Lognormal with dict cache
keyed on rounded (lambda, alpha, sigma) + faster quantile approximation.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `get_threshold` | `(self, lambda_bkgd, alpha, sigma=0.55)` | Calculate compound Poisson threshold with caching. |
| `clear_cache` | `(self)` | Clear the threshold cache (e.g. when sigma changes). |

### `CompoundPoissonLognormaltable`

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

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, lut_path: str \| None=None)` |  |
| `_load_table` | `(self, path: str) → None` | Load and build the RegularGridInterpolator from the .npz file. |
| `get_threshold` | `(self, lambda_bkgd: float, alpha: float, sigma: float=0.55) → float` | Return the CPLN detection threshold. |
| `_warn_sigma_out_of_range` | `(self, sigma: float) → None` | Log once per sigma value that the table range was exceeded. |
| `clear_cache` | `(self) → None` | No-op kept for interface compatibility with other classes. |

### `PeakDetection`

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

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` | Initialize PeakDetection instance. |
| `optimize_data_types` | `(self, signal)` | Optimize signal data types to reduce memory usage. |
| `prepare_signals_for_processing` | `(self, signals_dict)` | Prepare all signals for processing by optimizing data types. |
| `_find_particles_numba` | `(raw_signal, threshold, region_level, min_continuous_points, integrati` | JIT-compiled particle detection with configurable integration baseline. |
| `_find_particles_numba_dynamic` | `(raw_signal, threshold_arr, region_level_arr, min_continuous_points, i` | JIT-compiled particle detection for dynamic array thresholds (window) |
| `calculate_iterative_threshold` | `(self, signal, method, alpha=1e-06, max_iters=4, manual_threshold=10.0` | Calculate threshold using iterative background refinement with |
| `_gaussian_threshold` | `(self, signal, threshold, alpha, use_window_size, window_size)` | Return the background and Gaussian threshold from the points below a threshold. |
| `_rolling_background` | `(self, signal, threshold, window_size)` | Calculates a dynamic rolling background excluding peaks above threshold. |
| `_calculate_array_threshold` | `(self, lambda_bkgd_array, method, alpha, sigma=0.55)` | Fast threshold calculation for moving window arrays. |
| `_calculate_single_threshold` | `(self, lambda_bkgd, method, alpha, sigma=0.55)` | Calculate threshold for a single background value. |
| `calculate_thresholds_batch_safe` | `(self, signals_dict, params_dict, method_groups=None, isotope_mapping=` | Safe batch threshold calculation with iterative refinement and window size support. |
| `calculate_thresholds_batch` | `(self, signals_dict, params_dict, method_groups=None)` | Wrapper for safe batch threshold processing. |
| `_compute_integration_level` | `(lambda_bkgd, threshold, integration_method)` | Compute the integration baseline level based on the chosen method. |
| `split_peak_region` | `(self, signal, start_idx, end_idx, lambda_bkgd, threshold, split_metho` | Dispatcher: apply the chosen splitting method to a single peak region |
| `_split_no_split` | `(signal, start_idx, end_idx, **kwargs)` | Baseline: return the region unchanged. |
| `_split_watershed_1d` | `(signal, start_idx, end_idx, lambda_bkgd, threshold, min_valley_ratio=` | 1D Watershed peak splitting — operates directly on the raw signal |
| `_split_auto_watershed_1d` | `(signal, start_idx, end_idx, lambda_bkgd, threshold, z_limit=AUTO_Z_LI` | 1D watershed with a noise test instead of a fixed valley ratio. |
| `_apply_shared_counts` | `(time, signal, sub_regions, parts, lambda_bkgd, integration_level)` | Replace the cut totals of split particles with counts shared by fitted shapes. |
| `_particle_from_region` | `(time, signal, start_idx, end_idx, lambda_bkgd, threshold, integration` | Extract particle metrics from a single [start_idx, end_idx] sub-region. |
| `_particles_from_regions` | `(self, time, signal, regions, lambda_bkgd, threshold, integration_leve` | Particles of many regions, equal to :meth:`_particle_from_region` for each. |
| `find_particles_safe` | `(self, time, raw_signal, lambda_bkgd, threshold, min_width=3, min_cont` | Threading-safe particle detection with configurable integration method |
| `find_particles_vectorized` | `(self, time, raw_signal, lambda_bkgd, threshold, min_width=3, min_cont` | Vectorized particle detection using NumPy with configurable integration |
| `find_particles` | `(self, time, raw_signal, lambda_bkgd, threshold, min_width=3, min_cont` | Wrapper for safe particle detection. |
| `process_single_sample_safe` | `(self, main_window, sample_name)` | Threading-safe sample processing with iterative calculation. |
| `process_single_sample` | `(self, main_window, sample_name)` |  |
| `detect_peaks_with_poisson` | `(self, signal, alpha=1e-06, sample_name=None, element_key=None, method` | Detect peaks using Poisson-based methods with iterative calculation. |
| `detect_particles_incremental` | `(self, main_window)` | Incremental particle detection for changed elements only. |
| `_detect_samples` | `(self, main_window, samples_to_process)` | Detect several samples at the same time and return them in order. |
| `process_sample_incremental` | `(self, main_window, sample_name, changed_elements)` | Process only changed elements for a sample incrementally. |
| `_plan_sample` | `(self, main_window, sample_name, changed_elements)` | Collect the signals and thresholds needed to detect one sample. |
| `_find_in_sample` | `(self, plan)` | Find the particles of one planned sample; safe to run in a thread. |
| `merge_detection_results` | `(self, main_window, sample_name, new_results, changed_elements)` | Merge new detection results with existing results. |
| `update_current_sample_display` | `(self, main_window, sample_name)` | Update display for currently selected sample. |
| `apply_window_size` | `(self, signal, use_window_size, window_size)` | Apply window size limitation to signal if enabled. |
| `get_changed_elements` | `(self, main_window, sample_name)` | Determine which elements need reprocessing for a sample. |
| `process_multi_element_particles` | `(self, all_particles, time_array, sample_detected_peaks, selected_isot` | Process and identify multi-element particles. |
| `is_overlapping` | `(self, particle, multi_particle, min_overlap_percentage=75.0)` | Check if particles overlap by at least `min_overlap_percentage` percent. |
| `detect_particles` | `(self, main_window)` | Main threading-safe particle detection function. |
| `get_snr_color` | `(self, snr)` | Get color based on signal-to-noise ratio. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `erf` | `(x: float \| np.ndarray) → float \| np.ndarray` | Error function using SciPy's optimized implementation. |
| `erfinv` | `(x: float \| np.ndarray) → float \| np.ndarray` | Inverse error function using SciPy's optimized implementation. |
| `lognormal_cdf` | `(x: np.ndarray, mu: float, sigma: float) → np.ndarray` | Optimized log-normal cumulative distribution function. |
| `lognormal_quantile` | `(quantile: np.ndarray, mu: float, sigma: float) → np.ndarray` | Optimized log-normal quantile function. |
| `_poisson_pdf_numba` | `(k, lam)` | Numba-optimized Poisson probability mass function for single values. |
| `poisson_pdf` | `(k: np.ndarray, lam: float) → np.ndarray` | Optimized Poisson probability mass function. |
| `zero_trunc_quantile` | `(lam: np.ndarray \| float, y: np.ndarray \| float) → np.ndarray \| float` | Calculate zero-truncated Poisson quantile. |
| `sum_iid_lognormals` | `(n: float, mu: float, sigma: float, method: str='Fenton-Wilkinson') → ` | Sum of n identical independent log-normal distributions. |
| `_standard_quantile_scalar` | `(p)` | Optimized scalar standard normal quantile function. |
| `standard_quantile` | `(p: float \| np.ndarray) → float \| np.ndarray` | Optimized standard normal quantile function. |
| `compound_poisson_lognormal_quantile_approximation` | `(q: float, lam: float, mu: float, sigma: float) → float` | Compound Poisson log-normal quantile approximation. |
| `compound_poisson_lognormal_quantile_approximation_fast` | `(q: float, lam: float, mu: float, sigma: float) → float` | Optimized compound Poisson log-normal quantile approximation. |
| `_auto_arrival_cdfs` | `()` | Fine time grid (µs) and cumulative ion arrival of one particle for each measured shape. |
| `_several_maxima` | `(signal, starts, ends, least)` | Which events have at least two maxima, so that they might be split. |
| `_lowest_threshold` | `(threshold, starts, ends)` | Lowest value of a changing threshold within each event. |
| `events_to_split` | `(signal, starts, ends, threshold)` | Events that the watershed methods need to look at. |
| `_pairwise_sum` | `(values, first, count)` | Sum of part of an array, added in the same order as ``np.sum``. |
| `_measure_regions` | `(signal, starts, ends, threshold, level, min_points)` | Counts and highest point of many regions at once. |
| `_measure_widths` | `(signal, time, starts, ends, top, background)` | Full width at half maximum of many regions at once, in seconds. |
| `auto_valley_z` | `(peak_left, peak_right, valley, noise_factor=AUTO_NOISE_FACTOR, flicke` | Size of a valley dip in units of the noise expected there. |
| `share_counts_by_shape` | `(signal, sub_regions, lambda_bkgd, integration_level, dwell_s, noise_f` | Share the counts of a split event between its particles with fitted peak shapes. |
| `_assignments_to_regions` | `(assignments: np.ndarray, n_peaks: int, start_idx: int)` | Convert per-sample peak-index assignments to a list of contiguous |
