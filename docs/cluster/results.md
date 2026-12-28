# `results.py`

Keeping the results with the project, sending them on and exporting them.

---

## Classes

### `ResultsPart`

The results: saved with the node, sent to the next node, exported.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_persist_results_to_node` | `(self, sel_k=None)` | Store the full clustering state on the workflow node so it is |
| `_restore_saved_results` | `(self)` | Restore a previously saved clustering state from the workflow |
| `_send_on` | `(self)` | Record the algorithm shown as the one sent on, and tell connected nodes. |
| `_on_output_unclassified_changed` | `(self, checked)` | Send the unclassified particles on, or leave them out. |
| `_on_output_names_changed` | `(self, _index=None)` | Rename the clusters sent on. |
| `_export_results` | `(self)` | Export the clustering results to a workbook or a JSON file. |
| `_export_results_xlsx` | `(self, path)` | Write the results as a multi-sheet Excel workbook. |
| `_export_results_json` | `(self, path)` | Write the results as a single nested JSON document. |
| `_export_methods` | `(self)` | Preview and export an auto-generated methods paragraph. |
