# `run.py`

Trying many clusterings and comparing each with what is known of the samples.

---

## Constants

| Name | Value |
|------|-------|
| `SOM_QUALITY_COLS` | `('SOM QE', 'SOM TE')` |

## Classes

### `HelperRunner`

Run a sweep's fits, reductions and indices in a helper process.

Pressing Stop ends the one in progress at once (it raises
:class:`results.cluster.helper.StopRequested`), and :func:`run_sweep`
returns everything finished before it. A SOM fit uses the clustering
window's own SOM there, started from the window's settings; without them,
or when the helper cannot run, the work happens in the app.

Args:
    helper (results.cluster.helper.Helper): The helper process.
    stop_event (threading.Event): Set by Stop.
    host_config (dict or None): The clustering window's settings, for SOM.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, helper, stop_event, host_config=None)` |  |
| `_failed` | `(self, exc)` | Stop using a helper that failed; later work runs in the app. |
| `fit` | `(self, algo, params, data, som_runner=None, capture=None)` | Fit one pipeline, as :func:`run_algorithm` would. |
| `reduce` | `(self, method, matrix, params, random_state)` | Reduce a matrix, as :func:`apply_reduction` would. |
| `score` | `(self, key, data, labels)` | One validity index on the non-noise particles. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `run_sweep` | `(particle_data, elements, components, *, data_types, scalings, dim_red` | Run the full pipeline grid and score every result against ground truth. |
