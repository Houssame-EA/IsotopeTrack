# `bar_chart/window.py`

The window of the Element Bar Chart figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_values', 'Show Values on Bars'), ('show_box', 'Fi…` |
| `LEAST_BAR` | `9` |
| `KEYS` | `{GROUPED: 'grouped', STACKED: 'stacked', BY_SAMPLE: 'by_s…` |

## Classes

### `BarChartWindow` *(extends `PlotWindow`)*

Bars with the number of particles for each isotope and sample.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_settings_window` | `(self, scope)` |  |
| `_background` | `(self)` | The colour behind the plots; projects of version 1.15 keep it with the font. |
| `_fill_menu` | `(self, menu, place)` |  |
| `_draw` | `(self, config)` |  |
| `_write_info` | `(self)` | Write what the figure shows, and what it leaves out. |
| `_isotopes_of` | `(self, sample)` | The isotopes of a sample that are shown, in the order that the user chose. |
| `_isotopes_together` | `(self)` | The isotopes of a plot with all samples, in the order that the user chose. |
| `_names_of` | `(self, isotopes)` | What the isotopes are called in the figure. |
| `_per_ml` | `(self)` | Whether the bars show particles per mL. |
| `_numbers` | `(self, sample, isotopes)` | The number of particles of a sample with each isotope, or particles per mL. |
| `_draw_only_sample` | `(self)` | Draw a bar for each isotope of the only sample. |
| `_draw_subplots` | `(self, one_row)` | Draw a plot for each sample, with a bar for each isotope. |
| `_draw_grouped` | `(self)` | Draw the bars of all samples next to each other, for each isotope. |
| `_draw_by_sample` | `(self)` | Draw the bars of all isotopes next to each other, for each sample. |
| `_draw_beside` | `(self, isotopes, samples, kind, key)` | Draw bars next to each other, in one colour for each sample or for each isotope. |
| `_entries` | `(self, names, kind)` | The entries of the legend for samples or isotopes. |
| `_draw_stacked` | `(self)` | Draw the bars of all samples on each other, for each isotope, with the total above them. |
| `_finish` | `(self, plot, top, key, places, numbers, width, names, title='', below=` | Write the numbers above the bars and the names at the axes, and set how far the axes go. |
| `_export_table` | `(self)` | A row for each isotope in each sample, without those that are hidden. |
