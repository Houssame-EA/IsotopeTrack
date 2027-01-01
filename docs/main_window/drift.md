# `drift.py`

The warning about a background that goes slowly up or down during the run.

---

## Classes

### `RunDriftKind` *(extends `RunKind`)*

Slow drift inside runs. What helps depends on the window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `clear` | `(self)` | Forget everything. |
| `end` | `(self)` | Forget the runs that are gone. |

### `DriftKind` *(extends `RunDriftKind`)*

Drift in the open sample of a main window. A moving window for the background helps.

Args:
    window (MainWindow): The window; held weakly.

| Method | Signature | Description |
|--------|-----------|-------------|
| `signals` | `(self)` | app.drift.SampleSignals: Those of the project. |
| `place` | `(self)` | str \| None: The open sample. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: One for each drift of the open sample. |
| `_message` | `(self, window, sample, drift, isotopes, lead)` |  |
| `_show` | `(self, drift, isotope)` | Open the isotope and show its whole run. |
| `_change` | `(self, sample, drift, solved)` | Set the moving window, or take it away again. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `drift_message` | `(place, drift, isotopes, lead, **more)` | What the card says about a drift. |
| `and_others` | `(isotopes)` | How many isotopes there are besides the one that is named. |
| `moving_window` | `(points, seconds, solved)` | What the card says about a moving window for the background. |
