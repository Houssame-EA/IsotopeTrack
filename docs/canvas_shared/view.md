# `view.py`

The part of the canvas that is shown: zoom, scrolling and what is dropped on it.

---

## Classes

### `CanvasView` *(extends `QGraphicsView`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `showEvent` | `(self, event)` | Let the canvas move while it can be seen. |
| `hideEvent` | `(self, event)` | Let it rest. |
| `_apply_view_theme` | `(self)` |  |
| `_safe_apply_view_theme` | `(self)` |  |
| `_view_disconnect_theme` | `(self)` |  |
| `_setup_shortcuts` | `(self)` |  |
| `_is_trackpad` | `(event)` | Whether a wheel event comes from a trackpad swipe rather than a mouse wheel. |
| `wheelEvent` | `(self, event: QWheelEvent)` | Swipe on a trackpad to move around; pinch, Cmd/Ctrl + scroll or a mouse wheel to zoom. |
| `viewportEvent` | `(self, event)` | Zoom on a trackpad pinch. |
| `_zoom_by` | `(self, factor)` | Zoom by *factor*, kept between MIN_ZOOM and MAX_ZOOM. |
| `set_zoom` | `(self, value)` |  |
| `fit_content` | `(self)` |  |
| `mousePressEvent` | `(self, event)` |  |
| `mouseMoveEvent` | `(self, event)` |  |
| `mouseReleaseEvent` | `(self, event)` |  |
| `drawBackground` | `(self, painter, rect)` |  |
| `drawForeground` | `(self, painter, rect)` | Draw a centered hint while the canvas has no result blocks yet. |
| `_drag_node_type` | `(self, event)` | Return the node type carried by a drag/drop event, or None. |
| `dragEnterEvent` | `(self, event)` |  |
| `dragMoveEvent` | `(self, event)` |  |
| `dropEvent` | `(self, event)` |  |
| `keyPressEvent` | `(self, event)` |  |
