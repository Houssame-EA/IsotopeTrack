# `marks.py`

Lines, bands and texts that are drawn over the data of a pyqtgraph figure.

How a line looks stands in the settings of the figure under its name, such as
``median_line_color``, ``median_line_style`` and ``median_line_width``.

---

## Constants

| Name | Value |
|------|-------|
| `LINE_STYLES` | `{'solid': Qt.PenStyle.SolidLine, 'dash': Qt.PenStyle.Dash…` |
| `STATISTICS` | `('median', 'mean', 'mode')` |
| `LINES` | `{'show_median_line': False, 'median_line_color': '#0F6E56…` |
| `BANDS` | `('None', 'Mean ± 1 SD', 'Mean ± 2 SD', 'Median ± IQR  (Q1…` |
| `SAVED_BANDS` | `{band.replace('±', '+/-').replace('–', '-'): band for ban…` |
| `TYPED` | `'User-defined range'` |
| `BAND` | `{'shade_type': 'None', 'shade_color': '#534AB7', 'shade_a…` |
| `LIMIT` | `{'show_det_limit': False, 'det_limit_value': 1.0, 'det_li…` |

## Classes

### `_Note` *(extends `pg.TextItem`)*

A text in the middle of a plot, whatever its size is.

| Method | Signature | Description |
|--------|-----------|-------------|
| `center` | `(self, view)` | Move to the middle of the plot. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `pen_of` | `(config, name)` | The pen for a line, from the settings that begin with its name. |
| `add_line` | `(plot, place, text, config, pen, height=0.9, across=False)` | Draw a line through the whole plot, with a text beside it. |
| `add_limit` | `(plot, config, place, kind=None)` | Draw the line at the detection limit that the user typed, when it is on. |
| `on_axis` | `(value, log)` | Where a value stands on an axis, which can be logarithmic. |
| `add_statistics` | `(plot, values, config, log=False, edges=None, kind=None)` | Draw the lines at the median, the mean and the mode that the user wants to see. |
| `band_ends` | `(values, kind)` | The ends of a shaded region, or None for none. |
| `add_band` | `(plot, values, config, log=False, across=False)` | Shade the region where most values are, or the one that the user typed. |
| `shade` | `(plot, ends, config, across=False)` | Shade a region from one place of an axis to another one. |
| `add_text_box` | `(plot, lines, config)` | Write some lines in a box in the upper left corner of a plot, where it stays. |
| `add_note` | `(plot, text, config)` | Write a grey line at the top of a plot, in the middle, where it stays. |
