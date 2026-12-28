# `concentration/window.py`

The window of the Concentration figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('log_scale', 'Log Scale'), ('show_individual', 'Show In…` |
| `LANES` | `0.84` |
| `VALUE_COLUMN` | `6` |

## Classes

### `ConcentrationWindow` *(extends `MatplotlibWindow`)*

A row for every isotope, with the particles as dots and their average as a circle.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_draw` | `(self, config)` |  |
| `_text` | `(self, config, rows)` | How the texts look: small enough for the height of a row. |
| `_draw_row` | `(self, axes, row, element, groups, text, kind)` | Draw the particles of every sample that hold an isotope, and their average. |
| `_column` | `(self, place, text)` | Where the averages of a sample end, in points to the right of the plot. |
| `_draw_axes` | `(self, axes, shown, text)` | Name the isotopes and the quantity. |
| `_draw_names` | `(self, axes, groups, text)` | Name the sample, or show the colour of each above the plot and above its averages. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `amount_text` | `(amount, kind=None)` | An average as it is written next to the plot, with three or four digits. |
