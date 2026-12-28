# `axes.py`

The axes of the pyqtgraph plots: their numbers and names, their range, their frame and grid.

---

## Constants

| Name | Value |
|------|-------|
| `SIDES` | `('bottom', 'left', 'top', 'right')` |
| `TICK_LENGTH` | `8` |
| `LONGEST_NAME` | `170` |

## Classes

### `Html` *(extends `str`)*

A text that is drawn as HTML, such as ``<sup>56</sup>Fe``, and measured without its tags.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__new__` | `(cls, html)` |  |

### `FigureAxis` *(extends `pg.AxisItem`)*

An axis with numbers that are easy to read, also when it is logarithmic.

Attributes:
    powers (bool): Whether large numbers are written as powers of ten.
    typed (bool): Whether the user typed the name of the axis.
    amount (str | None): The kind of amount that the axis shows, which
        follows the notation of the Settings; None for other numbers.
    needed (float): The room for its numbers and its name, in pixels.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, side)` |  |
| `leave_out` | `(self, name=False, numbers=False)` | Leave out what already stands at the same axis of a neighbouring plot. |
| `complete` | `(self)` | Show for a while what is left out, such as while the plot is exported alone. |
| `_show_left_out` | `(self, shown)` |  |
| `logTickValues` | `(self, low, high, size, usual)` | Where the ticks of a logarithmic axis are: those with a number, and those between them. |
| `_apart` | `(self, places, pixels)` | The places whose numbers do not run into the one before. |
| `logTickStrings` | `(self, places, scale, spacing)` | The numbers of a logarithmic axis; the ticks between them have none. |
| `tickStrings` | `(self, values, scale, spacing)` | The numbers of the axis. |
| `keep_room` | `(self, room)` | Take at least as much room as the same axis of the plots in line with this one. |
| `_updateWidth` | `(self)` | Leave room for the whole name of the axis next to the numbers. |
| `_updateHeight` | `(self)` | Leave room for the whole name of the axis below the numbers. |
| `_widen` | `(self, set_minimum, set_maximum, size)` |  |
| `drawPicture` | `(self, painter, axis, ticks, texts)` | Draw the axis with sharp lines, and its numbers and names. |

### `NamesAxis` *(extends `FigureAxis`)*

The axis below bars or boxes, with a name for each instead of numbers.

Names that do not fit next to each other are slanted.

Args:
    names (list[str]): The names of what stands at 0, 1, 2 and so on. They
        can be HTML.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, names)` |  |
| `generateDrawSpecs` | `(self, painter)` | Work out where the ticks and the names are, and how much room the names need. |
| `drawPicture` | `(self, painter, axis, ticks, texts)` | Draw the ticks and the names. |

### `TwinAxis` *(extends `pg.AxisItem`)*

A side of the frame of a plot, with the ticks of the axis opposite to it and no numbers.

Args:
    side (str): ``"top"`` or ``"right"``.
    opposite (FigureAxis): The axis on the other side.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, side, opposite)` |  |
| `generateDrawSpecs` | `(self, painter)` | Work out where the ticks are. |
| `tickValues` | `(self, low, high, size)` | The ticks of the axis on the other side. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `new_axes` | `(names=None)` | The four axes of a new plot. |
| `draw_text` | `(painter, room, flags, text)` | Draw a text, which can be :class:`Html`, in a rectangle. |
| `log_number` | `(place, wide)` | A number of a logarithmic axis, as HTML. |
| `power_of_ten` | `(value, digits=None)` | A number as HTML with a power of ten, such as ``2.5×10<sup>6</sup>``. |
| `finish` | `(plot, config, log_x=False, log_y=False, powers=False)` | Give the axes of a plot their kind and the look that the user chose. |
| `style_axis` | `(axis, config)` | Give an axis the font, the colour and the ticks that the user chose. |
| `show_grid` | `(plot, config)` | Show the lines of the grid that the user wants to see. |
| `as_it_is` | `(value)` | The place of a value on an axis that is not logarithmic. |
| `powers_of_ten` | `(value)` | The place of a value on a logarithmic axis, or None for one that has no place there. |
| `numbers_of_particles` | `(value)` | The place of a number of particles on a logarithmic axis, where zero has a place too. |
| `set_range` | `(plot, config, axis, place=as_it_is)` | Let an axis go from where to where the user wants, unless it follows the data. |
