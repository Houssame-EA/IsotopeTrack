# `grip.py`

The short line below the plot of the main window, which makes the plot higher or lower.

---

## Constants

| Name | Value |
|------|-------|
| `LINE` | `(44, 4)` |

## Classes

### `Grip` *(extends `QWidget`)*

A line that the user drags up or down. A double click asks for the automatic height.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Make the line. |
| `enterEvent` | `(self, event)` | Show that it can be dragged. |
| `leaveEvent` | `(self, event)` | Go back to the quiet colour. |
| `mousePressEvent` | `(self, event)` | Begin to drag with the left button. |
| `mouseMoveEvent` | `(self, event)` | Tell how far the mouse is from where it began. |
| `mouseReleaseEvent` | `(self, event)` | End the drag. |
| `mouseDoubleClickEvent` | `(self, event)` | Ask for the automatic height. |
| `paintEvent` | `(self, _event)` | Draw the line in the middle. |
