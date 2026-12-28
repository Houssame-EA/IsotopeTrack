# `previews.py`

The small pictures of the figures of a node, shown while the mouse is on it.

---

## Classes

### `FigurePreviewPopup` *(extends `QWidget`)*

Small framed thumbnail preview of a node's figure, shown on hover.

Styled like the figure cards in the spread prototype: a compact white card
with rounded corners, a soft drop shadow and the plot tucked inside.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `set_pixmap` | `(self, pm, accent=None)` | Set the preview thumbnail and resize the card to fit it. |
| `paintEvent` | `(self, event)` | Paint a soft-shadowed white card with the figure thumbnail inside. |

### `_FanCardItem` *(extends `QGraphicsObject`)*

One animated figure card in the hover fan (rotates/scales into place).

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, view, accent, pm)` |  |
| `boundingRect` | `(self)` |  |
| `paint` | `(self, p, opt, widget=None)` | Draw the white card, the clipped plot image, the accent border and |
| `mousePressEvent` | `(self, event)` | Emit ``killed`` when the ✕ is clicked, otherwise ``selected``. |
| `hoverEnterEvent` | `(self, event)` |  |
| `hoverLeaveEvent` | `(self, event)` |  |
| `_scale_to` | `(self, scale)` | Animate the card to ``scale`` (used for the hover pop). |
| `animate_to` | `(self, pos, rot, scale, opac, delay, dur=440)` | Animate position, rotation, scale and opacity together (after an |

### `FigureFanPopup` *(extends `QWidget`)*

Hover fan of a node's open figures: spread, animated cards you pick/kill.

Mirrors the spread prototype: cards emerge from a pivot near the node and
fan out (rotation + scale + fade), staggered.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `eventFilter` | `(self, obj, event)` | Forward viewport enter/leave to the on_enter/on_leave callbacks. |
| `has_cards` | `(self)` | True if the fan currently holds any figure cards. |
| `_placeholder_pixmap` | `(self, w, idx, accent)` | A neutral 'Figure N' card image for a restored figure with no thumbnail. |
| `set_views` | `(self, views, accent, zoom=1.0)` | Build one card per figure view and fan them out around a pivot. |
| `enterEvent` | `(self, event)` |  |
| `leaveEvent` | `(self, event)` |  |
