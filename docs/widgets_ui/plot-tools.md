# `plot_tools.py`

What the plots of the app have in common: the View All button, and what is under the mouse.

---

## Constants

| Name | Value |
|------|-------|
| `NEAR` | `20` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `part_at` | `(plot, place)` | What is at a place of a plot, for :func:`widget.plot_settings.open_plot_settings`. |
| `add_view_all_button` | `(widget, callback, tooltip='Auto-scale (View All)')` | Overlay the signal plot's View All button in the top-right corner of a plot. |
| `place_view_all_button` | `(widget, btn)` | Keep a View All button in the top-right corner of its plot. |
