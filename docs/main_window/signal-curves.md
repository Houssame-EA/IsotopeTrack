# `signal_curves.py`

Draw a signal over time, with what was detected in it.

The main window and the Transport Rate windows draw it in the same way. A
colour, size or symbol that the user gave a line or its points in the plot's
own dialogs is used again when they are drawn again.

---

## Constants

| Name | Value |
|------|-------|
| `SIGNAL` | `(30, 144, 255)` |
| `BACKGROUND` | `(128, 128, 128)` |
| `THRESHOLD` | `(220, 20, 60)` |
| `INTEGRATED` | `(255, 165, 0, 200)` |
| `HIGHEST` | `(46, 204, 113, 240)` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `add_line` | `(plot, time, counts, name, color=SIGNAL, style=Qt.PenStyle.SolidLine)` | Draw a line, without the points in the middle of its straight parts. |
| `add_points` | `(plot, x, y, name, role, brush, size, pen=None, **options)` | Draw points; nothing when there are none. |
| `add_legend` | `(plot)` | Give a plot its legend, in the colours of the theme. |
| `draw_detection` | `(plot, time, signal, peaks, background, threshold, name)` | Draw a signal, its background and threshold, and the points of its peaks. |
| `label_plot` | `(plot, title=None, legend_size=None)` | Label the axes of a plot that was drawn, in the colours of the theme. |
