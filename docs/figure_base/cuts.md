# `cuts.py`

Leaving parts out of the y axis, so that small and large values can both be read.

The parts stand in the settings of a figure, as ``broken_y_enabled`` and
``broken_y_cuts``; ``cut_box`` has the box where the user types them.
:func:`draw_with_cuts` draws a plot as one panel for each range that is left.

---

## Constants

| Name | Value |
|------|-------|
| `MARGIN` | `0.02` |
| `HEADROOM` | `{False: 0.08, True: 0.4}` |
| `MOST_NUMBERS` | `6` |
| `SEAM` | `16` |

## Classes

### `BreakMarks` *(extends `pg.GraphicsWidget`)*

The strip between two panels, with two slashes where the frame of the plot is interrupted.

Args:
    panel (pg.PlotItem): One of the two panels.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, panel)` |  |
| `_draw_again` | `(self)` | Draw the slashes at their new place, when the plot has another size. |
| `paint` | `(self, painter, *_)` | Draw the slashes. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `cuts_of` | `(config)` | The parts of the y axis that are left out; none of a logarithmic one. |
| `draw_with_cuts` | `(area, cuts, draw, make_axes, row, column, background='#FFFFFF')` | Draw a plot, as one panel for each part of its y axis that is not left out. |
| `_arrange` | `(panels, cuts, background)` | Let each panel show its part of the axis, with one title, one name and one x axis for all of them. |
| `_write_once` | `(panel)` | Hide what is written at the upright lines of a panel, which stands in the lowest one. |
| `_ranges` | `(cuts, top)` | What each panel shows, from the lowest; a little more than its part where something is left out. |
| `_tops` | `(plot)` | The upper end of the bars at each place of the x axis. |
| `_tear_bars` | `(panel, cut, start, background)` | End the bars that stop in what is left out with a slanted line, as if they were torn off. |
| `warn_of_hidden` | `(plots, cuts, parent)` | Tell the user when a bar, a dot or a box ends in a part that is left out. |
| `_ends` | `(plot)` | The values at which the bars, the dots and the lines of the boxes of a plot end. |
