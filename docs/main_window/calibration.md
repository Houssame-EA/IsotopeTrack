# `calibration.py`

Opening the calibration windows from the main window.

The transport rate and the sensitivity windows are created the first time they
are asked for and kept after that. A new one is filled with the calibration
of the open project, if it has one. What the user calibrates goes to
:mod:`app.calibration`.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `open_transport_rate` | `(window)` | Open the transport rate window. |
| `_restore_transport_rate` | `(window)` | Fill the new transport rate window from the open project. |
| `_restore_methods` | `(window, dialog, state)` | Give each transport rate method what the project holds for it. |
| `open_sensitivity` | `(window)` | Open the sensitivity window, with the isotopes and results of the project. |
| `_restore_sensitivity` | `(window)` | Fill the new sensitivity window from the open project. |
| `show_information` | `(window)` | Show the results of every calibration. |
| `open_mass_fractions` | `(window)` | Open the mass fraction calculator for the selected isotopes. |
