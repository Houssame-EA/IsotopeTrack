# `som.py`

The self-organizing map.

---

## Classes

### `SelfOrganizingMap`

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, rows, cols, n_features, sigma=1.0, lr=0.5, n_iter=2000, random_` |  |
| `fit` | `(self, X, progress_cb=None, snapshot_every=0)` | Train the SOM, optionally reporting live convergence snapshots. |
| `_fit_batch` | `(self, X, progress_cb=None)` | Train in rounds that use every particle (batch SOM). |
| `map_quality` | `(self, X, chunk=2048)` | Measure how well the trained map fits ``X`` and whether it is twisted. |
| `_nearest` | `(X, w, chunk=2048)` | Return the closest neuron for every row of ``X``. |
| `linear_weights` | `(self, X)` | Lay the grid flat on the plane of the first two principal components. |
| `predict` | `(self, X)` |  |
| `get_weights` | `(self)` |  |
| `get_u_matrix` | `(self)` | Compute the U-matrix: mean Euclidean distance from each neuron to |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_principal_axes` | `(X)` | Return the mean and the first two principal axes of ``X``. |
| `som_auto_shape` | `(X)` | Choose a map's rows and columns from the data (SOM Toolbox rule). |
