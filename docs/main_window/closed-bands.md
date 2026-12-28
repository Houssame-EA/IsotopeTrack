# `closed_bands.py`

The transparent grey bands on a plot where the autoblanker had closed the mass.

---

## Constants

| Name | Value |
|------|-------|
| `GREY` | `{'light': (90, 100, 115, 36), 'dark': (205, 210, 220, 34)}` |
| `EDGE` | `(140, 146, 155, 190)` |
| `NAME` | `'Autoblanker'` |

## Classes

### `ClosedBands` *(extends `pg.GraphicsObject`)*

All bands of a plot in one item, so that many of them do not make it slow.

Args:
    spans (np.ndarray): Start and end of each band, in seconds.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, spans)` |  |
| `boundingRect` | `(self)` | QRectF: All of what the plot shows, because the bands are as high as it. |
| `viewTransformChanged` | `(self)` | Follow the zoom. |
| `paint` | `(self, painter, *_)` | Draw the bands that can be seen. A short one is at least a pixel wide. |
| `_write` | `(painter, lefts, rights, top)` | Write what the bands are into the widest one, when there is room. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `grey` | `()` | QColor: The colour of a band in the current theme. |
| `show_closed` | `(plot, time, signal)` | Draw the bands of a signal on a plot, and give the ranges that leave them out the same look. |
| `look_closed` | `(plot, ranges)` | Show time ranges of a plot as closed times that are left out: only their dashed edges. |
