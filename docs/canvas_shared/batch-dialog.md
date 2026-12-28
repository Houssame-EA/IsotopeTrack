# `batch_dialog.py`

The window of the Batch Windows node.

---

## Classes

### `BatchSampleSelectorDialog` *(extends `QDialog`)*

Pick the windows of a batch.

Open windows are listed with a checkbox. Windows that were in the batch
and have been closed (or come from a saved project) are listed after them
as "window closed · data kept", ticked, with a Remove button; their data
stays in the batch until they are unticked or removed.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window, previously_selected=None, kept_parts=None)` |  |
| `_restyle_base` | `(self)` | Re-apply the dialog's base stylesheet after a theme switch. |
| `_part_counts` | `(part)` |  |
| `_build` | `(self)` |  |
| `_all_checkboxes` | `(self)` |  |
| `_on_ticked` | `(self, cb)` | Ticking a window unticks the other windows of the same project. |
| `_mark_duplicates` | `(self)` | Tooltip on windows that share a project with another listed window. |
| `_resolve_initial_duplicates` | `(self)` | If two windows of one project start ticked, keep the open one. |
| `_remove_kept` | `(self, label)` | Drop a closed window from the list; it leaves the batch on OK. |
| `_preview` | `(self)` |  |
| `get_selection` | `(self)` | Return ``(open windows ticked, labels of kept windows still ticked)``. |
