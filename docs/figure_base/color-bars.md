# `color_bars.py`

Which value has which colour in a Matplotlib figure, and the bar that shows it.

---

## Constants

| Name | Value |
|------|-------|
| `PALE` | `0.87` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `clear_colors` | `(name)` | The colours of a colour map, without the pale ones at its ends. |
| `color_scale` | `(values, log=False, low=None, high=None)` | Find which value has which colour. |
| `add_color_bar` | `(figure, colors, label, config, axes=None, place=None)` | Show which value has which colour. |
| `log_tick` | `(value, _=None)` | A number at a logarithmic scale: plain for everyday numbers, else ``a × 10ⁿ``. |
