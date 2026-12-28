# `filter_item.py`

What is drawn of the Particle Filter.

---

## Classes

### `ParticleFilterNodeItem` *(extends `NodeItem, StatusNodeMixin`)*

Funnel icon node item for the Particle Filter.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `itemChange` | `(self, change, value)` | Track scene membership so the node can pull via its links. |
| `paint` | `(self, painter, option, widget=None)` | Draw the teal funnel icon, status badge, stale warning ring |
| `_trigger` | `(self)` | Run the node calculation in a background thread on change. |
| `configure_node` | `(self)` | Open the filter configuration dialog (double-click). |
| `_build_tooltip_lines` | `(self)` | Compose the tooltip content. |
| `_show_tooltip` | `(self)` | Show the floating tooltip next to the cursor. |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverMoveEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |
