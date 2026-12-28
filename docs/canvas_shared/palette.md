# `palette.py`

The list of nodes on the left of the canvas.

---

## Classes

### `DraggableNodeButton` *(extends `QPushButton`)*

A kind of node in the palette, which can be dragged on the canvas.

Attributes:
    dragged (str | None): The kind of node that is being dragged, for all buttons.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, text, node_type, icon_name=None, color=None)` |  |
| `natural_width` | `(self)` | Width the button needs to show its whole name, icon and padding. |
| `resizeEvent` | `(self, event)` | Shorten the name with an ellipsis when the palette is too narrow for it. |
| `_refresh_style` | `(self)` |  |
| `mousePressEvent` | `(self, event)` |  |

### `_CollapsibleGroup` *(extends `QWidget`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, parent=None)` |  |
| `_apply_theme` | `(self)` |  |
| `addWidget` | `(self, w)` |  |
| `toggle` | `(self)` |  |

### `PaletteGrip` *(extends `QWidget`)*

Thin handle on the right edge of the canvas node list; drag it to resize.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, dialog)` |  |
| `enterEvent` | `(self, event)` |  |
| `leaveEvent` | `(self, event)` |  |
| `paintEvent` | `(self, event)` |  |
| `mousePressEvent` | `(self, event)` |  |
| `mouseMoveEvent` | `(self, event)` |  |
| `mouseReleaseEvent` | `(self, event)` |  |

### `NodePalette` *(extends `QWidget`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `_setup` | `(self)` |  |
| `set_glass` | `(self, on)` | Paint the palette transparent so the frosted column behind it shows. |
| `_apply_palette_theme` | `(self)` |  |
| `required_width` | `(self)` | Palette width at which every node name and group title is fully visible. |
| `_filter` | `(self, text)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `palette_groups` | `()` | Node list shown in the palette and in the canvas right-click menu. |
