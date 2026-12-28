# `panel/menus.py`

The menus of the panel: the node, the kind of plot and the element.

---

## Constants

| Name | Value |
|------|-------|
| `_FILTER_KEY` | `'insights/plot_filter'` |

## Classes

### `MenusPart`

Which node, plot type and element the panel searches or shows, each with its menu.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_update_types_label` | `(self)` | Say on the plot types button what is being shown. |
| `_sync_filter_actions` | `(self)` | Tick the menu item matching the current filter. |
| `_fill_focus_menu` | `(self, symbols: list[str])` | List the elements that can be searched around, and mark the current one. |
| `current_focus` | `(self) → str` | Return the element symbol being searched around, or an empty string. |
| `set_focus` | `(self, symbol: str)` | Search around one element, or every element when *symbol* is empty. |
| `current_filter` | `(self) → str \| None` | Return the plot type being shown, or ``None`` for all of them. |
| `_set_filter` | `(self, node_type: str \| None)` | Show one plot type, or all of them. |
| `_pick_filter` | `(self, node_type: str \| None)` | Show the plot type picked from the menu, and log the choice. |
| `_node_entries` | `(self) → tuple` | ``(number, title, size)`` of every numbered node on the canvas. |
| `_sync_nodes` | `(self) → bool` | Follow the numbered nodes on the canvas; return whether the searched node changed. |
| `_fill_node_menu` | `(self)` | List "All" (every loaded sample) and every numbered node. |
| `_refill_node_menu_later` | `(self)` | Rebuild the node menu once it has closed, if nodes changed while it was open. |
| `current_node` | `(self) → int` | Return the number of the node searched, or 0 when searching across all of them. |
| `set_node` | `(self, number: int)` | Search one numbered selector node, or every one when *number* is 0. |
| `_pick_node` | `(self, number: int)` | Search the node picked from the menu, and log the choice. |
| `_pick_focus` | `(self, symbol: str)` | Search around the element picked from the menu, and log the choice. |
| `_update_chip_counts` | `(self)` | Write how many findings each plot type has into the menu. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `load_filter` | `() → str \| None` | Read the plot type the user last chose to show, or ``None`` for all. |
| `_save_filter` | `(node_type: str \| None) → None` | Remember which plot type the user chose to show. |
