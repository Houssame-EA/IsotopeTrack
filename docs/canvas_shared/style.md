# `style.py`

The colours, sizes and style sheets of the results canvas.

---

## Constants

| Name | Value |
|------|-------|
| `GROUP_TAG_COLORS` | `['#0072B2', '#E69F00', '#009E73', '#D55E00', '#CC79A7', '…` |

## Classes

### `DS`

| Method | Signature | Description |
|--------|-----------|-------------|
| `font` | `(size=None, bold=False)` |  |
| `pen` | `(color, width=1.0)` |  |
| `brush` | `(color)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `dialog_style` | `()` | Dialog stylesheet synced to the current app theme. The canvas itself |
| `chrome_style` | `(glass=False)` | Stylesheet for the canvas dialog chrome (header, palette, statusbar). |
| `restyle` | `(widget, css)` | Give a widget a style sheet, unless it already has that one. |
| `menu_style` | `()` | The style sheet of the menus of the canvas. |
| `mixed` | `(one, other)` | The colour between two others. |
| `keys` | `(shortcut)` | A shortcut as it is written on this computer: ``"Ctrl+L"`` is ``"⌘L"`` on a Mac. |
