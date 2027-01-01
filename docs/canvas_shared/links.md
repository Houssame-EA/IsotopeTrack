# `links.py`

The links between the nodes, and the ports where they begin and end.

---

## Classes

### `WorkflowLink` *(extends `QObject`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, source_node, source_channel, sink_node, sink_channel)` |  |
| `ends` | `(self)` | The two nodes and their channels: ``(source, channel, sink, channel)``. |
| `get_data` | `(self)` |  |

### `AnchorPointSignals` *(extends `QObject`)*

### `AnchorPoint` *(extends `QGraphicsEllipseItem`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent, channel_name, is_input=True)` |  |
| `_apply_style` | `(self, hover=False)` |  |
| `set_near` | `(self, on)` | Grow the port while the pointer is close to it, so it is easy to grab. |
| `paint` | `(self, painter, option, widget=None)` | Draw the port as a small grey dot: hollow for an input, filled for an output. |
| `itemChange` | `(self, change, value)` |  |
| `shape` | `(self)` | Creates an invisible, larger hitbox for easier clicking and dragging. |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |
| `set_drag_target` | `(self, state)` | Highlight this input port while a connection is being dragged. |

### `LinkCurveItem` *(extends `QGraphicsWidget`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `move_dots` | `(self, place)` | Draw the dots at another place. |
| `set_curve_path` | `(self, path)` |  |
| `set_pen` | `(self, pen)` |  |
| `boundingRect` | `(self)` |  |
| `paint` | `(self, painter, option, widget=None)` | Draw the link and three small dots that keep moving along it. |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |

### `LinkItem` *(extends `QGraphicsWidget`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `set_source_anchor` | `(self, anchor)` |  |
| `set_sink_anchor` | `(self, anchor)` |  |
| `let_go` | `(self)` | Stop following both ends, before the link is taken from the canvas. |
| `set_workflow_link` | `(self, link)` |  |
| `__update_curve` | `(self)` |  |
| `current_pen` | `(self)` | Pen for the link in its current state. |
| `boundingRect` | `(self)` |  |
| `shape` | `(self)` |  |
| `mousePressEvent` | `(self, event)` |  |
| `_show_ctx` | `(self, pos)` |  |
| `delete_connection` | `(self)` |  |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |
| `itemChange` | `(self, change, value)` |  |
| `mouseDoubleClickEvent` | `(self, event)` |  |
