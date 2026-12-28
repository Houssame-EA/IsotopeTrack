# `to_builder.py`

Figures of the AI assistant on the pages of the Figure Builder.

---

## Constants

| Name | Value |
|------|-------|
| `KIND` | `'figure_builder'` |

## Classes

### `SendsFigures`

The methods of :class:`results.ai.dialog.AIChatDialog` behind the button "Figure Builder" of a figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `send_figure` | `(self, bubble, button)` | Put a figure on a page of the Figure Builder; asks which one when there are some. |
| `_ask_builder` | `(self, there, button)` | Ask which Figure Builder gets a figure. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `builders_of` | `(node)` | The Figure Builders on the canvas of a node, from left to right. |
| `choices` | `(there)` | The names in the menu: each Figure Builder with how full it is, and a new one. |
| `add_to_builder` | `(scene, builder, panels)` | Add a figure to the page of a Figure Builder, and show its window. |
| `new_builder` | `(node, panels)` | Put a new Figure Builder with a figure under a node, and show its window. |
| `_free_place` | `(scene, node)` | The nearest free place under a node. |
