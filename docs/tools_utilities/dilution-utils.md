# `dilution_utils.py`

Dilution factor UI: the per-sample editor dialog and the one-time prompt.

The underlying calculations (dilution detection, effective volume,
particles/mL, etc.) live in ``utils/dilution.py``. This module only builds
the Qt dialogs and menu hints.

---

## Classes

### `DilutionFactorDialog` *(extends `QDialog`)*

The dilution of every sample of a main window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, main_window, sample_names)` | Build the dialog. |
| `_save` | `(self)` | Store the dilutions and update the open canvases. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `open_dilution_factor_dialog` | `(window)` | Open the per sample dilution factor editor for a window. |
| `dilutions_changed` | `(window, samples)` | Update the open canvases after the dilution of some samples was changed. |
| `maybe_prompt_dilution` | `(window)` | Show a one time prompt inviting dilution correction of particles per mL. |
| `highlight_tools_menu` | `(window)` | Briefly animate the Tools menu to indicate where dilution is entered. |
