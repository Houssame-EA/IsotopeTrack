# `network/window.py`

The window of the Network figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_labels', 'Labels Beside Nodes'), ('show_edge_coun…` |
| `EDGE` | `0.55` |
| `BEND` | `0.45` |

## Classes

### `NetworkWindow` *(extends `MatplotlibWindow`)*

The isotopes of every sample on a circle, with a line between those that go together.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_draw` | `(self, config)` |  |
| `_draw_network` | `(self, axes, network, config)` | Draw the network of one sample. |
| `_heading` | `(self, network, config)` | What stands above a network: the sample, and how many edges it has. |
| `_add_legend` | `(self, links, config)` | Explain the colours of the edges, below the networks. |
| `_room` | `(self)` | Leave room for the legends, below and at the right side. |
| `_lay_out` | `(self)` | Draw the legend of the node sizes as large as the nodes are. |
| `_draw_sizes` | `(self, config)` | Draw three nodes with the amounts that they stand for, on the right side. |
| `_amount_text` | `(self, smallest, times)` | An amount in the legend of the node sizes: a number, or with several samples a multiple. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_side` | `(way, positive, negative)` | How a name stands at its node: on the outer side of the circle, or centred at its top and bottom. |
