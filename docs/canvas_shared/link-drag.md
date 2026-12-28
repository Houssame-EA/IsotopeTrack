# `link_drag.py`

Drawing a link on the results canvas with the mouse.

---

## Constants

| Name | Value |
|------|-------|
| `SNAP` | `70` |
| `NOWHERE` | `QPointF(-1000000000.0, -1000000000.0)` |

## Classes

### `LinkDrag`

A link that the user draws from the output of a node to the input of another one.

Args:
    scene (CanvasScene): The canvas.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, scene)` |  |
| `active` | `(self)` | bool: Whether a link is being drawn. |
| `show_near` | `(self, place)` | Make the port that is closest to the mouse larger, and the one that it left smaller again. |
| `start` | `(self, port, place)` | Begin a link, and show the ports where it can end. |
| `move` | `(self, place)` | Let the end of the link follow the mouse, or jump to a port near it. |
| `finish` | `(self, place)` | Take the drawn link away, and link the nodes when it ends at a port. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_nearest` | `(ports, place, reach)` | The port that is closest to a place, or None when all are too far. |
