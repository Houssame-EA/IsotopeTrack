# `profile.py`

The signal along the lines as a curve for each isotope that is chosen.

---

## Constants

| Name | Value |
|------|-------|
| `COLORS` | `PALETTES['IsotopeTrack']` |
| `HEADROOM` | `1.12` |

## Classes

### `AmountAxis` *(extends `pg.AxisItem`)*

An axis for amounts, with the notation of the Settings.

| Method | Signature | Description |
|--------|-----------|-------------|
| `tickStrings` | `(self, values, scale, spacing)` | The numbers at the axis. |

### `ProfilePlot` *(extends `pg.PlotWidget`)*

The curves, with the distance along the line below.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Make the plot, still empty. |
| `apply_theme` | `(self)` | Use the colours of the theme, and the font of the figures. |
| `show_layers` | `(self, shown, region)` | Draw the curves. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `profile_of` | `(values, region)` | The mean of the rows in each pixel along the lines. |
