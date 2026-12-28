# `calibration_plot.py`

The plot of a calibration: its standards, the fit, and the points that are left out.

---

## Classes

### `CalibrationPlotWidget` *(extends `StyledPlotWidget`)*

The fit of a calibration. A click on a point leaves it out, or uses it again.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `wear_look` | `(self)` | Look as the user wants, also the error bars, the equation and the text at a point. |
| `_build_calibration_items` | `(self)` |  |
| `update_plot` | `(self, x_data, y_data, y_std, method='zero', y_fit=None, key='Data', *` | Refresh the plot with new data. |
| `clear_plot` | `(self)` |  |
| `mouseDoubleClickEvent` | `(self, event)` |  |
| `_redraw_markers` | `(self)` |  |
| `_redraw_fit_line` | `(self)` |  |
| `_redraw_equation` | `(self)` |  |
| `_reposition_equation` | `(self)` |  |
| `_on_scatter_clicked` | `(self, _plot, points, event=None)` | A single press on a scatter fires this. We queue the |
| `_emit_pending_click` | `(self)` |  |
