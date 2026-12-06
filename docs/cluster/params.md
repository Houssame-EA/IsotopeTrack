# `params.py`

The one list of clustering parameters every part of the app offers.

② Cluster reads these settings from the node configuration, the Settings
dialog edits them, the ③ Clusters side panel edits them too, and the custom
sweep varies them. They used to be described in three places; the side panel's
copy had drifted, showing defaults ② Cluster never used and offering options
it could not run. Every parameter is now described once, here: its
configuration key, the label the Settings dialog shows, the default ② Cluster
uses when the key is unset, its range, decimals and step, and its options.

The side panel is built from :func:`panel_params`. The Settings dialog keeps its
own hand-built form, and ``tests/test_cluster_param_sync.py`` fails if that form,
the defaults ② Cluster actually fits with, the sweep's options or the panel ever
differ from this list.

---

## Constants

| Name | Value |
|------|-------|
| `METRIC_OPTIONS` | `['euclidean', 'manhattan', 'cosine', 'chebyshev', 'canber…` |
| `METRIC_ALIASES` | `{'l1': 'manhattan', 'l2': 'euclidean'}` |
| `ON_OFF` | `['off', 'on']` |
| `SPECTRAL_AFFINITY_OPTIONS` | `['rbf', 'nearest_neighbors']` |
| `SOM_FINAL_ALGO_OPTIONS` | `['Hierarchical (Ward)', 'Hierarchical (Average)', 'Hierar…` |
| `K_LABELS` | `{'K-Means': 'Clusters (k)', 'MiniBatch K-Means': 'Cluster…` |
| `K_RANGE` | `(2, 100)` |
| `ALGO_SETTINGS` | `{'K-Means': [_int('n_init', 'kmeans_n_init', 'n_init', 10…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_int` | `(key, cfg, label, default, lo, hi, step=1, **extra)` | Describe an integer parameter. |
| `_float` | `(key, cfg, label, default, lo, hi, step, decimals, **extra)` | Describe a floating-point parameter. |
| `_choice` | `(key, cfg, label, default, options, **extra)` | Describe a parameter chosen from a list. |
| `_bool` | `(key, cfg, label, default, **extra)` | Describe an on/off parameter. |
| `defaults` | `()` | Return the default of every parameter, keyed by configuration key. |
| `panel_params` | `(algo)` | Return the side-panel specs for ``algo``: the cluster count, then every parameter. |
