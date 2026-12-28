# `matplotlib_window.py`

The window of a figure that is drawn with Matplotlib.

---

## Classes

### `MatplotlibWindow` *(extends `FigureWindow`)*

A figure window whose ``figure`` is drawn with Matplotlib on its ``canvas``.

The plots can be dragged. :meth:`_draw` adds them to the empty figure and
returns False when there is nothing to show; :meth:`_lay_out` then finds
the room for their labels, and again when the window gets another size.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_build` | `(self)` |  |
| `_build_canvas` | `(self)` |  |
| `_drawing` | `(self)` |  |
| `_refresh` | `(self)` |  |
| `_why_empty` | `(self)` | What to write in the figure when there is nothing to show. |
| `_show_message` | `(self, text)` | Write a text in the middle of the empty figure. |
| `_columns` | `(self, count)` | How many square plots to put next to each other, so that they get as large as possible. |
| `_room` | `(self)` | The part of the figure for the plots: left, bottom, right and top, from 0 to 1. |
| `_lay_out` | `(self)` | Give the plots the room that their labels leave. |
| `_lay_out_again` | `(self)` | Lay the figure out for the new size of the window, unless the user moved a plot. |
| `_reset_layout` | `(self)` |  |
| `_set_mouse_mode` | `(self, mode)` |  |
| `_view` | `(self)` | Where each plot is and what it shows, after the user moved it. |
| `_show_view` | `(self, view)` | Go back to a view, see :meth:`_view`. |
| `_export_figure` | `(self)` |  |
