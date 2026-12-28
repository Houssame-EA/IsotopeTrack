# `modern_controls.py`

Small custom controls shared by the Settings, Application Log and help windows.

``ToggleSwitch`` is an animated on/off switch drawn in the theme colours,
``mix_colors`` blends two hex colours, and ``chevron_icon`` and ``check_icon``
write small arrow and tick images that a style sheet can use for drop-downs,
spin boxes and check boxes.

---

## Classes

### `ToggleSwitch` *(extends `QAbstractButton`)*

A small animated on/off switch, drawn with the theme colours.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `_get_offset` | `(self) → float` |  |
| `_set_offset` | `(self, value: float) → None` |  |
| `setChecked` | `(self, checked: bool) → None` | Set the state without animating, as when loading a saved value. |
| `_animate` | `(self, checked: bool) → None` |  |
| `sizeHint` | `(self) → QSize` |  |
| `paintEvent` | `(self, _event) → None` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `mix_colors` | `(a: str, b: str, t: float) → QColor` | Return the colour *t* of the way from hex colour *a* to hex colour *b*. |
| `chevron_icon` | `(color: str, up: bool) → str` | Write a small chevron SVG in *color* and return its path for a style sheet. |
| `marks_qss` | `(palette, inside='', boxes=False) → str` | Style sheet with the marks that Qt leaves out of lists, number boxes and checkboxes. |
| `check_icon` | `(color: str) → str` | Write a small check-mark SVG in *color* and return its path for a style sheet. |
