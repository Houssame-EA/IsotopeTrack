# `output.py`

What the Clustering node sends on: its particles, with each cluster acting as a sample.

Every particle leaves tagged with the cluster it was given, as its
``source_sample``, so any node behind the Clustering node (histogram,
isotopic ratio, Figure Builder, Insights, ...) works on the clusters with no
change of its own. When the node was fed more than one sample, each cluster
is split by sample, ``Cluster 1 (Al, Fe) · Sample A``, so every result
behind it still tells the samples apart. The sample a particle arrived under
is kept as ``cluster_sample``, its cluster as ``cluster``, and its replicate
as ``original_sample``. Particles the clustering left out (filtered, too
rare, noise) are sent on as ``Unclassified``, split by sample the same way.

Pure logic, no Qt dependency.

---

## Constants

| Name | Value |
|------|-------|
| `UNCLASSIFIED` | `'Unclassified'` |
| `NAME_MODES` | `{'composition': 'Cluster 4 (Al, Fe)', 'number': 'Cluster 4'}` |
| `NAME_ISOTOPES` | `2` |
| `SAMPLE_SEP` | `' · '` |
| `MAP_METHODS` | `('PCA', 't-SNE', 'UMAP')` |
| `MAP_DIMS` | `3` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `group_name` | `(cluster: str, sample: str, split: bool) → str` | The sample name a cluster's particles of one sample are sent on under. |
| `unclassified` | `(names) → list[str]` | The names among *names* holding the particles the clustering left out, split by sample or not. |
| `input_samples` | `(input_data: dict \| None, particles: list) → list[str]` | The samples the node was fed, in the order the node before it lists them. |
| `_meta_for` | `(meta: dict, sample: str, alone: bool)` | A sample's concentration metadata. |
| `result_for` | `(state: dict \| None, algorithm: str='') → tuple[str, np.ndarray] \| Non` | The algorithm whose clusters are sent on, and its label of every clustered particle. |
| `matches` | `(state: dict, particles: list) → bool` | Whether a saved clustering still belongs to these particles. |
| `_symbol` | `(label: str) → str` | The element of an isotope label: ``27Al`` → ``Al``. |
| `cluster_names` | `(particles: list, rows: np.ndarray, labels: np.ndarray, mode: str) → d` | The name of every cluster, from its number and, by default, its main isotopes. |
| `reduction_info` | `(method: str \| None, model=None, features: list \| None=None) → dict \| ` | What the clustering's own reduction can show, recorded when it ran. |
| `tree_info` | `(estimator, linkage: str='ward') → dict \| None` | The top of the tree a hierarchical clustering built, read from its fit. |
| `cluster_views` | `(state: dict, algorithm: str, rows: np.ndarray, names: dict, kept: np.` | The map and the tree of the clustering, as the node computed them. |
| `cluster_output` | `(input_data: dict \| None, state: dict \| None, config: dict \| None) → d` | The data the Clustering node sends on, or ``None`` before a clustering matches its input. |
