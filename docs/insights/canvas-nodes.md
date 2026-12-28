# `canvas_nodes.py`

What the numbered nodes of the results canvas hold for the Insights: checked samples and clusters.

---

## Constants

| Name | Value |
|------|-------|
| `MAX_SELECTOR_NODES` | `10` |
| `SELECTOR_TYPES` | `('sample_selector', 'multiple_sample_selector')` |
| `CLUSTER_TYPES` | `('clustering_plot',)` |
| `CLUSTER_SEP` | `' · '` |

## Classes

### `OneNode`

A scene holding one node, for reading that node's own replicate groups.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node)` | Hold *node* as the only workflow node. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `find_batch_node` | `(scene)` | Find the batch node feeding the canvas, if there is one. |
| `without_repeats` | `(seq) → list[str]` | Drop duplicates and falsy entries while preserving order. |
| `cluster_nodes` | `(scene) → list` | The Clustering nodes on the canvas, in the order they were added. |
| `cluster_pool` | `(node) → dict` | What a Clustering node sends on, split into one Insights sample per group and replicate. |
| `cluster_groups` | `(node) → dict[str, str]` | The group, a sample the Clustering node sends on, of each Insights sample of :func:`cluster_pool`. |
| `cluster_count` | `(node) → int` | How many clusters, Unclassified apart, a Clustering node sends on. |
| `clustering_summary` | `(node) → tuple` | How a Clustering node made the clusters it sends on, as ``(name, value)`` pairs. |
| `cluster_of` | `(name: str) → str` | The cluster of an Insights sample named ``cluster``, ``cluster · sample`` or ``cluster · sample · replicate``. |
| `selector_nodes` | `(scene) → list` | The Single and Multi-Sample nodes on the canvas, in the order they were added. |
| `checked_samples` | `(node) → list[str]` | The samples a selector node has checked. |
| `node_number` | `(node) → int` | The number a selector node shows on the canvas, or 0 when it has none. |
| `numbered_selectors` | `(scene) → list` | The numbered Single and Multi-Sample nodes and Clustering nodes, in number order. |
| `find_selector` | `(scene, number: int)` | The selector or Clustering node carrying *number*, or ``None``. |
| `node_labels` | `(node) → tuple[str, ...]` | The isotope labels a selector node sends on; empty when it keeps every element. |
| `canvas_samples` | `(scene) → tuple[list[str], int]` | The samples checked across the canvas's selector nodes. |
