# `glass_card.py`

A card of frosted glass that slides in over a window.

---

## Constants

| Name | Value |
|------|-------|
| `SLIDE_MS` | `320` |
| `SEE_THROUGH` | `{'light': 0.34, 'dark': 0.4}` |
| `SHADOW` | `26` |
| `SHADOW_DOWN` | `8` |
| `CHANGING` | `frozenset((QEvent.Type.Enter, QEvent.Type.Leave, QEvent.T…` |
| `COARSER` | `18` |

## Classes

### `_Shadow` *(extends `QGraphicsEffect`)*

A soft shadow below a card.

The card is kept as one picture with its shadow, until something in it
changes. The plot behind it can so be zoomed and moved without drawing the
card and its shadow again each time.

Args:
    radius (int): Radius of the corners of the card.
    card (GlassCard): The card.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, radius, card)` |  |
| `boundingRectFor` | `(self, rect)` | The card with the room for its shadow. |
| `forget` | `(self)` | Forget the picture, because something in the card has changed. |
| `sourceChanged` | `(self, flags)` | Forget the picture when the card gets another size. |
| `draw` | `(self, painter)` | Draw the picture, made again when it is needed. |
| `_with_shadow` | `(self, face, sharp)` | The card over a dark shape with its form, which is blurred by making it small and large again. |

### `GlassCard` *(extends `QFrame`)*

A rounded card through which the window behind it can be seen, blurred.

It is a child of the window, next to the widget that fills it, of which it
takes the picture. :meth:`appear` and :meth:`move_to` are what
:class:`tools.toast.ToastManager` calls to place it.

The card is drawn once and kept, see :class:`_Shadow`. After a text or a
curve in it got another value, :meth:`changed` has to be called; the mouse
and the keyboard are followed by the card itself.

Args:
    window (QWidget): Window that the card belongs to.
    behind (QWidget | None): What fills the window, None for the central
        widget of a QMainWindow.
    radius (int): Radius of the corners.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, behind=None, radius=18)` |  |
| `changed` | `(self)` | Draw the card again, because something in it is different now. |
| `childEvent` | `(self, event)` | Follow what happens to each part that is put in the card. |
| `eventFilter` | `(self, part, event)` | Draw the card again when the mouse or the keyboard changes one of its parts. |
| `appear` | `(self, target)` | Slide in from the right edge of the window. |
| `move_to` | `(self, target)` | Go to another place, such as when the window gets another size. |
| `_go` | `(self, target, duration)` |  |
| `look_behind_soon` | `(self, *_)` | Take the picture of what is behind again, once it has stopped changing. |
| `look_behind` | `(self)` | Take the picture of what is behind the card, and blur it. |
| `paintEvent` | `(self, event)` | Draw the blurred picture, the colour of the glass over it and a thin edge. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
