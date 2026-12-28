# `shots.py`

The shots of the laser: the signal of a line over the time with a mark for each shot, and the mean of all shots.

---

## Constants

| Name | Value |
|------|-------|
| `MARKS` | `('#8b95a1', '#7d8590')` |
| `MOST_MARKS` | `60` |
| `MEAN_PART` | `2` |
| `FEW_SHOTS` | `12` |
| `NOT_THE_SAME` | `1.0` |

## Classes

### `_Marks` *(extends `pg.GraphicsObject`)*

A line from the bottom to the top of the plot for each shot, as long as they are not too many.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `show_times` | `(self, times)` | Mark other shots. |
| `boundingRect` | `(self)` | All that is in view. |
| `viewRangeChanged` | `(self)` | Draw the shots that came into view. |
| `in_view` | `(self)` | np.ndarray: The shots in view; none when they are too many. |
| `paint` | `(self, painter, *_args)` | Draw the lines. |

### `ShotsView` *(extends `QWidget`)*

The signal over the time, and the mean of all shots, from which the delay can be read.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Make both plots, still empty. |
| `_build_facts` | `(self)` |  |
| `apply_theme` | `(self)` | Use the colours of the theme, and the font of the figures. |
| `list_lines` | `(self, names, chosen=0)` | Offer the lines of an image. |
| `show_signal` | `(self, signal, delay, measured)` | Show the signal of a line. |
| `show_isotopes` | `(self, places)` | Draw the curves of other isotopes. |
| `show_delay` | `(self, delay)` | Move the marks of the shots to another delay. |
| `_tell` | `(self, mean)` | Write what the mean of all shots shows. |
| `_advise` | `(self, dwell)` | Suggest the measured delay when another one is used. |
| `_moved` | `(self, line)` | The user has dragged the delay. |
| `show_whole` | `(self)` | Show the whole line, with the gas blank before it. |
| `show_few` | `(self)` | Show some shots in the middle of the line, and at least some spectra. |
| `_fit_height` | `(self)` | Fit the height to what is in view. |
| `in_view` | `(self)` | tuple[int, int]: The first spectrum in view, and the one after the last. |
| `curves` | `(self)` | The curves in view, for other places. |
| `forget` | `(self)` | Let go of the signal, which can be large. |
