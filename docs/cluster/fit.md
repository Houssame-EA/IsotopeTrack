# `fit.py`

Preparing the data and fitting one clustering of the sweep.

---

## Constants

| Name | Value |
|------|-------|
| `SWEEP_SEED` | `42` |

## Classes

### `Preprocessor`

Builds and caches preprocessed matrices for the sweep.

Each ``(data_type, scaling, dim_reduction, params)`` matrix is computed once
and reused across every algorithm and cluster count, which is what keeps a large
grid tractable.  The kept-row set is fixed once from the count matrix so
ground-truth labels stay aligned across all data types.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, particle_data, elements, filter_zeros=True, tsne_random_state=4` | Initialise the cache and the fixed kept-row mask. |
| `n_rows` | `(self)` | Number of kept particles. |
| `raw_matrix` | `(self, data_type)` | Return the kept, unscaled matrix for ``data_type`` (cached). |
| `counts_matrix` | `(self)` | Return the kept count matrix used to build ground truth. |
| `_scaled` | `(self, data_type, scaling)` | Return the scaled matrix for one ``(data_type, scaling)`` (cached). |
| `matrix` | `(self, data_type, scaling, dim_reduction, params=None)` | Return the fully preprocessed matrix for one pipeline (cached). |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `zero_row_count` | `(data)` | Count rows that are zero in every column. |
| `constant_row_count` | `(data)` | Count rows whose values are identical across every column. |
| `metric_undefined` | `(name, params, data)` | Return True when the chosen metric has no defined answer on ``data``. |
| `run_algorithm` | `(name, params, data, som_runner=None, capture=None)` | Fit one algorithm with explicit ``params`` and return integer labels. |
| `make_host_som_runner` | `(fits)` | Return a function that trains a map and leaves the last map as it was. |
