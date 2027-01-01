# `node_item.py`

What is drawn of a node, and what nodes with a status have in common.

---

## Classes

### `NodeItem` *(extends `QGraphicsWidget`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, workflow_node, parent=None)` |  |
| `needs_attention` | `(self)` | Whether the node should pulse to ask the user to open it. |
| `acknowledge_attention` | `(self)` | Note that the user opened the node, so what it reported is now seen. |
| `refresh_attention` | `(self)` | Start or stop the pulsing ring to match :meth:`needs_attention`; it rests while the canvas is not seen. |
| `rest` | `(self)` | Stop the pulsing ring, until the node looks again whether it needs attention. |
| `_on_attention_step` | `(self, value)` |  |
| `paint_attention` | `(self, painter, cx, cy, r)` | Draw the amber ring that grows and fades around the node's circle. |
| `paint_icon_node` | `(self, painter, grad_colors, icon_name, label_text, badge_text='', bad` | Paint a circular icon node with its label. |
| `paint_number_badge` | `(self, painter, number)` | Draw the node's Insights number in a small disc on the upper left of its circle. |
| `paint` | `(self, painter, option, widget=None)` |  |
| `_create_anchors` | `(self)` |  |
| `get_anchor` | `(self, channel_name)` |  |
| `boundingRect` | `(self)` |  |
| `shape` | `(self)` |  |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |
| `mousePressEvent` | `(self, event)` |  |
| `show_context_menu` | `(self, global_pos)` |  |
| `_temp_wired_both_ends` | `(self)` |  |
| `remove_and_reconnect` | `(self)` |  |
| `manage_connections` | `(self)` |  |
| `duplicate_node` | `(self)` |  |
| `delete_node` | `(self)` |  |
| `itemChange` | `(self, change, value)` |  |
| `mouseDoubleClickEvent` | `(self, event)` |  |
| `configure_node` | `(self)` |  |

### `CalculationWorker` *(extends `QThread`)*

Runs a node's ``get_output_data()`` off the GUI thread.

The Single- and Multi-Sample selector nodes filter and combine the raw
particle data when their selection is confirmed (the OK button). On large
datasets this can take a noticeable amount of time. Doing it here keeps the
canvas responsive instead of freezing while the calculation runs.

The ``finished_ok`` / ``failed`` signals are emitted from the worker thread
but, because the receiving node lives on the GUI thread, Qt delivers them
back on the GUI thread — so the slots are free to touch the scene/UI.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, compute_fn, parent=None)` |  |
| `run` | `(self)` | Execute the calculation and report the result via a signal. |

### `StatusNodeMixin`

Adds status badge rendering to icon nodes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_status_text` | `(self)` |  |
| `_status_color` | `(self)` |  |
| `_is_calc_busy` | `(self)` | Return True while a background calculation is running. |
| `_run_calculation_async` | `(self)` | Compute this node's output in a background thread, then push the |
| `_on_calc_done` | `(self, result)` | Deliver the freshly computed output to every connected sink. |
| `_finish_refresh` | `(self)` | Report the end of a canvas refresh calculation to whoever asked for it. |
| `_on_calc_failed` | `(self, message)` | Handle a failed background calculation. |
| `_cleanup_finished_worker` | `(self)` | Release the worker that just finished, on the GUI thread. |
| `_cleanup_worker` | `(self, worker)` | Drop a finished worker so it can be garbage-collected. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `warn_before_changes` | `(parent, node)` | Remind the user that applying this node's configuration now may |
