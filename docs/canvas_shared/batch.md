# `batch.py`

The Batch Windows node, which takes the samples of several main windows.

---

## Classes

### `BatchSampleSelectorNode` *(extends `SharesParticles, WorkflowNode`)*

Combines the samples of several main windows into one batch.

Each window contributes a *part* (its samples, particles and means,
labelled ``W<n> (<project>)``). When a selected window is closed, its
last part is kept so the batch and everything downstream keep their data;
the dialog lists it as a closed window, and it leaves the batch only when
the user unticks or removes it. A batch reopened from a saved project is
split back into one kept part per window in the same way.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `_window_part` | `(w, before=None)` | Samples, particles and means one live window adds to the batch. |
| `split_snapshot` | `(snap)` | Split a saved batch output into one kept part per source window. |
| `_is_open` | `(w)` | Whether a window is still an open main window. |
| `_sync_closed` | `(self)` | Keep the data of selected windows that have been closed since. |
| `kept_parts` | `(self)` | Parts kept from closed windows or a saved project, by window label. |
| `has_data` | `(self)` | Whether the batch holds any window, open or kept. |
| `apply_selection` | `(self, windows, kept_labels)` | Use these open windows plus the kept parts named in *kept_labels*. |
| `get_output_data` | `(self)` | Combined dataset of the open windows and the kept closed windows. |
| `configure` | `(self, parent_window)` | Open the window selector. The amounts of the chosen windows are worked out with their calibration of now. |
