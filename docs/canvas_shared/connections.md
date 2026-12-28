# `connections.py`

The window in which the links of a node are changed.

---

## Classes

### `ManageConnectionsDialog` *(extends `QDialog`)*

Right-click "Manage Connections" — one checkbox per current link on
this node, checked = keep. Everything is staged locally and only
applied to the scene graph on OK; Cancel touches nothing. "Create Temp
Node" is the one exception — it's a distinct, deliberate compound
action (add a node + rewire several links) and commits immediately
rather than waiting for OK.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, scene, node, parent=None)` |  |
| `_restyle_base` | `(self)` | Re-apply the dialog's base stylesheet after a theme switch. |
| `_current_output_links` | `(self)` |  |
| `_current_input_links` | `(self)` |  |
| `_temp_connectivity_summary` | `(self)` | Human-readable description of this Temp Node's current, |
| `_build` | `(self)` |  |
| `_section_label` | `(text)` |  |
| `_muted_label` | `(text)` |  |
| `_toggle_all` | `(self, checks)` |  |
| `_create_temp_node` | `(self)` | Insert a TempPassThroughNode between this node and the checked |
| `_apply_and_accept` | `(self)` |  |
