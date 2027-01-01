# `scene.py`

The nodes of the results canvas and the links between them.

---

## Constants

| Name | Value |
|------|-------|
| `BASE` | `QRectF(-2000, -2000, 4000, 4000)` |
| `MARGIN` | `1500` |
| `NUMBERED` | `('sample_selector', 'multiple_sample_selector', 'clusteri…` |
| `COPIED` | `('config', 'selected_sample', 'selected_isotopes', 'sum_r…` |
| `GROUP_ICONS` | `{'DATA PROCESSING': ('fa6s.flask', DS.INDIGO), 'VISUALIZA…` |

## Classes

### `CanvasScene` *(extends `QGraphicsScene`)*

The nodes, the links and the notes, and what the user does with them.

Attributes:
    workflow_nodes (list[WorkflowNode]): The nodes.
    workflow_links (list[WorkflowLink]): The links.
    node_items (dict): Node → what is drawn of it.
    link_items (dict): Link → what is drawn of it.
    moving (bool): Whether the dots and rings move, because the canvas can be seen.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` | Make an empty canvas. |
| `_look_at_size` | `(self, _regions)` | Fit the reachable part of the canvas to the nodes, a moment after the last change. |
| `add_node` | `(self, node, place)` | Put a node on the canvas. |
| `add_node_of_type` | `(self, kind, place)` | Put a new node on the canvas, on the nearest point of the grid. |
| `_give_number` | `(self, node)` | Give a node that Insights looks through a number that no other node has; one from a project keeps its own. |
| `delete_node` | `(self, item)` | Take a node with its links from the canvas; undoing it brings back both. |
| `clear_workflow` | `(self)` | Take everything from the canvas, also what could be undone, and let go of all data. |
| `duplicate_node` | `(self, item)` | Put a copy of a node next to it, with the same settings and no links. |
| `remove_and_reconnect_temp` | `(self, item)` | Take a Temp Node away and link the node before it to those after it. |
| `add_link` | `(self, source, channel, sink, sink_channel)` | Link two nodes and send the data of the first one to the second one. |
| `_may_be_linked` | `(self, link)` | Whether two nodes go together; tells the user why not when that is not plain to see. |
| `delete_link` | `(self, item)` | Take a link from the canvas; a node that nothing feeds any more forgets its data. |
| `holds_data` | `(self)` | bool: Whether no data goes over the links at the moment. |
| `data_held` | `(self)` | Send no data while several links change; :meth:`flush_data_flow` sends it afterwards. |
| `restoring` | `(self)` | Take the links of a project as they are, and send no data meanwhile. |
| `send_over` | `(self, link)` | Send the data of a node over one link, unless data is held. |
| `flush_data_flow` | `(self)` | Send the data of every node over all its links, once. |
| `refresh_sources` | `(self, changed_samples=None, progress=None)` | Work out again the nodes that use changed samples, see :func:`results.canvas.flow.refresh_sources`. |
| `set_moving` | `(self, on)` | Move what moves on the canvas, or let it rest while nobody sees it. |
| `_move_dots` | `(self)` | Move the dots of every link a little further. |
| `refresh_attention` | `(self)` | Let every node look whether the user should open it, such as after samples were added. |
| `_units_changed` | `(self, *_)` | Let every figure draw in the new units. |
| `_remember` | `(self, what, undone, kind, text, details)` | Keep how to undo a step of the user and write it in the log, unless it is itself part of an undo. |
| `_without_undo` | `(self)` | Do several steps as a part of another one, which is undone as a whole. |
| `undo` | `(self)` | Undo the last step: a node or a link that was added or deleted, or nodes that were arranged. |
| `fit_scene_rect` | `(self)` | Let the canvas reach as far as its nodes and notes, with a margin. |
| `node_box` | `(item)` | The left, top, right and lower end of a node on the canvas. |
| `node_boxes` | `(self, skip=())` | The boxes of all nodes, without those in *skip*. |
| `arrange_nodes` | `(self, animate=True)` | Put the nodes in columns, each to the right of those that feed it. Notes stay where they are. |
| `_move_to` | `(self, places, animate=True)` | Move nodes. |
| `_selected` | `(self, kind)` | The selected items of a kind. |
| `_count_selected` | `(self)` |  |
| `select_all_items` | `(self)` | Select all nodes and links. |
| `delete_selected_items` | `(self)` | Delete the selected links, nodes and notes. |
| `duplicate_selected_nodes` | `(self)` | Copy the selected nodes, and select the copies. |
| `keyPressEvent` | `(self, event)` | Undo, delete, copy, select or arrange. |
| `contextMenuEvent` | `(self, event)` | Open the menu of the empty canvas: add a node or a note, arrange, undo. |
| `addItem` | `(self, item)` | Draw something. A note is kept here too, because Qt lets go of one that nobody holds. |
| `removeItem` | `(self, item)` | Take away what is drawn. |
| `add_note` | `(self, place)` | Put an empty note on the canvas. |
| `mousePressEvent` | `(self, event)` | Begin a link at an output. |
| `mouseMoveEvent` | `(self, event)` | Draw the link further, or show the port near the mouse. |
| `mouseReleaseEvent` | `(self, event)` | End the link. |
