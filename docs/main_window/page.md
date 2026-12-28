# `page.py`

The panels of the main window below each other.

---

## Constants

| Name | Value |
|------|-------|
| `SPACING` | `6` |
| `PLOT_SHARE` | `0.6` |
| `GRIP` | `14` |
| `CHOSEN` | `'panels/plot_height'` |

## Classes

### `Page` *(extends `QScrollArea`)*

The plot with the panels below it. It scrolls when the window is too low for all of them.

What a hidden panel leaves free goes to the open panels that can use it, and stays empty when there is none.
The plot keeps its height, so that it does not jump when a panel is hidden. The user can drag the line below
the plot to give it another height, which is kept for the next start.

Attributes:
    chosen (int): The height that the user gave the plot, in pixels; 0 for the automatic one.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, plot, *panels)` | Put the panels in their places. |
| `_grab` | `(self)` |  |
| `_choose` | `(self, height)` | Give the plot a height that stays. |
| `_keep` | `(self)` |  |
| `reset_height` | `(self)` | Go back to the automatic height. |
| `eventFilter` | `(self, watched, event)` | Share the height again when a panel needs another one, and keep the line below the plot. |
| `resizeEvent` | `(self, event)` | Share the new height. |
| `_share` | `(self)` | Keep the plot as high as when every panel is open, and leave the rest to the open panels. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings` | `()` |  |
