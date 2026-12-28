# `closed.py`

Finding the times that the autoblanker closed, in the runs of a project or of a calibration.

---

## Classes

### `ClosedSearch`

Goes through runs in small steps, as :class:`app.drift.DriftSearch` does.

| Method | Signature | Description |
|--------|-----------|-------------|
| `run` | `(self, source)` | Look at every run. The one that is open always comes next. |
| `forget` | `(self)` | Nothing is remembered. |
