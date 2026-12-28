# `correlation/trends.py`

The lines through the dots of the Correlation figure, and what is written about them.

---

## Constants

| Name | Value |
|------|-------|
| `CHOICES` | `{'1': 'One line', 'auto': 'Find how many (1 to 3)', '2': …` |
| `COLORS` | `('#1D4ED8', '#047857', '#B45309')` |
| `HALO` | `QColor(255, 255, 255, 200)` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `number` | `(value)` | A coefficient with three digits, as HTML; very large and small ones have a power of ten. |
| `equation` | `(slope, intercept, log_x, log_y)` | A line as an equation of the values themselves, as HTML. |
| `about_line` | `(points, config)` | The equation, r and number of particles of a sample, as HTML; empty when the user wants neither. |
| `draw_line` | `(plot, x, line, color, style=Qt.PenStyle.DashLine, width=2.5, height=1` | Draw a straight line with a white edge, so that it can be seen on the dots. |
| `draw_trend` | `(plot, points, config, color, draw_dots)` | Draw the line through the dots of a sample, or the lines when the user wants several. |
| `_draw_spread` | `(plot, x, spread, line, config)` | Shade one standard deviation on both sides of a line. |
| `draw_reference` | `(plot, x, config, add_text)` | Draw the line that the user typed, over the width of the data. |
