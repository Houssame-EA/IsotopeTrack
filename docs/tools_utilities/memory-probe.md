# `memory_probe.py`

Memory readings of the app, written to the log after canvas actions.

Each canvas action (node added, linked or deleted, figure opened, canvas
closed) schedules one reading a moment later, once the data has reached the
nodes. A reading gives the memory the system counts for the app, the
particles the main window holds, and the particles the canvas nodes hold,
split into the main window's own particles and copies made for the nodes.

---

## Constants

| Name | Value |
|------|-------|
| `DELAY_MS` | `1500` |
| `_WATCHED_ACTIONS` | `('DATA_OP', 'DIALOG_OPEN', 'DIALOG_CLOSE', 'NEW_WINDOW', …` |

## Classes

### `_TaskVmInfo` *(extends `ctypes.Structure`)*

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_macos_footprint` | `()` | App memory as Activity Monitor's Memory column shows it (``phys_footprint``). |
| `_ps_rss` | `()` | Resident memory from the ``ps`` command. |
| `_linux_rss` | `()` | Resident memory from ``/proc/self/status``. |
| `_windows_private` | `()` | Private bytes, as Task Manager's Memory column shows them. |
| `process_memory_mb` | `()` | Memory the system counts for this app, in MB. |
| `_node_particles` | `(node)` | Particle lists a canvas node holds: what reached it and its batch data. |
| `_node_figures` | `(node)` | Figure windows a node keeps alive. |
| `canvas_snapshot` | `(main_window, canvas_dialog=None)` | Counts of the particles held by the main window and by the canvas. |
| `report` | `(reason='')` | Write one memory reading to the log. |
| `_flush` | `()` |  |
| `schedule` | `(reason)` | Take a reading a moment from now; actions in quick succession share one. |
| `on_action` | `(action_type, description)` | User-action listener: schedule a reading after canvas actions. |
| `watch_canvas` | `(canvas_dialog)` | Follow a canvas dialog: readings after its actions, and one right away. |
