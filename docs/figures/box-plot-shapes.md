# `box_plot/shapes.py`

Shapes that show how values are spread along the y axis: boxes, violins, clouds of dots and bars.

---

## Constants

| Name | Value |
|------|-------|
| `BOX` | `'Box Plot (Traditional)'` |
| `VIOLIN` | `'Violin Plot'` |
| `BOX_ON_VIOLIN` | `'Box + Violin (Overlay)'` |
| `DOTS` | `'Strip Plot (Dots)'` |
| `HALVES` | `'Half Violin + Half Box'` |
| `NOTCHED` | `'Notched Box Plot'` |
| `BAR` | `'Bar Plot with Error Bars'` |
| `INK` | `'#1F2937'` |
| `SHAPES` | `{BOX: _draw_box, VIOLIN: _draw_violin, BOX_ON_VIOLIN: _dr…` |

## Classes

### `Values`

The values that one shape shows, and where and how it is drawn.

Attributes:
    place (float): The middle of the shape on the x axis.
    width (float): Its width.
    values (numpy.ndarray): The values as they stand on the y axis.
    color (str): Its colour.
    key (tuple): What the colour stands for, such as ``("sample", "Soil")``:
        a double-click on the shape changes it.
    base (float): Where a bar begins on the y axis.

| Method | Signature | Description |
|--------|-----------|-------------|
| `quartiles` | `(self)` | The first quartile, the median and the third quartile. |

### `Surface` *(extends `QGraphicsPathItem`)*

A coloured surface. The line around it, whose width is in pixels, does not count for its size.

| Method | Signature | Description |
|--------|-----------|-------------|
| `dataBounds` | `(self, axis, frac=1.0, orthoRange=None)` | Where it begins and ends on the x axis (0) or the y axis (1), as pyqtgraph asks for it. |

### `Marks`

Collects what the shapes of one plot are made of and adds it in one go.

Every item of a plot makes the next one slower to add, and each shape has
several lines and points. That is why all lines that look the same are one
item, and all points too. Only the coloured bodies are items of their own,
since each can get another colour.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, plot, config=None)` | Start without any mark. |
| `add_body` | `(self, points, shape, strength, width=1.2)` | Add a coloured surface. |
| `add_line` | `(self, x, y, width=1.5)` | Add a straight line; one with an end that is not a number is left out. |
| `add_points` | `(self, x, y, shape, size=5, strength=0.55, key=())` | Add dots in the colour of a shape. |
| `add_mean` | `(self, x, y)` | Add the mark at a mean. |
| `flush` | `(self)` | Add everything to the plot: the surfaces, the dots, the lines and at last the means. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_outline` | `(shape, config)` | How wide a violin is at each height. |
| `_whiskers` | `(marks, shape, config, width)` | Draw the lines from the box to the last usual values, and the values beyond them. |
| `_middle` | `(marks, shape, config, left, right)` | Draw the line at the median and the mark at the mean. |
| `_rectangle` | `(left, right, low, high)` |  |
| `_draw_box` | `(marks, shape, config, part=1.0)` | A box from the first to the third quartile, with whiskers. |
| `_draw_violin` | `(marks, shape, config, strength=0.6, inside=True)` | A violin: the more values there are at a height, the wider it is. |
| `_draw_box_on_violin` | `(marks, shape, config)` | A narrow box on a pale violin. |
| `_draw_dots` | `(marks, shape, config)` | A dot for each value, moved to the side a little so that they do not hide each other. |
| `_draw_halves` | `(marks, shape, config)` | Half of a violin beside half of a box. |
| `_draw_notched_box` | `(marks, shape, config)` | A box that is narrow where the median probably is: medians differ when the notches do not overlap. |
| `_draw_bar` | `(marks, shape, config)` | A bar up to the mean, with the standard error of the mean. |
| `draw_shapes` | `(plot, shapes, config)` | Draw the shape that the user chose for each group of values. |
