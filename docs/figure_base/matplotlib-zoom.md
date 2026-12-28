# `matplotlib_zoom.py`

Zooming into the part of a Matplotlib plot that the user draws with the mouse.

---

## Constants

| Name | Value |
|------|-------|
| `COLOR` | `'#2563EB'` |

## Classes

### `RectangleZoom`

Lets the user draw a rectangle in a plot and shows only what is in it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `start` | `(self, event)` | Begin at the place of the mouse. |
| `follow` | `(self, event)` | Draw the outline up to the place of the mouse. |
| `finish` | `(self, event)` | Show only the part that the user drew. |
| `stop` | `(self)` | Take the outline away. |
| `_inside` | `(self, event)` | The place of the mouse in the plot where the user began, or the nearest one in it. |
| `_long_enough` | `(self, right, up)` | Whether the part has a width and a height, from the way of the mouse in pixels. |
| `_corners` | `(self, start, end)` | The corners of the part between two places. |
| `_show` | `(self, axes, start, end)` | Show only the part of a plot between two places. |
