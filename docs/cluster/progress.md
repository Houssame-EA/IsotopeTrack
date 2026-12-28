# `progress.py`

The line at the bottom of the window: what runs, how long it still takes, and Stop.

---

## Classes

### `ProgressPart`

The progress of the running step and the Stop button.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_start_job` | `(self, label, prior=None, show_detail=False, message=None)` | Put a new job in the toolbar bar. |
| `_end_job` | `(self, label=None)` | Take a job off the bar and return it. |
| `_set_progress` | `(self, pct)` | Set the toolbar progress bar from a 0-100 percentage. |
| `_refresh_bar` | `(self)` | Redraw the toolbar bar from the running job, or the idle estimate. |
| `_idle_text` | `(self)` | What the bar says when nothing runs: how long ② Cluster would take. |
| `_stop_current` | `(self)` | Stop whatever clustering work is running, from the one Stop button. |
| `_after_stop` | `(self)` | Tell the user the work stopped, once its thread has ended. |
