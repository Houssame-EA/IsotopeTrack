# `histogram/window.py`

The window of the Histogram figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_curve', 'Density Curve'), ('show_stats', 'Statist…` |
| `ALL_SAMPLES` | `'#4B5563'` |
| `MOST_LABELS` | `4` |
| `DIGITS` | `{'Mass': 2, 'Moles': 4, 'Diameter': 1}` |

## Classes

### `Series`

Values whose bars have one colour: those of an isotope in a sample, or all those of a sample.

Attributes:
    key (str): The isotope or the sample.
    name (str): What it is called in the figure, as HTML.
    color (str): Its colour.
    values (numpy.ndarray): The values.
    factor (float): What one particle counts for.
    hidden (bool): Whether the user has hidden it with a click on the legend.

### `HistogramWindow` *(extends `PlotWindow`)*

A histogram of each isotope, or of each sample in one plot for all of them.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_settings_window` | `(self, scope)` |  |
| `_value` | `(self, key)` | A setting; a histogram of one isotope alone has a line at its median unless the user turns it off. |
| `_set` | `(self, key, value)` |  |
| `_one_series` | `(self)` | Whether every plot shows one isotope. |
| `_together` | `(self)` | Whether one plot shows all samples. |
| `_fill_menu` | `(self, menu, place)` |  |
| `_add_plot_action` | `(self, menu, plot, sample)` | Add what the plot that was clicked offers: a window with a histogram for each isotope of its sample. |
| `_decompose` | `(self, sample)` | Show a histogram for each isotope of a sample in a window with settings of its own. |
| `_draw` | `(self, config)` |  |
| `_add_isotope_legend` | `(self, found)` | Add one legend for the plots of all samples. |
| `_write_info` | `(self, found)` | Write how many values the figure shows. |
| `_per_ml` | `(self)` | Whether the bars show particles per mL. |
| `_factor` | `(self, sample)` | What one particle of a sample counts for. |
| `_isotope_series` | `(self, sample, values)` | The values of each isotope of a sample. |
| `_draw_sample` | `(self, plot, top, sample, values)` | Draw a histogram of each isotope of a sample. |
| `_draw_samples` | `(self, plot, top, found)` | Draw a histogram of each sample, with the values of all its isotopes. |
| `_draw_series` | `(self, plot, top, series, kind, limits_shown, key, title='')` | Draw the histograms of a plot. |
| `_edges` | `(self, values, log)` | The edges of the bins, which are the same for all series of a plot. |
| `_draw_marks` | `(self, plot, top, shown, edges, log)` | Draw the curve, and the statistics of all values together. |
| `_draw_limits` | `(self, plot, found, series, log)` | Draw a line at the detection limit of each isotope, from the lowest. |
| `_draw_axes` | `(self, plot, top, values, drawn, key, title)` | Name the axes and set how far they go. |
| `_statistics` | `(self, series)` | The lines of the box with the statistics: one for each series. |
| `_export_table` | `(self)` | A row for every value. |

### `DecompositionWindow` *(extends `HistogramWindow`)*

A histogram for each isotope of one sample, with settings of its own.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_one_series` | `(self)` |  |
| `_add_plot_action` | `(self, menu, plot, isotope)` | Add the export of the plot that was clicked. |
| `_draw` | `(self, config)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `sample_alone` | `(input_data, sample)` | The particles of one sample, as a node gives them that has one sample. |
