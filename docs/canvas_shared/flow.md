# `flow.py`

How the particles go from node to node over the links of the results canvas.

---

## Constants

| Name | Value |
|------|-------|
| `BATCH_DATA` | `('batch_samples', 'batch_particle_data', 'batch_sample_da…` |
| `READ_BY_INSIGHTS` | `('batch_particle_data', 'saved_cluster_state', '_insights…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `send_over` | `(link)` | Send the data of a node over one link. |
| `send_all` | `(nodes, links)` | Send the data of every node over all its links, once, beginning with the nodes that have no input. |
| `_from_the_sources` | `(nodes, links)` | The nodes, each after those that feed it. Nodes in a circle, which should not be there, come last. |
| `_worked_out_once` | `(nodes)` | Let every node work out its data once, however many nodes ask for it. |
| `forget_input` | `(node, links)` | Let a node that nothing feeds any more forget its particles, and those that a Temp Node feeds. |
| `_forget` | `(node, links)` |  |
| `let_go` | `(node)` | Let go of all data and figure windows of a node that is taken from the canvas. |
| `forget_findings` | `()` | Let the Insights look through the particles again the next time. |
| `refresh_sources` | `(scene, changed=None, progress=None)` | Work out again the sample and Batch Windows nodes that use changed samples. |
| `_uses` | `(item, changed)` | Whether the node of an item uses one of the changed samples; one that cannot tell counts as if it did. |
