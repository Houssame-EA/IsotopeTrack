# `node.py`

What every node of the results canvas has: a name, a place and its channels.

---

## Classes

### `WorkflowNode` *(extends `QObject`)*

A node of the results canvas, without what is drawn of it.

Args:
    title (str): Name of the node in messages and in the Insights.
    node_type (str): The kind of node, as it stands in a project file.
    has_input (bool): Whether a link can end at the node.
    has_output (bool): Whether a link can begin at the node.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title='', node_type='', has_input=False, has_output=False)` |  |
| `set_position` | `(self, position)` | Move the node, and say so when the place is another one. |
| `configure` | `(self, parent_window)` | Let the user change the node; a node without settings does nothing. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `deep_copy_config` | `(config)` | The settings of a node as a copy that shares nothing with them. |
