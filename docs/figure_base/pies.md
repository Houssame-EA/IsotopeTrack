# `pies.py`

Pies with their labels beside them, for the figures that show shares.

---

## Constants

| Name | Value |
|------|-------|
| `SMALLER` | `(1, 0.92, 0.85, 0.78, 0.7, 0.62, 0.55)` |
| `ENOUGH` | `0.55` |
| `WRITTEN` | `(('\n', ' · '), ('  ', ' · '), ('\n', '\n'))` |

## Classes

### `Slice`

A part of a pie.

Attributes:
    key (str): What it stands for, such as ``"56Fe"``. The place of a label
        that the user moved is kept under this name.
    name (str): What is written for it.
    value (float): How much it is.
    numbers (list[str]): What is written after the name, such as ``["47.0%", "n = 111"]``.
    color (str): Its colour.
    out (float): How far it stands out, as a part of the radius.

### `Pie`

A pie of a figure.

Attributes:
    key (str): What it shows, such as a sample. The places of its labels
        are kept under this name.
    title (str): What stands above it.
    slices (list[Slice]): Its parts, in the direction of the clock.

### `_Label`

The label of a slice on the drawing.

### `_Drawn`

A pie on the drawing.

### `_Fit`

How the pies fit on the figure; lengths are in pixels.

Attributes:
    columns (int): How many stand next to each other.
    room (tuple): Width and height for each with its labels.
    radius (float): Their radius.
    smaller (float): How much smaller than chosen the labels are written.
    texts (list): The labels of each pie.
    sizes (list): Width and height of each label.
    places (list): The middle of each label, from the middle of its pie.

### `PieDrawing`

Pies on a figure, all of the same size and as large as their labels allow.

A label stands beside its slice. Labels of neighbouring slices are moved
apart, and a line leads from each to its slice. Coordinates are in radii of
the pie, with the middle of the pie at 0.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, figure, pies, config, columns=None, group=1)` | Draw the pies; :meth:`lay_out` gives them their place. |
| `movable` | `(self)` | list: What the user can move: the labels of all pies. |
| `pie_at` | `(self, x, y)` | The pie at a place of the figure in pixels, or None. |
| `_draw` | `(self, pie)` | Draw a pie with its title and its labels, still without a place. |
| `_moved` | `(self, pie)` | The places of the labels of a pie that the user moved, by what their slices stand for. |
| `_write` | `(self, axes, part, angle, right)` | Write the label of a slice, with a line that leads to the middle of its edge. |
| `_add_legend` | `(self, pies)` | Explain the colours once for all pies. |
| `_legend_place` | `(self)` | Where the legend stands; at the right side when the user leaves it to the figure. |
| `_heading` | `(self)` | The font of the titles. |
| `lay_out` | `(self)` | Give every pie its place, and write the labels as large as there is room for. |
| `_gap` | `(self)` | The room that is left between the pies and around them, in pixels. |
| `_free_room` | `(self)` | The part of the figure that the legend leaves: left, bottom, right and top in pixels. |
| `_fit` | `(self, area, columns)` | Find how large the pies can be next to each other in a number of columns. |
| `_ways` | `(self)` | The texts of the labels of every pie and their sizes in pixels, for each way to write them. |
| `_measure` | `(self, texts)` | Width and height of labels in pixels, as an array with a row for each. |
| `_largest` | `(self, room, sizes, possible)` | The largest radius in pixels with which the labels of every pie fit. |
| `_place` | `(self, drawn, sizes, radius, room)` | Put the labels of a pie beside their slices, one below the other on each side. |
| `keep_moved` | `(self)` | Keep the places of the labels that the user moved since they were laid out. |

### `_Bend` *(extends `ConnectionStyle._Base`)*

A line that leaves a slice straight outwards and then goes to its label.

Args:
    angle (float): The direction of the slice, in radians.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, angle)` |  |
| `connect` | `(self, posA, posB)` | Draw the line from the label at *posA* to the slice at *posB*. |

### `PieWindow` *(extends `MatplotlibWindow`)*

A figure window with pies, which are drawn with :meth:`_draw_pies`.

The user can move the labels, and the figure remembers their places.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_build` | `(self)` |  |
| `_refresh` | `(self)` |  |
| `_draw_pies` | `(self, pies, columns=None, group=1)` | Draw the pies of the figure. |
| `_lay_out` | `(self)` |  |
| `_reset_layout` | `(self)` |  |
| `_add_pie_export` | `(self, menu, place)` | Add the export of the pie that was clicked. |
| `_export_pie` | `(self, pie)` | Save one pie in a file. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_widest` | `(line, middle, high)` | How far from the middle of the pie a line gets beside a label at the height *middle*. |
| `_at` | `(angle, distance)` | The point in a direction from the middle of the pie. |
| `apart` | `(aims, heights, low, high)` | Stack boxes so that none covers another, each as near to its aim as it can be. |
