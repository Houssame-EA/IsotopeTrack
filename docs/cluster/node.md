# `node.py`

The clustering node of the results canvas.

---

## Classes

### `ClusteringPlotNode` *(extends `WorkflowNode`)*

The particles sorted into clusters, which other nodes can use as samples.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `upgrade_restored_config` | `(self)` | Keep a project saved before Auto map size and Linear start as it was. |
| `process_data` | `(self, input_data)` | Take the particles that reach the node, in the chosen units. |
| `get_output_data` | `(self)` | The particles with each cluster as a sample (see :mod:`results.cluster.output`). |
