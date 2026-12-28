# `plot_canvas.py`

The drawing area of the pyqtgraph figures.

---

## Classes

### `EnhancedGraphicsLayoutWidget` *(extends `EditablePlots`)*

A drawing area with plots of the same size, whatever is written next to them.

Attributes:
    least (tuple[int, int]): Smallest width and height of the data area of
        each of several plots, in pixels. The widget gets as large as that
        needs, and scrolls in the window of the figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, *args, **kwargs)` |  |
| `resizeEvent` | `(self, event)` | Fit the plots and the legend above them into the new size. |
| `even_out_soon` | `(self)` | Call :meth:`even_out` once Qt has finished what it does now. |
| `even_out` | `(self)` | Give all plots data areas of the same size, whatever is written next to them. |
| `_place_color_bar` | `(self)` | Let a colour bar begin and end where the plots do. |
| `_line_up` | `(cells)` | Give the axes in a row the same height, and those in a column the same width. |
| `_share_room` | `(self, cells, along)` | Set the width of the columns or the height of the rows. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_plots_in` | `(item)` | The plots in a cell of a drawing area: one, or those for the parts of its y axis. |
