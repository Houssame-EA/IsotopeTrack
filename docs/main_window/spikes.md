# `spikes.py`

The warning about a background that goes up or down for a moment.

---

## Constants

| Name | Value |
|------|-------|
| `SAME_WAY` | `3` |

## Classes

### `SpikeKind` *(extends `RunKind`)*

Spikes in the open sample of a main window. A short window for the background helps, only there.

Args:
    window (MainWindow): The window; held weakly.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `signals` | `(self)` | app.drift.SampleSignals: Those of the project. |
| `place` | `(self)` | str \| None: The open sample. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: One for each moment of the open sample. The button is for all of them. |
| `_show` | `(self, moment, isotope)` | Open the isotope and zoom to the moment. |
| `_change` | `(self, sample, names, on)` | Use the short window in the spikes, or take it away again. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `spike_message` | `(place, moment, isotopes, lead, **more)` | What the card says about a moment with spikes. |
| `regular` | `(found, lead, up)` | What is said when the spikes of an isotope come again and again after the same time. |
