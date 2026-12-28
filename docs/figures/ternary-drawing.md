# `ternary/drawing.py`

How a triangle with the shares of three isotopes is drawn.

---

## Constants

| Name | Value |
|------|-------|
| `ROOT` | `math.sqrt(3)` |
| `GRID` | `'#D3D7DE'` |
| `AXIS_COLORS` | `('axis_a_color', 'axis_b_color', 'axis_c_color')` |
| `SIDES` | `('rside', 'tside', 'lside')` |

## Classes

### `TernaryPlot`

A triangle with a corner for each of three isotopes.

The share of the isotope at the left corner is written along the left
side, that of the one at the right corner along the lower side, and that
of the one at the upper corner along the right side.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, axes, config, least=WHOLE, title='')` | Draw the empty triangle. |
| `_draw_axis` | `(self, place, axis)` | Write the shares of an isotope along its side, and draw its grid lines. |
| `add_dots` | `(self, points, **look)` | Draw a dot for each particle. |
| `_mark` | `(self, shares, area, line, **look)` | Draw marks, which get smaller with a small triangle like the names do. |
| `add_cells` | `(self, cells, **look)` | Draw the small triangles with the particles in them. |
| `add_average` | `(self, points, color, ellipse=None)` | Draw a star at the average of the particles, and how far they spread around it. |
| `write` | `(self, size)` | Write all names and numbers in a size in points, and draw the marks to match. |
| `reach` | `(self, size, side, renderer)` | How far the names and numbers of the axes go beyond the triangle, in pixels. |
| `place` | `(self, x, y, side, title)` | Put the triangle and its title at their places in the figure. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `places` | `(shares)` | Where shares stand in a plot. |
| `shares_at` | `(x, y)` | The shares of the three isotopes at a place of a plot. |
| `corners` | `(least)` | The shares at the corners of the part of the triangle with at least some share of each isotope. |
| `two_sigma` | `(xy)` | The ellipse that goes two standard deviations around the middle of the particles, in every direction. |
