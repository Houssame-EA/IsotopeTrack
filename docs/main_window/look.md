# `look.py`

How the laser images look: what is shown, the colours and the scale, and the row where the user chooses them.

---

## Constants

| Name | Value |
|------|-------|
| `USUAL_COLORS` | `'inferno'` |
| `PANEL_COLORS` | `(('inferno', False), ('viridis', False), ('Blues', True),…` |

## Classes

### `Look`

How the images are drawn.

Attributes:
    colors (str): Name of the colour map.
    reverse (bool): Whether it goes the other way round.
    log (bool): Whether the scale is a log one.
    smooth (bool): Whether the colours go smoothly from pixel to pixel.
    own (bool): Whether each of several images has colours of its own.
    same (bool): Whether several images have the same scale.

| Method | Signature | Description |
|--------|-----------|-------------|
| `map_name` | `(self)` | str: Name of the colour map for Matplotlib. |
| `save` | `(self, settings)` | Keep it for the next start. |
| `saved` | `(cls, settings)` | The look of the last time. |

### `LookRow` *(extends `QWidget`)*

What is shown, and in which colours.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, look, parent=None)` | Make the row. |
| `shows` | `(self)` | str: :data:`ONE` or :data:`RATIO`. |
| `_set` | `(self, name, value)` |  |
| `show_colors` | `(self, look, many)` | Show the colours of the image that the user changes. |
| `show_look` | `(self, look)` | Take over another look, such as that of a file. |
| `_kind_chosen` | `(self, _index=0, tell=True)` |  |
| `list_isotopes` | `(self, names, first)` | Offer the isotopes for a ratio. What the user chose stays chosen. |
| `below` | `(self)` | str \| None: The isotope that the signal is divided by; None without a ratio. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `color_table` | `(name)` | The 256 colours of a colour map, as red, green and blue. |
| `_strip` | `(name)` | A colour map as an icon. |
