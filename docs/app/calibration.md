# `calibration.py`

The calibration of a project, and what is worked out again when it changes.

The values are in the window's :class:`core.model.calibration.Calibration`.
The windows in which the user calibrates are opened by
:mod:`ui.dialogs.calibration`, and give their results to :func:`take_result`.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `take_result` | `(window, method, found)` | Keep the result of a calibration window and use it. |
| `take_compounds` | `(window, found)` | Keep the compounds of the mass fraction calculator and use them. |
| `update` | `(window)` | Work out again what depends on the calibration, after any change to it. |
| `update_limits` | `(window)` | Work out the detection limits of every sample again. |
