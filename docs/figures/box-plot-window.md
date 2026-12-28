# `box_plot/window.py`

The window of the Box Plot figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_mean', 'Show Mean'), ('show_median', 'Show Median…` |
| `GROUP` | `0.86` |
| `LEAST_BOX` | `9` |
| `DIGITS` | `{'Mass': 2, 'Moles': 4}` |

## Classes

### `BoxPlotWindow` *(extends `PlotWindow`)*

Boxes, violins, dots or bars for the isotopes of one or several samples.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_settings_window` | `(self, scope)` |  |
| `_layout` | `(self)` | How the samples are shown, or None for a single one. |
| `_fill_menu` | `(self, menu, place)` |  |
| `_draw` | `(self, config)` |  |
| `_shown_of` | `(self, values)` | What is shown of the values of a sample; isotopes with too few values are left out. |
| `_isotopes` | `(self)` | The isotopes of all samples, by mass. |
| `_in_chosen_order` | `(self, values)` | The isotopes in the order that the user chose; ascending and descending go by the median. |
| `_names_of` | `(self, isotopes)` | What the isotopes are called in the figure. |
| `_draw_only_sample` | `(self)` | Draw a box for each isotope of the only sample. |
| `_draw_by_sample` | `(self)` | Draw a plot for each sample, with a box for each isotope. |
| `_draw_isotopes` | `(self, plot, top, sample, order)` | Draw a box for each isotope of a sample. |
| `_draw_by_isotope` | `(self)` | Draw a plot for each isotope, with a box for each sample. |
| `_draw_side_by_side` | `(self)` | Draw one plot with a group of boxes for each isotope: one box for each sample. |
| `_draw_boxes` | `(self, plot, top, boxes, key, title, below, statistics=None, places=No` | Draw the boxes of a plot, with the axes and what is drawn over them. |
| `_draw_band` | `(self, plot, values, log)` | Shade the region that the user chose; the statistics are those of the values as they stand on the axis. |
| `_statistics` | `(self, groups)` | The lines of the box with the statistics: one for each name. |
