# `figure_tools.py`

What can be done with the figures of the clustering window: pop out, edit, export, copy.

---

## Classes

### `FigurePart`

The right-click menu of the figures, their editor and their own windows.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_ctx_menu` | `(self, pos, tab)` |  |
| `_pop_out_figure` | `(self, tab: str)` | Redraw the requested figure into a standalone resizable window. |
| `_edit_figure` | `(self, tab: str)` | Open the per-figure display settings dialog. |

### `SafeFigureCanvas` *(extends `FigureCanvas`)*

FigureCanvas subclass that tolerates being shown before it has a window.

``FigureCanvasQT.showEvent`` does ``self.window().windowHandle()`` and then
installs an event filter on the result to track device-pixel-ratio changes.
When the canvas is shown while its top-level widget does not yet have a
native window — which happens for canvases built inside a tab page or a
not-yet-mapped dialog — ``windowHandle()`` returns ``None`` and the
attribute access raises ``AttributeError``.

Swallowing it keeps the dialog alive, but the event filter is then never
installed, so the canvas will not follow a move to a screen with a
different pixel ratio. Rather than lose that permanently, remember that
the setup was skipped and retry on the next show, by which point the
native window normally exists.

| Method | Signature | Description |
|--------|-----------|-------------|
| `showEvent` | `(self, event)` |  |
| `resizeEvent` | `(self, event)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `popout_button` | `(slot)` | Return the small "Pop out" button that opens a tab's figure in its own window. |
