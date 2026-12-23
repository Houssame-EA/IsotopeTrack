# `eta.py`

Time estimates for clustering work, shown in the one clustering progress bar.

Before a run, the time comes from curves measured on the app's own code:
``logs/bench_cluster_scaling.py`` (every algorithm with default settings,
2,000 to 128,000 synthetic spICP-ToF-MS compositions, 54 elements, CLR,
Python 3.13, results in ``logs/cluster_scaling_results_py313.csv``) and the
``[TIMING]`` lines the app logged for t-SNE and UMAP on real data. Each curve is
``seconds = t_ref * (n / n_ref) ** b``, fitted on the runs of 16,000 particles
and more where there were at least two.

Real data and settings rarely match the benchmark, so every finished fit
teaches a correction factor for its algorithm (:func:`learn`), kept between
sessions. While a run is going, the pace of the work already done takes over
from the prediction (:class:`Progress`).

Two curves are not measured and are only starting points until the app has
learned them: Spectral (one benchmark size, 2,000 particles, quadratic growth
assumed) and the silhouette score of ① Evaluate K (quadratic in particles).

---

## Constants

| Name | Value |
|------|-------|
| `CURVES` | `{'K-Means': (128000, 0.273, 0.56), 'MiniBatch K-Means': (…` |
| `DEFAULT_CURVE` | `(10000, 0.5, 1.0)` |
| `DEFAULT_METRIC_CURVE` | `(35000, 0.05, 1.0)` |
| `SETTINGS_KEY` | `'cluster/eta_factors'` |
| `LEARN_RATE` | `0.5` |
| `FACTOR_LIMITS` | `(0.02, 50.0)` |
| `MIN_PACE_SECONDS` | `1.5` |
| `MIN_PACE_FRACTION` | `0.02` |
| `_COUNT` | `re.compile('(\\d+)\\s*/\\s*(\\d+)')` |

## Classes

### `Progress`

One running job: what it is, how far it got and how long is left.

The work done is a fraction from 0 to 1, reported by the job. The time
left blends the prediction made before the start with the pace of the work
done so far, trusting the pace more as the job advances. The pace is taken
at the last report and counts down from there, so a long step does not make
the time left grow; once it runs out, the bar says the job is taking
longer than expected. A job that
reports its progress in coarse steps, such as one long fit, still shows a
moving bar: the bar follows the elapsed share of the expected time.

Args:
    label (str): What is running, for example ``"② Cluster"``.
    prior (float or None): Seconds expected before the start.
    show_detail (bool): Show the job's messages, such as ``Fitting
        HDBSCAN``; jobs whose messages only repeat a count leave it off.
    clock (callable): Time source, replaceable in tests.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, label, prior=None, show_detail=True, clock=time.monotonic)` |  |
| `elapsed` | `(self)` | Seconds since the job started. |
| `report` | `(self, fraction, message=None, count=None)` | Record the job's own progress and message. |
| `remaining` | `(self)` | Seconds left, ``None`` while there is nothing to go on, or ``-1`` past the prediction. |
| `fraction` | `(self)` | Share of the bar to fill, never going backwards. |
| `text` | `(self)` | The bar's one line: what · done · elapsed · time left. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings` | `()` | Return the app's QSettings, or None outside a Qt application. |
| `_load` | `()` | Return the learned correction factors, reading them once from settings. |
| `_save` | `()` | Write the learned correction factors back to settings. |
| `curve_seconds` | `(key, n)` | Seconds the benchmark curve predicts for ``key`` on ``n`` particles. |
| `predict` | `(key, n)` | Seconds expected for ``key`` on ``n`` particles, with the learned correction. |
| `learn` | `(key, n, seconds)` | Teach the estimate how long ``key`` really took on ``n`` particles. |
| `cluster_plan` | `(algos, n, dim_reduction='None', prepare=True)` | Stages of a ② Cluster run with the seconds each is expected to take. |
| `plan_seconds` | `(plan)` | Total seconds of a plan from :func:`cluster_plan`. |
| `_short` | `(seconds)` | Round a remaining time to a step that does not flicker. |
| `clock_text` | `(seconds)` | Elapsed time as ``m:ss`` or ``h:mm:ss``. |
| `left_text` | `(seconds)` | Remaining time as shown in the bar, for example ``about 0:40 left``. |
| `rough_text` | `(seconds)` | A duration said before anything runs, for example ``about 1 min``. |
