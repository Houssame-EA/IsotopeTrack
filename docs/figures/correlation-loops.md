# `correlation/loops.py`

Loops that the user draws around dots of the Correlation figure, each with a line through its dots.

---

## Constants

| Name | Value |
|------|-------|
| `LOOP` | `'#DB2777'` |

## Classes

### `LoopDrawer` *(extends `QObject`)*

Turns what the mouse draws on the plots into loops, as long as the user wants to draw them.

Moving the plots and zooming have to wait until then.

Args:
    canvas (EnhancedGraphicsLayoutWidget): The drawing area.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, canvas)` |  |
| `start` | `(self)` | Let the user draw loops. |
| `stop` | `(self)` | Give the mouse back to the plots. |
| `forget` | `(self)` | Forget a loop that is not closed yet, because the plots are drawn again. |
| `eventFilter` | `(self, watched, event)` | Take the mouse and the escape key. |
| `_begin` | `(self, place)` | Begin a loop in the plot below the mouse. |
| `_add` | `(self, place)` | Add a corner where the mouse is. |
| `_close` | `(self)` | Give the loop to the figure, unless it was only a click. |
| `_drop` | `(self)` | Take the loop that is being drawn off the plot. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `note` | `(text, **about)` | Write what the user did in the log of the clicks. |
