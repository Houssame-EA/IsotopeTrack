# `wrap_row.py`

Rows of widgets that wrap onto more lines when the window is narrow.

---

## Classes

### `WrapRow` *(extends `QWidget`)*

Lays out groups side by side, and moves them to new lines when they do not fit.

Each group keeps its own size; a narrow window or a wide sidebar puts the
groups on two or more lines instead of making the page scroll sideways.

Args:
    groups (list[QWidget]): Widgets placed from left to right.
    spacing (int): Gap between groups and between lines, in pixels.
    parent (QWidget | None): Optional parent widget.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, groups, spacing=12, parent=None)` |  |
| `_split` | `(self, width)` | Number of groups on each line for *width*. |
| `_place` | `(self, lines)` |  |
| `_height` | `(self)` |  |
| `_fit_width` | `(self, width)` |  |
| `event` | `(self, event)` | Place the groups again after one of them got another size. |
| `resizeEvent` | `(self, event)` |  |
| `minimumSizeHint` | `(self)` |  |

### `EqualButtonRow` *(extends `QWidget`)*

Buttons of equal width on one line, or two per line when the window is narrow.

Args:
    buttons (list[QWidget]): Buttons, from left to right.
    spacing (int): Gap between buttons, in pixels.
    parent (QWidget | None): Optional parent widget.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, buttons, spacing=8, parent=None)` |  |
| `_widest` | `(self)` |  |
| `_fit` | `(self, width)` |  |
| `_place` | `(self, per_line)` |  |
| `_height` | `(self)` |  |
| `resizeEvent` | `(self, event)` |  |
| `minimumSizeHint` | `(self)` |  |
