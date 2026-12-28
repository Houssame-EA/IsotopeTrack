# `plot_editing.py`

Changing a pyqtgraph figure with a double-click on one of its parts.

---

## Constants

| Name | Value |
|------|-------|
| `NEAR` | `20` |

## Classes

### `PlotAdapter`

One plot of a drawing area, for the editors that expect a plot widget of its own.

Args:
    canvas (EditablePlots): The drawing area.
    plot (pg.PlotItem): The plot.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, canvas, plot)` |  |
| `getPlotItem` | `(self)` | The plot, as ``pg.PlotWidget`` gives it. |
| `backgroundBrush` | `(self)` | The background of the drawing area. |
| `setBackground` | `(self, color)` | Change the background of the drawing area. |

### `EditablePlots` *(extends `pg.GraphicsLayoutWidget`)*

A drawing area in which a double-click changes a text, a colour or the background.

What the user changes is kept in the settings of the figure, whose node is
that of the window around the drawing area.

| Method | Signature | Description |
|--------|-----------|-------------|
| `plots` | `(self)` | Every plot that is drawn at the moment. |
| `plot_at` | `(self, place)` | The plot at a place of the scene, or None between the plots. |
| `_owner_node` | `(self)` | The node whose settings the figure has, or None. |
| `_keep` | `(self, **settings)` | Keep settings that the user changed, and draw the figure again. |
| `mouseDoubleClickEvent` | `(self, event)` | Let the user change what is under the mouse. |
| `_edit_title` | `(self, plot)` | Let the user change the title of a plot. |
| `_edit_axis` | `(self, plot, side)` | Let the user change the name of an axis, and the font of the whole figure. |
| `_edit_background` | `(self, plot)` | Let the user change the background and the grid. |
| `_edit_color` | `(self, item)` | Let the user change the colour of a sample, an isotope or a line. |
| `_colored_at` | `(self, plot, place)` | The item at a place whose colour the user can change, or None. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_covers` | `(item, place)` | Whether an item is at a place of the scene. |
| `_bar_covers` | `(bars, value)` | Whether one of the bars of an item is at a place of the plot. |
| `_color_of` | `(item)` | The colour that an item has now. |
