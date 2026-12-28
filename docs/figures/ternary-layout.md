# `ternary/layout.py`

Where the triangles of a figure, their tables and the colour bar stand.

---

## Constants

| Name | Value |
|------|-------|
| `LETTERS` | `18` |
| `PAD` | `0.6` |
| `TITLE` | `1.6` |
| `SMALLER` | `(0.9, 0.8, 0.7, 0.6, 0.5)` |
| `ENOUGH` | `0.87` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `lay_out` | `(figure, plots, columns, bar, chosen)` | Make all triangles of the same size, as large as their names and tables allow. |
| `_usual` | `(left, below, free, side, titled)` | Where a triangle stands in its part of the figure when nothing is in its way, in pixels. |
| `_place_bar` | `(figure, bar, size, renderer)` | Put the colour bar at the right side of the figure. |
