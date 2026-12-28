# `panel/placing.py`

Where a new branch of nodes goes on the canvas.

---

## Constants

| Name | Value |
|------|-------|
| `_NODE_SLOT_W` | `150` |
| `_NODE_SLOT_H` | `125` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `find_source_node` | `(scene) → object \| None` | Find the node a newly added plot node should be wired to. |
| `_item_box` | `(scene, item) → tuple[float, float, float, float]` | The ``(left, top, right, bottom)`` of a node item, by the scene's own rule when it has one. |
| `place_branch` | `(scene, nodes, source=None) → None` | Put a freshly added branch on the first free row beside its source. |
