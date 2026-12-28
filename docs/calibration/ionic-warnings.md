# `ionic_warnings.py`

The warnings of the Sensitivity window.

---

## Classes

### `StandardDrift` *(extends `CalibrationDrift`)*

Drift inside the standards, and between those that were measured several times.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `signals` | `(self)` | RunSignals: The chosen isotopes in every standard. |
| `run_of` | `(self, key)` | Standard \| None: The one with this path. |
| `show` | `(self, key, isotope)` | Show the signal of an isotope in a standard. |
| `changed` | `(self, key)` | Calculate again, after a time range was left out or taken back. |
| `forget` | `(self)` | Compare the repeats again next time, because the fits changed. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: Between the repeats first, then inside the standards. |
| `_between_repeats` | `(self)` | list[ui.warnings.card.Message]: One when standards that were repeated changed. |

### `StandardsNotLinear` *(extends `NotLinearKind`)*

Standards that are not on the line of the others.

| Method | Signature | Description |
|--------|-----------|-------------|
| `lines` | `(self)` | Iterable[Points]: The line of each isotope, but not a slope typed by hand. |
| `shown` | `(self)` | str \| None: The isotope in the tab with the results. |
| `place_of` | `(self, key)` | str: Name of the standard. |
| `effect` | `(self, isotope, key)` | tuple[float, float, float] \| None: See :meth:`NotLinearKind.effect`. |
| `show` | `(self, isotope, key)` | Show the fit of an isotope. |
| `is_left_out` | `(self, isotope, key)` | bool: Whether a standard is left out for an isotope. |
| `leave_out` | `(self, isotopes, key, out)` | Leave a standard out of the fits of isotopes, or take it back. |

### `SensitivityWarnings` *(extends `CalibrationWarnings`)*

The warnings of the Sensitivity window.

Args:
    window (IonicCalibrationWindow): The window.
    toolbar (QWidget): Its toolbar.
    add_button (callable): Puts a button into the toolbar.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, toolbar, add_button)` |  |
| `refresh` | `(self)` | Show what is wrong now, because the fits changed. |
