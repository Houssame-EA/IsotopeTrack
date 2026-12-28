# `clustering.py`

Running the clustering, with the button or while the number of clusters is dragged.

---

## Classes

### `ClusteringPart`

The clustering step and the slider with the number of clusters.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_run_clustering` | `(self)` | Launch the clustering pipeline on a background worker thread. |
| `_on_cluster_decision` | `(self, entries)` | Show the memory notice and pass the answer back to the waiting worker. |
| `_on_cluster_cancelled` | `(self)` | Report that the user cancelled at the memory notice. |
| `_on_cluster_progress` | `(self, pct, message)` | Update the progress bar and status text from worker signals. |
| `_on_cluster_done` | `(self, payload)` | Finalise clustering results on the main thread and draw all figures. |
| `_stamp_fit` | `(self, data, sel_k)` | Record what this clustering run fitted, so other tabs can reuse it. |
| `_on_cluster_failed` | `(self, message)` | Report a worker-thread failure to the user. |
| `_on_cluster_thread_finished` | `(self)` | Clean up after the worker thread terminates (success or failure). |
| `_characterise` | `(self, elements)` | Describe the clusters of the last clustering and name them. |
| `_rebuild_display_labels` | `(self)` | Name the clusters again, after a clustering or a display setting. |
| `_update_live_k_availability` | `(self)` | Enable or disable the Live checkbox based on the current algorithm. |
| `_on_k_combo_changed` | `(self, text)` | Sync the slider to the combo when the combo changes. |
| `_on_k_slider_changed` | `(self, k)` | Sync the combo to the slider and, if live mode is on, schedule a recut. |
| `_do_live_k` | `(self)` | Recompute clustering for the current slider K on the main thread. |
