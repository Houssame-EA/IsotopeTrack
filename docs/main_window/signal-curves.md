# `signal_curves.py`

Draw a signal over time, with what was detected in it.

The main window and the Transport Rate windows draw it in the same way. The
plot gives the lines and points the look that the user chose, see
:mod:`widget.plot_look`.

---

## Constants

| Name | Value |
|------|-------|
| `SIGNAL` | `(30, 144, 255)` |
| `BACKGROUND` | `(128, 128, 128)` |
| `THRESHOLD` | `(220, 20, 60)` |
| `INTEGRATED` | `QColor(255, 140, 0, 225)` |
| `HIGHEST` | `QColor(46, 204, 113, 240)` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `flash` | `(plot, start, end, color=FLASH, duration=FLASH_MS, orientation='vertic` | Make a part of a plot light up for a moment. |
| `show_level` | `(plot, start, end, level, marked=None)` | Zoom to a part of a run in which the background can be seen well. |
| `add_line` | `(plot, time, counts, name, color=SIGNAL, style=Qt.PenStyle.SolidLine)` | Draw a line, without the points in the middle of its straight parts. |
| `add_points` | `(plot, x, y, name, role, brush, size, pen=None, **options)` | Draw points; nothing when there are none. |
| `fill_points` | `(plot, points, color)` | Give points a colour that can be seen on the background of the plot, also after another theme. |
| `add_legend` | `(plot)` | Give a plot its legend, in the colours of the theme. |
| `draw_detection` | `(plot, time, signal, peaks, background, threshold, name)` | Draw a signal, its background and threshold, and the points of its peaks. |
| `label_plot` | `(plot, title=None, legend_size=None)` | Label the axes of a plot that was drawn, in the colours of the theme. |
