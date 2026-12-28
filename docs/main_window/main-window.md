# `main_window.py`

The warnings of a main window: about the open sample, looked for in all samples.

---

## Classes

### `MainWarnings` *(extends `QObject`)*

Looks for problems in the samples of a main window, and warns about them.

Attributes:
    closed (SampleClosedKind): Isotopes that the autoblanker closed.
    drift (DriftKind): Backgrounds that change.
    saturation (SaturationKind): Particles that are too high.
    board (WarningBoard): What shows them.

Args:
    window (MainWindow): The window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `is_looking` | `(self)` | bool: Whether a search goes on. |
| `look` | `(self)` | Look at all samples again, as soon as the app is not busy. |
| `look_again` | `(self)` | Look at all samples, open the card, and say so when the open sample is fine. |
| `refresh` | `(self)` | Show what is wrong with the open sample. |
| `clear` | `(self)` | Forget everything, such as when the project is closed. |
| `_take` | `(self, kind, result)` |  |
| `_end` | `(self, kind)` |  |
| `_answer` | `(self)` | Open the card, or tell that the open sample is fine. |
