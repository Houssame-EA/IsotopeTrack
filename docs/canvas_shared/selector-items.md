# `selector_items.py`

What is drawn of the nodes that choose samples.

---

## Classes

### `SampleSelectorNodeItem` *(extends `NodeItem, StatusNodeMixin`)*

Single beaker icon.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `paint` | `(self, painter, option, widget=None)` |  |
| `_trigger` | `(self)` | Run the node calculation in a background thread on (re)configure. |
| `configure_node` | `(self)` |  |
| `samples_used` | `(self)` | Samples whose results this node shows. |
| `needs_attention` | `(self)` | Pulse when the node's sample (or one of its replicates) is gone from the project. |
| `_build_tooltip_lines` | `(self)` |  |
| `_show_tooltip` | `(self)` |  |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverMoveEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |

### `MultipleSampleSelectorNodeItem` *(extends `NodeItem, StatusNodeMixin`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `paint` | `(self, painter, option, widget=None)` |  |
| `_trigger` | `(self)` | Run the node calculation in a background thread on (re)configure. |
| `configure_node` | `(self)` |  |
| `acknowledge_attention` | `(self)` | Remember the samples the user has seen in the node's dialog. |
| `samples_used` | `(self)` | Samples whose results this node shows. |
| `needs_attention` | `(self)` | Pulse when one of the node's samples is gone or new samples arrived. |
| `_build_tooltip_lines` | `(self)` |  |
| `_show_tooltip` | `(self)` |  |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverMoveEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |

### `BatchSampleSelectorNodeItem` *(extends `NodeItem, StatusNodeMixin`)*

Globe / multi-window icon.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `paint` | `(self, painter, option, widget=None)` |  |
| `_trigger` | `(self)` |  |
| `configure_node` | `(self)` |  |
| `acknowledge_attention` | `(self)` | Remember the windows that were open when the user last opened the node. |
| `samples_used` | `(self)` | A batch gathers every sample of its windows, so it always updates. |
| `needs_attention` | `(self)` | Pulse when a window has been opened since the batch was last opened. |
