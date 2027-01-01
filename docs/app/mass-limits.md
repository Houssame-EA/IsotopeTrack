# `mass_limits.py`

The limits that follow from the mass, for the samples of a window, see :mod:`core.checks.mass_curve`.

---

## Constants

| Name | Value |
|------|-------|
| `SAME_POINTS` | `5000` |

## Classes

### `MassLimits`

The curve of each sample, from the elements that show their own limit in it.

Args:
    window (MainWindow): The window; held weakly.
    measured (app.linear_limits.LinearLimits): The limits that were found.

Attributes:
    shapes (dict[str, dict]): The shapes of the curve that this project uses, by
        instrument; without one it is the shape of the app.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, measured)` |  |
| `form` | `(self, sample)` | The shape of the curve for a sample. |
| `why_not` | `(self, sample)` | Why the curve is not used for a sample. |
| `curve` | `(self, sample)` | The curve of a sample. |
| `limit` | `(self, curve, sample, name, exactly=False)` | The limit of an isotope as the filter needs it. |
| `forget` | `(self)` | Forget the backgrounds, such as when the project is closed. |
| `_background` | `(self, sample, name)` |  |
