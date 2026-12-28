# `fitter.py`

The clustering of a node: its data, the fits, the scores and what the clusters are made of.

---

## Classes

### `Fitter` *(extends `Fits`)*

Prepares the particles, clusters them and scores the clusterings, without a window.

The clustering window owns one. Long fits run in a helper process (see
:mod:`results.cluster.helper`), so Stop ends them at once.

Attributes:
    matrix (np.ndarray): The prepared data that is clustered, or None.
    raw (np.ndarray): The same particles before scaling, or None.
    kept_elements (list[str]): Columns of ``raw``.
    samples (np.ndarray): Sample of each row, or None.
    rows (np.ndarray): Position of each row in the particles of the node.
    reduction (dict): What the reduction found, or None.
    stop_event (threading.Event): Set when Stop was pressed.
    stop_raises (bool): The running job stops between two fits.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node)` | Start without data. |
| `forget_data` | `(self)` | Prepare the data again next time, after a changed setting. |
| `is_multi` | `(self)` | Return whether the node got several samples. |
| `elements` | `(self)` | Return the isotopes chosen on the canvas, sorted by mass. |
| `particle_count` | `(self)` | Number of particles the next run will cluster, as far as is known. |
| `scaled_matrix` | `(self, elements)` | Build the filtered, scaled particle matrix, before any reduction. |
| `prepare` | `(self, elements)` | Prepare data matrix — identical logic to original. |
| `predicted_som_shape` | `(self)` | Return ``(rows, cols, n_particles)`` an Auto map gets, or None. |
| `k_rule` | `(self)` | Return the node's K selection rule, one of :data:`K_RULE_OPTIONS`. |
| `live_k_supported` | `(self)` | Return whether the current algorithm supports live K dragging. |
| `eval_seconds` | `(self, algos, metric_names, n, include_prepare)` | Seconds one pass of ① Evaluate K is expected to take. |
| `assign_metric` | `(self, algo)` | Distance used to give unsampled particles their nearest sampled particle's cluster. |
| `memory_plan` | `(self, algos, data)` | List the enabled algorithms that cannot fit in memory for ``data``. |
| `helper_here` | `(self)` | The helper process of the job running on this thread, if any. |
| `drop_helper` | `(self, exc)` | Fall back to fitting in the app when the helper fails. |
| `run_with_helper` | `(self, job)` | Run a clustering job on this thread with its own helper process. |
| `arm_stop` | `(self, raises)` | Arm the Stop button for a job that is about to start. |
| `check_stop` | `(self)` | Stop the running ② Cluster or ① Evaluate K if the user pressed Stop. |
| `fit_where_stoppable` | `(self, name, k, data)` | Fit in the job's helper process, so Stop ends it at once. |
| `som_where_stoppable` | `(self, k, data, cfg)` | Train the SOM in the job's helper process, so Stop ends it at once. |
| `embed_where_stoppable` | `(self, xs, projection, n_dims, params)` | Compute a ③ Clusters display projection in the job's helper process. |
| `reduce_where_stoppable` | `(self, method, matrix, params, fitted)` | Run the t-SNE, UMAP or PCA step in the job's helper process. |
| `timed_metric` | `(self, key, data, labels)` | Compute one validity index, in the job's helper when there is one, and time it. |
| `run_algo` | `(self, name, k, data)` | Fit one algorithm and teach the time estimate how long it took. |
| `recut_tree` | `(self, data, k, cfg)` | Cut a cached hierarchical linkage tree at K clusters. |
| `evaluate` | `(self, data, *, enabled_algos=None, enabled_metrics=None, min_k=None, ` | Run the full algorithm × K × metric sweep on ``data`` once. |
| `evaluate_per_sample` | `(self, data)` | Run the evaluation sweep independently on each sample's particles. |
| `pick_per_metric` | `(self, eval_results)` | Reduce an eval-results dict to ``{metric: K}`` using vote+tiebreak. |
| `describe` | `(self, results, elements)` | Describe every cluster: its element statistics, composition and samples. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `filter_rare_particle_types` | `(matrix, sample_labels, original_indices, min_count)` | Remove particles whose elemental signature occurs fewer than min_count times. |
| `describe_clusters` | `(labels, values, elements, names, codes)` | Statistics of every cluster of one clustering. |
