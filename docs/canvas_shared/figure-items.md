# `figure_items.py`

What is drawn of the figures, the clustering and the AI assistant.

---

## Classes

### `FigureNodeItem` *(extends `NodeItem`)*

The icon of a figure, with a preview of its windows while the mouse is on it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `_node_changed` | `(self)` | Draw the icon again, and take a new picture of the figure the next time when none is open. |
| `_restore_saved_figures` | `(self, wf)` | Rebuild figures saved with the project (no windows opened yet). |
| `paint` | `(self, painter, option, widget=None)` |  |
| `configure_node` | `(self)` | Open the node's figure on double-click. |
| `_make_window` | `(self)` | Make a window with the settings of the node itself. |
| `_figure_views` | `(self)` | Return all of this node's figure views (live or restored). |
| `_current_zoom` | `(self)` |  |
| `_screen_geo` | `(self, pt)` | Available geometry of the screen under ``pt``. |
| `_show_preview` | `(self)` | Show the hover preview for this node. |
| `_show_fan` | `(self)` | Position and show the hover fan above the node, on-screen-clamped. |
| `_focus_figure` | `(self, view)` | Bring the figure picked from the fan to the front. |
| `_close_figure` | `(self, view)` | Kill the figure picked from the fan, then refresh or hide the fan. |
| `_prime_thumbnail` | `(self)` | Build the figure off-screen once (if it has data) so a preview |
| `_node_screen_rect` | `(self)` | This node's bounding box in global screen coordinates. |
| `_start_watch` | `(self)` |  |
| `_watch_cursor` | `(self)` | Hide the popup once the cursor leaves the node and popup areas. |
| `_do_hide` | `(self)` |  |
| `_popup_visible` | `(self)` |  |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverMoveEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` | Stop the open timer; the cursor-watch timer handles hiding. |

### `ClusteringPlotNodeItem` *(extends `FigureNodeItem`)*

The Clustering icon, which also sends its clusters to the nodes it feeds.

Its output (see :mod:`results.cluster.output`) changes when a clustering
finishes, when another algorithm or naming is chosen, and when its input
changes; each time it is pushed to every connected node, and a node fed
by a clustering that no longer matches its input is cleared. Pushes are
collapsed to one per event-loop turn and skipped while a project's links
are being restored, as for the Particle Classifier.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `_schedule_downstream_push` | `(self)` | Queue one push for the end of this event-loop turn. |
| `paint` | `(self, painter, option, widget=None)` | Draw the icon with the number Insights lists its clusters by. |
| `_push_downstream` | `(self)` | Send the current clusters to every node this one feeds. |

### `AIAssistantNodeItem` *(extends `NodeItem`)*

AI sparkle icon.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `paint` | `(self, painter, option, widget=None)` |  |
| `configure_node` | `(self)` |  |
