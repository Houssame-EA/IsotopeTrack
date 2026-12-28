# `sketch.py`

The small drawing in a warning.

---

## Constants

| Name | Value |
|------|-------|
| `LIGHT_BLUE` | `'#4aa8ff'` |
| `MOST_BANDS` | `400` |

## Classes

### `Line`

A line of a sketch.

Attributes:
    xs (tuple[float, ...]): Places from 0 at the left to 1 at the right.
    ys (tuple[float, ...]): Heights from 0 at the bottom to 1 at the top;
        NaN where nothing is known.
    look (str): ``"main"``, ``"thin"``, ``"dashed"`` or ``"dotted"``.
    filled (bool): With a soft colour below it.
    strong (tuple[float, float] | None): The part to point out; the rest
        is fainter.

### `Sketch`

A small drawing without axes.

Attributes:
    lines (tuple[Line, ...]): Drawn in this order.
    dots (tuple[tuple[float, float], ...]): Points on top of them.
    rings (tuple[tuple[float, float], ...]): Points to point out.
    bands (tuple[tuple[float, float], ...]): Grey ranges, from left to right.
    words (tuple[tuple[float, float, str], ...]): Small texts, with where
        they begin.
    height (int): In pixels.

### `SketchView` *(extends `QWidget`)*

Shows a :class:`Sketch`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `show_sketch` | `(self, sketch)` | Show another one. |
| `_place` | `(self, x, y)` |  |
| `paintEvent` | `(self, event)` | Draw the bands, the lines, the points and the texts. |
| `_draw_line` | `(self, painter, line, color, grey)` |  |
| `_pen` | `(color, width)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `blue` | `()` | str: The colour of the warnings in the current theme. |
| `levels_sketch` | `(levels, inside=None)` | A background that changes with time, from zero counts at the bottom. |
| `points_sketch` | `(deviations, number, name)` | How far points are from their line, side by side. |
| `closed_sketch` | `(levels, spans, run)` | A signal over the whole run, with the times in which it was not measured. |
