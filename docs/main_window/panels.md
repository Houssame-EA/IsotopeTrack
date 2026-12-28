# `panels.py`

The images of the chosen isotopes beside each other, each with its own colour bar.

---

## Constants

| Name | Value |
|------|-------|
| `MOST_PANELS` | `12` |
| `SHAPE` | `1.9` |
| `BESIDE` | `0.55` |

## Classes

### `ImagePanels` *(extends `QWidget`)*

One large image, or a panel for each chosen isotope. All have the same axes and the same region.

Attributes:
    first (LargeImage): The first panel, which is always there.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Make the first panel. |
| `_add` | `(self)` |  |
| `panels` | `(self)` | list[LargeImage]: Those that are shown. |
| `region` | `(self)` | tuple[slice, slice] \| None: Rows and pixels in the region; None without one. |
| `set_region` | `(self, wanted)` | Show the region in all panels, or take it away. |
| `place_region` | `(self, rows, columns)` | Put the region on some pixels, see :meth:`ui.laser.picture.LargeImage.place_region`. |
| `_region_moved` | `(self, moved)` | Put the region at the same place in the other panels. |
| `apply_theme` | `(self)` | Use the colours of the theme. |
| `show_images` | `(self, shown, active=0)` | Draw images. |
| `_best_columns` | `(self)` |  |
| `_arrange` | `(self)` | Give each panel its place in the grid. |
| `resizeEvent` | `(self, event)` | Use other columns when the shape of the room asks for them. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `shape_of` | `(shown)` | Width over height that a panel needs for an image. |
| `columns_for` | `(count, width, height, shape=SHAPE)` | In how many columns some panels have the best shape. |
