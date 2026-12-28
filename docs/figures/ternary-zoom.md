# `ternary/zoom.py`

Zooming into a part of a ternary plot with the mouse.

---

## Classes

### `TriangleZoom` *(extends `RectangleZoom`)*

Lets the user draw a smaller triangle in the plot.

It is the smallest one that holds the places where the mouse was pressed
and where it is now, and stands like the large one.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, use)` | Make the zoom. |
| `_long_enough` | `(self, right, up)` |  |
| `_corners` | `(self, start, end)` |  |
| `_show` | `(self, axes, start, end)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_least` | `(start, end)` | The least share of each isotope at two places, or 0 outside the triangle. |
