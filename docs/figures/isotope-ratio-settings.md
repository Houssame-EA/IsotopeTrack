# `isotope_ratio/settings.py`

The settings of the Isotope Ratio figure.

---

## Constants

| Name | Value |
|------|-------|
| `CORRECTION` | `'correction'` |

## Classes

### `IsotopeRatioSettings` *(extends `SettingsWindow`)*

What the Isotope Ratio figure shows and how it looks.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, input_data, parent=None, scope=QUANTITIES, all_isotopes` | Make the window. |
| `_add_boxes` | `(self)` |  |
| `_add_format_boxes` | `(self)` |  |
| `_add_quantity_boxes` | `(self)` |  |

### `CorrectionBox`

The correction for mass bias, with the reference of every measured sample.

Args:
    config (dict): The settings of the figure.
    input_data (dict | None): The particles that the figure shows.
    all_isotopes (list[str]): The isotopes that can be the reference.
    windows (list): The main windows, for the signals of the samples.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, input_data, all_isotopes, windows)` |  |
| `build` | `(self)` | Make the box; the reference of an older project is typed in. |
| `_measured` | `(self)` | The measured samples behind the particles, and the plotted ones that are several of them. |
| `collect` | `(self)` | The setup, which takes the place of the settings of an older project. |
