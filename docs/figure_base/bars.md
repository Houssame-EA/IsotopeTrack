# `bars.py`

Bars that stand next to each other or on each other, and the numbers above them.

---

## Constants

| Name | Value |
|------|-------|
| `STRENGTH` | `0.85` |

## Classes

### `BarNumbers` *(extends `pg.GraphicsObject`)*

Numbers above bars.

They are turned by 90° when the bars are narrow, and left out when the bars
are too narrow for that too, until the user makes the plot larger.

Args:
    places (numpy.ndarray): The middle of each bar on the x axis.
    tops (numpy.ndarray): The upper end of each bar on the y axis.
    texts (list[str]): The numbers, which can be ``axes.Html``.
    width (float | numpy.ndarray): The room for each number on the x axis.
    config (dict): The settings of the figure, for the font.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, places, tops, texts, width, config)` |  |
| `boundingRect` | `(self)` | Where the numbers are, on the axes. |
| `dataBounds` | `(self, axis, frac=1.0, orthoRange=None)` | The ends of the bars, as pyqtgraph asks for them. |
| `pixelPadding` | `(self)` | The room above the highest bar, in pixels. |
| `_rooms` | `(self)` | The room for each number, in pixels. |
| `paint` | `(self, painter, *_)` | Write the numbers. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `add_bars` | `(plot, places, heights, width, color, key=None, base=0.0)` | Draw bars of one colour. |
| `edges_of` | `(bars)` | Where the bars of an item are. |
| `data_ends` | `(plot)` | The lowest and the highest value that a plot shows, or None when it is empty. |
| `number_text` | `(number, per_ml)` | A number above a bar: a count, or particles per mL with a power of ten. |
