# `count_plot.py`

The Count view: the mean signal of each isotope of the open sample, as bars.

---

## Constants

| Name | Value |
|------|-------|
| `NO_DATA` | `'No data — load a sample and select elements first'` |
| `BAR_WIDTH` | `0.65` |
| `CAP` | `0.12` |

## Classes

### `CountPlot` *(extends `MzBarPlotWidget`)*

One bar per isotope, with the standard deviation on top of it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the plot, still empty. |
| `refresh` | `(self)` | Show the open sample. A bar keeps the colour that the user gave it. |
| `_show_no_data` | `(self)` |  |
| `_add_bar` | `(self, place, isotope, mean, spread, color)` | Draw the bar of an isotope. |
| `_label` | `(self, names)` | Write the isotopes under their bars, and label the axes. |
