# `picture.py`

The large image with its colour bar, the small images and the sketch of the lines.

---

## Constants

| Name | Value |
|------|-------|
| `FONT` | `'Times New Roman'` |
| `NO_SIGNAL` | `{'light': (207, 214, 221), 'dark': (70, 76, 84)}` |
| `FEW_ROWS` | `4` |
| `ONE_TWO_FIVE` | `(1, 2, 5)` |
| `ROOM` | `36` |
| `BESIDE` | `24` |

## Classes

### `_Along` *(extends `pg.AxisItem`)*

The horizontal axis: only as many numbers as there is room for, also in a small panel.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `tickSpacing` | `(self, minVal, maxVal, size)` | Steps of 1, 2 or 5 of a decade, with four short ticks between two numbers. |

### `_Pixels` *(extends `pg.ImageItem`)*

An image of which the colours can go smoothly from pixel to pixel.

| Method | Signature | Description |
|--------|-----------|-------------|
| `paint` | `(self, painter, *args)` |  |

### `LargeImage` *(extends `pg.GraphicsLayoutWidget`)*

The image with its axes in µm, its colour bar and the region that the user can move.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Make the plot, still empty. |
| `apply_theme` | `(self)` | Use the colours of the theme, and the font of the figures. |
| `follow` | `(self, other)` | Zoom and move together with another image, unless both have their real shape. |
| `show_image` | `(self, shown, title='', active=False, left=True, bottom=True)` | Draw an image. |
| `_show_bar` | `(self, shown, style)` | The colour bar with its numbers. |
| `_bar_ticks` | `(layer, look, kind)` | The numbers at the colour bar, None for those of pyqtgraph. |
| `set_region` | `(self, wanted)` | Show the region, or take it away. |
| `take_region` | `(self, other, wanted)` | Put the region where it is in another image, without telling it. |
| `_place_region` | `(self)` | Put the region in the middle of the image; it takes all lines when there are few. |
| `place_region` | `(self, rows, columns)` | Put the region on some pixels. |
| `_set_region` | `(self, left, top, width, height)` |  |
| `_snap` | `(self)` | Put the edges of the region on those of the pixels that it takes. |
| `_region_moved` | `(self, _region)` | The user has let the region go. |
| `region` | `(self)` | tuple[slice, slice] \| None: Rows and pixels in the region; None without one. |
| `_taken` | `(self)` |  |
| `_point` | `(self, place)` | Tell the value of the pixel under the mouse. |

### `SmallImage` *(extends `QAbstractButton`)*

An isotope as a small image; a click shows it large.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, name, parent=None)` | Make the button. |
| `mousePressEvent` | `(self, event)` | Remember whether the user holds the key for several. |
| `keyPressEvent` | `(self, event)` | A key chooses this one alone. |
| `sizeHint` | `(self)` | Room for the image and the line below it. |
| `show_image` | `(self, layer, look, about)` | Show other values. |
| `paintEvent` | `(self, _event)` | Draw the frame, the image, the name and what is said about it. |
| `enterEvent` | `(self, event)` | Show the frame under the mouse. |
| `leaveEvent` | `(self, event)` | Take the frame away again. |

### `StageSketch` *(extends `QWidget`)*

Where the lines are on the stage, with their real length and distance.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Make the sketch, still empty. |
| `show_rows` | `(self, rows)` | Draw other lines. |
| `paintEvent` | `(self, _event)` | Draw the lines, all with the same scale in both directions. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `colored` | `(layer, look)` | An image in colours. |
| `as_qimage` | `(picture)` | A picture of :func:`colored` as ``QImage``. |
| `log_ticks` | `(low, top)` | The numbers at a log scale: 1, 2 and 5 of each decade, or the decades alone when there are many. |
| `_ends_of` | `(row)` | Where a line begins and ends on the stage; a spot is as wide as the laser. |
