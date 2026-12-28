# `stability.py`

How sure the number of clusters is, and how stable each cluster is.

---

## Classes

### `StabilityPart`

The two checks that repeat the clustering on drawn particles.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_run_bootstrap` | `(self)` | Launch the K-stability bootstrap on a background worker thread. |
| `_on_bootstrap_done` | `(self, payload)` | Apply bootstrap stability results on the main thread. |
| `_on_bootstrap_failed` | `(self, message)` | Report a bootstrap-worker failure to the user. |
| `_on_bootstrap_thread_finished` | `(self)` | Restore the toolbar and progress state after the worker terminates. |
| `_cancel_bootstrap` | `(self)` | Request the running bootstrap worker to stop after the current pass. |
| `_run_stability` | `(self)` | Launch the assignment-stability bootstrap on a worker thread. |
| `_cancel_stability` | `(self)` | Request cooperative cancellation of the stability worker. |
| `_on_stability_done` | `(self, payload)` | Store stability results, persist them, and show the result window. |
| `_on_stability_failed` | `(self, message)` | Report a stability-worker failure to the user. |
| `_on_stability_thread_finished` | `(self)` | Restore the toolbar and progress state after the worker exits. |
| `_show_stability_dialog` | `(self)` | Open a window with the stability figure (Jaccard bars + histogram). |
