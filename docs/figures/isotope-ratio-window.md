# `isotope_ratio/window.py`

The window of the Isotope Ratio figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_confidence_intervals', 'Poisson 95% CI'), ('show_…` |
| `LINES` | `{'natural': ('Natural', '#0F766E', 'dash'), 'standard': (…` |

## Classes

### `IsotopeRatioWindow` *(extends `PlotWindow`)*

The ratio of two isotopes in each particle, against the amount of an isotope in it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_settings_window` | `(self, scope)` |  |
| `_measured_isotopes` | `(self)` | All isotopes that are chosen in the main window. |
| `_settings_changed` | `(self)` | Keep the reference ratios for version 1.15, which reads them from the project. |
| `_fill_menu` | `(self, menu, place)` |  |
| `_draw` | `(self, config)` |  |
| `_why_empty` | `(self)` | What the user has to do to see something. |
| `_name` | `(self, isotope)` | An isotope as the user wants it written. |
| `_pair` | `(self, between)` | The two isotopes as the user wants them written. |
| `_name_with_data` | `(self, isotope)` | An isotope with the kind of data that is shown of it. |
| `_color_of` | `(self, sample)` | The colour of a sample, and what it is kept as. |
| `_entries` | `(self, shown)` | The entries of the legend above the plot: the samples and the reference lines. |
| `_line_entries` | `(lines)` | The entries of the legend for reference lines, with their ratios. |
| `_draw_sample` | `(self, plot, sample, scale)` | Draw the ratios of one of several samples in a plot of its own. |
| `_draw_ratios` | `(self, plot, shown, scale, key, alone=None)` | Draw the ratios of one or more samples. |
| `_place` | `(self, ratio)` | Where a ratio stands on the y axis. |
| `_draw_expected` | `(self, plot, ratios, color, log_x)` | Draw where 95 % of the ratios are expected from the counting statistics. |
| `_reference_lines` | `(self, shown, alone)` | The ratios that have a line. |
| `_draw_axes` | `(self, plot, key, alone)` | Name the axes, draw the detection limit and set how far the axes go. |
| `_export_table` | `(self)` | A row for each particle: its ratio, what stands on the x axis, and all its isotopes. |
