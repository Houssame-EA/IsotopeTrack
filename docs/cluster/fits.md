# `fits.py`

One clustering at a time: the algorithms with their settings.

---

## Classes

### `Fits`

Fits one clustering at a time and keeps what the fit leaves behind.

Attributes:
    node: The clustering node; its ``config`` holds the settings.
    fitted (dict): The fitted scikit-learn model of each algorithm.
    gmm: The last Gaussian mixture, or None.
    som (SelfOrganizingMap): The last map, or None.
    som_labels (np.ndarray): Cluster of each neuron of that map, or None.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node)` | Start without a fit. |
| `keep_fit` | `(self, name, est, data)` | Fit ``est``, remembering it so other tabs need not refit. |
| `fit_one` | `(self, name, k, data)` | Fit one algorithm on the prepared matrix and return its labels. |
| `run_som` | `(self, k, data, cfg, progress_cb=None)` | Train a SOM and cluster the resulting neuron weight vectors. |
