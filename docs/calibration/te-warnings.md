# `te_warnings.py`

The warnings of the Transport Rate window, about the method that is shown.

---

## Classes

### `RunDrift` *(extends `CalibrationDrift`)*

Slow drift inside the particle samples and the ionic standards of the method that is shown.

The background of a particle sample can be followed by a moving window, as
in the main window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_runs` | `(self)` |  |
| `signals` | `(self)` | RunSignals: The chosen isotope in every run. |
| `place` | `(self)` | QWidget: The method that is shown. |
| `run_of` | `(self, key)` | Run \| None: The one with this key. |
| `show` | `(self, key, isotope)` | Show the signal of a run. |
| `changed` | `(self, key)` | Use a run again, after a time range was left out or taken back. |
| `solution` | `(self, key, drift)` | dict: See :meth:`CalibrationDrift.solution`. |
| `_change` | `(self, key, points, now, solved)` | Set the moving window of a sample, or take it away again. |
| `use_settings` | `(self, key, settings)` | Change the detection settings of a particle sample. |

### `RunSpikes` *(extends `CalibrationSpikes`)*

Spikes inside the particle samples and the ionic standards of the method that is shown.

In a particle sample the background can follow them with a short window, as in the main window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `matters` | `(self, key, moment)` | bool: Whether a spike changes what is worked out from the run. |
| `solution` | `(self, key, moment)` | dict: See :meth:`CalibrationSpikes.solution`. |

### `RunsClosed` *(extends `CalibrationClosed`)*

The closed times in the particle samples and the standards of the method that is shown.

### `MassNotLinear` *(extends `NotLinearKind`)*

Ionic standards and particle sizes of the mass method that are not on the line of the others.

| Method | Signature | Description |
|--------|-----------|-------------|
| `place` | `(self)` | tuple[QWidget, Isotope \| None]: The method that is shown, and its isotope. |
| `lines` | `(self)` | Iterable[Points]: The line of the standards, and the one of the particles. |
| `place_of` | `(self, key)` | str: Name of the standard, or what the sizes are from. |
| `effect` | `(self, isotope, key)` | tuple[float, float, float] \| None: See :meth:`NotLinearKind.effect`. |
| `show` | `(self, isotope, key)` | Show the line of the standards, or the one of the particles. |
| `is_left_out` | `(self, isotope, key)` | bool: Whether a point is left out. |
| `leave_out` | `(self, isotopes, key, out)` | Leave a point out of its line, or take it back. The transport rate is calculated again. |

### `TransportWarnings` *(extends `CalibrationWarnings`)*

The warnings of the Transport Rate window.

Args:
    window (TransportRateCalibrationWindow): The window.
    toolbar (QWidget): Its toolbar.
    add_button (callable): Puts a button into the toolbar.
    behind (QWidget): What fills the window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, toolbar, add_button, behind)` |  |
