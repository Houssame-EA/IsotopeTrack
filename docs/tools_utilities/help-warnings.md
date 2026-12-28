# `help_warnings.py`

The pages of the Detection Methods window about the warnings of the main window.

"Signal drift" and "Saturation" each simulate a run and look at it with the checks and the detection of the app, so that what they say is what
the app would say.

---

## Constants

| Name | Value |
|------|-------|
| `PEAK` | `np.array([0.2, 0.5, 0.3])` |

## Classes

### `ExamplePage` *(extends `QWidget`)*

How something works, settings to try, and what the app finds.

The result has a head, and lines with a mark for good or bad.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the page and work out the first example. |
| `_settings` | `(self)` | list[tuple]: The rows for :func:`tools.help_dialogs._params_card`. |
| `_plot_titles` | `(self)` | list[tuple[str, int]]: The heading and the height of each plot. |
| `_show` | `(self)` | Work out the example and show it. |
| `_result_card` | `(self)` |  |
| `_say` | `(self, head, *lines)` | Write the result. |
| `_start_plot` | `(self, number, left, bottom, *entries)` | Empty a plot, and name its axes and colours. |
| `redraw` | `(self, *_)` | Show the example with the settings as they are now. |

### `DriftVisualizer` *(extends `ExamplePage`)*

A background that changes, and the detection with and without a moving window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_settings` | `(self)` |  |
| `_plot_titles` | `(self)` |  |
| `_factor` | `(self, time)` | The background at each time, over the one without drift. |
| `_show` | `(self)` |  |
| `_decide` | `(self, found, name, places, particles)` | Say what was found, and how well the particles are detected in that time. |

### `SaturationVisualizer` *(extends `ExamplePage`)*

Particles that are too high for the detector, and the limit that the app measures.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_settings` | `(self)` |  |
| `_plot_titles` | `(self)` |  |
| `_show` | `(self)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `dash` | `(color)` | A dashed line that stays visible in both themes. |
| `key` | `(*entries)` | What the colours of a plot mean, as rich text. |
| `signed` | `(part)` | A change in percent, with a real minus sign. |
| `curve` | `(plot, x, y, pen, **more)` | Draw a line; it breaks where there is no number. |
| `band` | `(plot, start, end, color, strength=45)` | Shade a time range. |
| `dots` | `(plot, x, y, color, size=7)` | Draw points. |
| `_levels` | `(found, points)` | The background and the threshold of a detection at every point. |
