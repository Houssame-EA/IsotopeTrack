# `plot_window.py`

The window of a figure that is drawn with pyqtgraph.

---

## Constants

| Name | Value |
|------|-------|
| `FREE_RANGES` | `('auto_x', 'auto_y')` |
| `MOST_COLUMNS` | `4` |
| `MOST_MISSING` | `3` |
| `LEAST_NAME` | `22` |
| `BESIDE` | `90` |

## Classes

### `PlotWindow` *(extends `FigureWindow`)*

A figure window whose plots are drawn with pyqtgraph, on ``pw``.

:meth:`_draw` adds the plots to the empty drawing area with
:meth:`_add_plot` and :meth:`_add_sample_plots`. When there is nothing to
show, it writes why with :meth:`_show_message`.

A click on the legend can hide samples or isotopes. The names of those that
are hidden stand in ``hidden``; they are forgotten when the window closes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node, parent_window=None)` |  |
| `_build_canvas` | `(self)` |  |
| `_make_canvas` | `(self)` | Make the widget that holds the plots. |
| `_drawing` | `(self)` |  |
| `_refresh` | `(self)` |  |
| `_background` | `(self)` | The colour behind the plots. |
| `_show_message` | `(self, text, plot=None)` | Write a text in the middle of an empty plot. |
| `_hide_plot_menus` | `(self)` | Turn off the menus that pyqtgraph gives every plot; the figure has one of its own. |
| `_add_plot` | `(self, draw, about=None, row=0, column=0, cut=True, names=None)` | Add a plot, or one for each part of the y axis when a part is left out of it. |
| `_add_plots` | `(self, names, draw, one_row=False, one_scale=False, cut=True, below=No` | Add a plot for each sample or isotope, all with a data area of the same size. |
| `_columns_for` | `(self, count, least)` | How many plots stand next to each other, in a grid that is as high as it is wide. |
| `_name_axes_once` | `(cells, one_row, one_scale)` | Leave out the names of axes that a plot next to them has too, unless the user typed them. |
| `_share_y` | `(self, plots)` | Give plots one y axis, which holds the data of all of them. |
| `_need_width` | `(self, pixels)` | Let the drawing scroll when the window is narrower than this. |
| `_add_legend` | `(self, entries, on_click=None)` | Add a legend above all plots. |
| `_add_legend_at` | `(self, plot, entries, on_click=None)` | Add a legend in the corner of a plot, or above it when a part of its y axis is left out. |
| `_add_color_bar` | `(self, scale, title)` | Add the colours of the dots beside all plots. |
| `_shown_name` | `(self, sample)` | What a sample is called in the figure. |
| `_sample_color` | `(self, sample)` | The colour of a sample, which stays the same whatever else is shown. |
| `_show_about` | `(self, found, *parts)` | Write what the figure shows in the line of text. |
| `_about_missing` | `(self, found)` | What the user has to know about the samples of which nothing is shown. |
| `_in_order` | `(self, names)` | The samples in the order that the user chose; those without a place in it come last. |
| `_settings_used` | `(self, scope)` | Tell the user when the part left out of the y axis hides a value. |
| `_hide_or_show` | `(self, kind, name)` | Hide a sample or an isotope, or show it again. |
| `_show_all` | `(self, kind)` | Show the samples or isotopes that are hidden. |
| `_add_show_all` | `(self, menu)` | Add what brings back the samples and isotopes that are hidden, when there are any. |
| `_add_plot_export` | `(self, menu, place)` | Add the export of the plot that was clicked, when there are several. |
| `_shown_at` | `(self, place)` | The plot at a place in the drawing area, and what it is about. |
| `_set_mouse_mode` | `(self, mode)` |  |
| `_reset_layout` | `(self)` | Let the axes follow the data again. |
| `_view` | `(self)` | What the user sees of each plot, after moving it with the mouse. |
| `_show_view` | `(self, view)` | Go back to a view, see :meth:`_view`. |
| `_export_figure` | `(self)` |  |
| `_export_table` | `(self)` | The numbers of the figure for a CSV file. |
| `_export_plot` | `(self, plot, name)` | Save one plot in a file. |
