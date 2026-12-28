# `metrics.py`

The scores that tell how good a clustering is.

---

## Constants

| Name | Value |
|------|-------|
| `CVI_FUNCS` | `{'silhouette_scores': lambda d, l: float(silhouette_score…` |
| `METRIC_REGISTRY` | `{'Silhouette': {'display': 'Silhouette Score', 'key': 'si…` |
| `METRICS` | `list(METRIC_REGISTRY.keys())` |
| `METRIC_KEYS` | `{name: (spec['display'], spec['key']) for name, spec in M…` |
| `DEFAULT_METRICS` | `['Silhouette', 'Calinski-Harabasz', 'Davies-Bouldin']` |
| `METRIC_COLORS` | `{name: spec['color'] for name, spec in METRIC_REGISTRY.it…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_cluster_centroids` | `(data, labels, valid_labels)` | Compute per-cluster centroids as the arithmetic mean of member points. |
| `_xie_beni_score` | `(data, labels)` | Xie-Beni cluster validity index (lower is better). |
| `_pbm_score` | `(data, labels)` | PBM (I-index) cluster validity index (higher is better). |
| `_sdbw_score` | `(data, labels)` | S_Dbw cluster validity index (lower is better). |
| `_dunn_sym_score` | `(data, labels, max_points=2000, random_state=0)` | Dunn-Symmetric (Sym-Dunn) cluster validity index (higher is better). |
| `_c_index_score` | `(data, labels, max_points=2000, random_state=0)` | C-index cluster validity index (lower is better, bounded in ``[0, 1]``). |
