# `molar_ratio/window.py`

The window of the Molar Ratio figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_curve', 'Density Curve'), ('show_values', 'Values…` |
| `ONLY_SAMPLE` | `'single_sample'` |

## Classes

### `MolarRatioWindow` *(extends `PlotWindow`)*

A histogram of the ratios of every sample, in one plot or in one for each.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_draw` | `(self, config)` |  |
| `_why_empty` | `(self)` | What the user has to do to see something. |
| `_pair` | `(self, between)` | The two isotopes as the user wants them written. |
| `_draw_plot` | `(self, plot, top, ratios, edges, names=())` | Draw the histogram of one or more samples. |
| `_color_of` | `(self, name)` | The name under which the colour of a sample is kept, and the colour. |
| `_border` | `(self, color)` | The line around the bars. |
| `_draw_reference` | `(self, plot, config, log)` | Draw the line at a ratio that the user typed. |
| `_statistics` | `(self, ratios)` | The lines of the box with the statistics: of one sample, or one for each of several. |
| `_draw_axes` | `(self, plot, top, name, log, per_ml)` | Name the axes, and the sample when the plot is for one of several. |
