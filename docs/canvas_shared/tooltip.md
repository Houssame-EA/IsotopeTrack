# `tooltip.py`

The box with the samples and isotopes of a node, shown while the mouse is on it.

---

## Classes

### `ModernNodeTooltip` *(extends `QWidget`)*

Custom floating tooltip with glow effect.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `set_content` | `(self, lines, accent_color=None)` |  |
| `_recompute_size` | `(self)` |  |
| `_title_font` | `(self)` |  |
| `_body_font` | `(self)` |  |
| `paintEvent` | `(self, event)` |  |
