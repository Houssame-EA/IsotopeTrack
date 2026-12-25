# `signal_plot.py`

The Time view: the signal of an isotope over time, or one particle of the sample.

---

## Constants

| Name | Value |
|------|-------|
| `NO_TIME_AXIS` | `'No time axis is loaded for this sample yet; select the s…` |
| `FLASH_MS` | `1500` |

## Classes

### `SignalPlot` *(extends `EnhancedPlotWidget`)*

Shows the open isotope of the open sample, or a particle with all its isotopes.

A signal is shown as a whole. A part that the user zoomed to stays in view
for the other isotopes of the sample, but not the place of a peak or a
particle that was chosen in the results.

The user also draws the exclusion regions of the sample here, see
:mod:`core.detection.exclusions`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the plot, still empty. |
| `refresh` | `(self)` | Show the open isotope of the open sample, or nothing when there is none. |
| `_zoomed_part` | `(self, sample, isotope)` | What stays in view when an isotope of a sample is shown next. |
| `_empty` | `(self)` |  |
| `_draw` | `(self, trace)` | Draw a signal, with its peaks when it was detected. |
| `_mark_out_of_range` | `(self, trace)` | Mark the peaks that the linear-range filter found. |
| `show_peak` | `(self, start, end)` | Zoom to a peak of the open isotope and draw it in red. |
| `leave_particle` | `(self)` | Show the open isotope again when the plot shows a particle. |
| `show_particle` | `(self, start, end, counts)` | Show a particle of the open sample, with the signals of all its isotopes. |
| `_mark_particle` | `(self, start, end)` | Show where a particle starts and ends. |
| `_flash` | `(self, start, end)` | Make a particle light up for a moment. |
| `_draw_peaks` | `(self, trace, peaks, dark, light)` | Draw the points of an isotope's peaks in a particle, and say what each peak is. |
| `_draw_threshold` | `(self, trace, part, view, color)` | Draw the detection threshold of an isotope next to a particle. |
| `apply_theme` | `(self, *args)` | Use the colours of the current theme, also for the edges of a particle. |
| `_open_isotope` | `(self)` |  |
| `_show_regions` | `(self)` | Draw the exclusion regions of the open sample that count for the open isotope. |
| `_keep_regions` | `(self)` | Give the sample its exclusion regions, after the user changed one on the plot. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_range_of` | `(values)` | The lowest and the highest of some values; every range has that of no values. |
| `_closest` | `(time, moment)` | Index of the point closest to a moment, both in seconds. |
| `_text_of_point` | `(x, y, data)` | The text shown when the mouse is over a point that has one. |
| `_about` | `(trace, peak, top)` | What a peak is, for the user who points at it. |
