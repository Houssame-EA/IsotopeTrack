# `matplotlib_canvas.py`

The canvas of the Matplotlib figures, on which the plots can be moved and zoomed in.

---

## Classes

### `MplDraggableCanvas` *(extends `FigureCanvasQTAgg`)*

A canvas on which the mouse moves the plots, or zooms in.

- In the mode "Cursor" a plot follows the mouse while the left button is
  held. A middle-click puts all plots back.
- In the mode "Zoom" the user draws the part of a plot to see, with
  ``zoom``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, figure, parent=None)` | Make the canvas. |
| `set_mouse_mode` | `(self, mode)` | Let the mouse move the plots, or zoom in. |
| `mouse_mode` | `(self)` | What the mouse does, ``"Cursor"`` or ``"Zoom"``. |
| `_press` | `(self, event)` | Take hold of a plot, or begin to draw the part to zoom into. |
| `_move` | `(self, event)` | Let the plot follow the mouse, or the part to zoom into. |
| `_release` | `(self, event)` | Let go of the plot, or zoom in. |
| `snapshot_positions` | `(self)` | Keep the ranges of all axes, after the figure was drawn, for :meth:`reset_layout`. |
| `reset_layout` | `(self)` | Put moved plots back and show the whole range of their axes again. |
| `showEvent` | `(self, event)` | Show the canvas. |
| `resizeEvent` | `(self, event)` | Let the figure fill the canvas to its last pixel. |

### `CanvasFrame` *(extends `QWidget`)*

Holds the canvas of a figure.

The figure fills the frame, or has the size in inches that the user typed;
then it is shown whole, as large as it fits.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, canvas, parent=None)` | Take a canvas in. |
| `sizeHint` | `(self)` | The size of the figure as it was made. |
| `set_inches` | `(self, inches)` | Give the figure a size. |
| `fit` | `(self)` | Put the canvas in its place, with the resolution that belongs to it. |
| `resizeEvent` | `(self, event)` | Fit the figure into the new size. |
