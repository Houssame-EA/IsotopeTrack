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

### `CountPlot` *(extends `Dressed, pg.PlotWidget`)*

One bar per isotope, with the standard deviation on top of it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the plot, still empty. |
| `resizeEvent` | `(self, event)` | Keep the View All button in the corner. |
| `names_now` | `(self)` | The open sample, for a title that changes with it. |
| `set_bar_meta` | `(self, meta)` | Keep where the bars are and which isotopes they show. |
| `open_plot_settings` | `(self)` | Let the user change how the plot looks. |
| `mouseDoubleClickEvent` | `(self, event)` | Let the user change the colour of a bar, or what else is under the mouse. |
| `wear_look` | `(self)` | Look as the user wants, also the bars and their error bars. |
| `refresh` | `(self)` | Show the open sample. |
| `_show_no_data` | `(self)` |  |
| `_add_bar` | `(self, place, isotope, mean, spread)` | Draw the bar of an isotope, still without its colour. |
