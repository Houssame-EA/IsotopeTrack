# `plots.py`

The panel with the plots of the open sample, and the buttons to choose what they show.

---

## Constants

| Name | Value |
|------|-------|
| `VIEWS` | `{'time': ('Time', ''), 'count': ('Count', 'Mean counts of…` |
| `LEAST_HEIGHT` | `400` |

## Classes

### `PlotStack` *(extends `QStackedWidget`)*

Stack of the plots with a fixed preferred size.

A plot's own preferred size follows its current size, so inside the
scrolling page the frame grew a little every time the view was switched.

| Method | Signature | Description |
|--------|-----------|-------------|
| `sizeHint` | `(self)` | Return a constant preferred size so switching views never resizes the frame. |

### `PlotPanel` *(extends `QWidget`)*

The signal over time, the mean counts or the spectrum of the open sample.

The signal is always kept up to date. The other two views are drawn when
they are shown, and again after a change while they are shown.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the panel, still without a sample. |
| `_build_header` | `(self)` |  |
| `add_to_header` | `(self, widget)` | Put a widget above the plot, before the choice of the isotope. |
| `_build_switch` | `(self)` | The buttons of the views, next to each other like one switch. |
| `_build_card` | `(self)` |  |
| `allow_low` | `(self, low)` | Let the user make the plot lower than its usual least height. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
| `refresh` | `(self)` | Show the open isotope of the open sample, after they or their results changed. |
| `_refresh_view` | `(self)` | Draw the view on screen again, unless it is the signal. |
| `_draw` | `(self, view)` | Draw a view again. What goes on, such as a detection, is not stopped by an error in it. |
| `show_view` | `(self, view)` | Show another view. |
| `show_together` | `(self, signals)` | Show signals of several isotopes and samples in the view of the time. |
| `_element_picked` | `(self, name)` | Open the isotope that the user chose above the plot. |
