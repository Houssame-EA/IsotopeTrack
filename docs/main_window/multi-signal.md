# `multi_signal.py`

The window in which signals of several isotopes and samples are chosen, to look at them together.

---

## Constants

| Name | Value |
|------|-------|
| `SAMPLE_COLORS` | `('#1f77b4', '#d62728', '#2ca02c', '#ff7f0e', '#9467bd', '…` |
| `ISOTOPE_COLORS` | `('#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '…` |
| `FEW` | `8` |

## Classes

### `MultiSignalDialog` *(extends `QDialog`)*

Asks which samples and isotopes are shown together, and in which colours.

One sample is drawn in the colours of the isotopes. Several samples are
drawn in their own colours, from dark to light for one isotope after the
other.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, before=None)` | Build the window. |
| `_apply_theme` | `(self, *_)` |  |
| `_update` | `(self)` | Say what will be drawn, and in which colours. |
| `keyPressEvent` | `(self, event)` | Show the signals with Enter, also while a list has the focus. |
| `choice` | `(self)` | What was chosen, to start with it the next time. |
| `signals` | `(self)` | The signals to draw. |
