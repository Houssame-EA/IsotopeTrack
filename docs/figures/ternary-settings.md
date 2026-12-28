# `ternary/settings.py`

The settings of the Ternary figure.

---

## Constants

| Name | Value |
|------|-------|
| `COLORMAPS` | `('YlGn', 'viridis', 'plasma', 'inferno', 'magma', 'cividi…` |
| `CORNERS` | `('Left Corner:', 'Right Corner:', 'Upper Corner:')` |

## Classes

### `TernarySettings` *(extends `SettingsWindow`)*

The settings of the Ternary figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_add_quantity_boxes` | `(self)` |  |
| `_add_color_boxes` | `(self, kind, layout, isotopes)` | Add what the colours stand for, in a box for each type of plot. |
| `_add_format_boxes` | `(self)` |  |
| `_sample_color` | `(self, setting, name, place)` | The usual colour of the dots of a sample; its average has the colour of the dots. |
