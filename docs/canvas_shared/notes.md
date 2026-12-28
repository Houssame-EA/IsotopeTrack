# `notes.py`

Notes on the canvas.

---

## Constants

| Name | Value |
|------|-------|
| `EMPTY` | `'Double-click to edit…'` |

## Classes

### `StickyNoteItem` *(extends `QGraphicsWidget`)*

A movable, editable sticky note with color, font-size and transparency support.
Right-click empty canvas → Add Note. Double-click to edit.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, text=EMPTY, parent=None)` |  |
| `_current_colors` | `(self)` | Return (bg_color, border_color, text_color) based on current settings. |
| `boundingRect` | `(self)` |  |
| `paint` | `(self, painter, option, widget=None)` |  |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |
| `mouseDoubleClickEvent` | `(self, event)` |  |
| `mousePressEvent` | `(self, event)` |  |
| `_show_context_menu` | `(self, global_pos)` |  |
| `_set_color` | `(self, index)` |  |
| `_set_font_size` | `(self, size)` |  |
| `_toggle_transparent` | `(self)` |  |
| `_delete_self` | `(self)` |  |
