# `window.py`

The window that tries many clusterings at once.

---

## Classes

### `CustomClusterTestDialog` *(extends `SetupPart, QDialog`)*

Configure, run, and review a custom pipeline sweep against truth.

Setup and results are persisted on the node between openings, so closing
and reopening the dialog keeps the data until the user clears it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, host_dialog=None, particle_data=None, elements=None, node=None,` | Build the dialog and restore any saved state from the node. |
| `_get_particle_data` | `(self)` | Return particle records, resolving from the node if needed. |
| `_get_elements` | `(self)` | Return element columns, resolving from the host or data. |
| `_available_algorithms` | `(self)` | Return the algorithm keys whose cards should be shown. |
| `_build_ui` | `(self)` | Assemble the setup and results tabs. |
| `_build_results_tab` | `(self)` | Build the results tab: leaderboard, detail panel and trust table. |
| `_refresh_rank_combo` | `(self)` | Populate the ranking dropdown with the metrics valid for the mode. |
| `_run` | `(self)` | Validate the setup and start the sweep worker. |
| `_cancel` | `(self)` | Request cancellation of the running sweep. |
| `_refresh_bar` | `(self)` | Redraw the bar from the running sweep, in the same words as the clustering window. |
| `_on_progress` | `(self, done, total, msg)` | Update the progress bar from worker progress signals. |
| `_on_failed` | `(self, msg)` | Restore controls and report a sweep failure. |
| `_on_done` | `(self, payload)` | Store and display results once the sweep finishes. |
| `_show_results` | `(self, payload)` | Render the best-line summary, table and trust panel. |
| `_repopulate_table` | `(self)` | Fill the leaderboard, ranked by the chosen metric, best row lit. |
| `_populate_trust` | `(self)` | Fill the metric-trust table for the enabled internal metrics. |
| `_selected_result` | `(self)` | Return the result dict for the currently selected table row. |
| `_labels_for_row` | `(self, result)` | Re-fit one pipeline to obtain its data matrix and cluster labels. |
| `_on_row_selected` | `(self, *_args)` | Show the cluster-vs-truth breakdown for the selected pipeline. |
| `_fill_detail_table` | `(self, result, labels, data=None)` | Populate the detail table with per-cluster composition and quality. |
| `_apply_config` | `(self, result)` | Write a result's pipeline into the node's clustering config. |
| `_prepare_host_for_cluster` | `(self, result)` | Set the host's K and enable Cluster/Bootstrap without evaluation. |
| `_host_cluster` | `(self)` | Trigger the host's clustering run directly. |
| `_host_bootstrap` | `(self)` | Prepare the host data matrix and run its K-stability bootstrap. |
| `_apply_selected` | `(self)` | Apply the highlighted row and hand off to the host as chosen. |
| `_export_csv` | `(self)` | Write every attempted fit to a CSV file, failures included. |
| `_clear_data` | `(self)` | Forget saved results and clear the results view for this node. |
| `closeEvent` | `(self, event)` | Persist setup and results when the dialog closes. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `attach_to_dialog` | `(host_dialog)` | Add a 'Custom Test' button to an existing clustering dialog. |
