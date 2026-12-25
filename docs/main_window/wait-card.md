# `wait_card.py`

What the user sees while the app works: a card on the locked window.

:class:`WaitCover` darkens a locked window and shows how far the work is. For
work that lets the user prepare a calibration meanwhile, its card has a button
for each window that stays free, and :class:`WaitStrip` shows the same
progress at the bottom of those windows. :mod:`ui.busy_lock` puts both on the
windows and keeps them up to date.

---

## Constants

| Name | Value |
|------|-------|
| `NOTE` | `'Please wait. The window is locked until this is finished.'` |
| `BESIDE_OFFER` | `'While you wait, you can already prepare the calibration:'` |
| `BESIDE_NOTE` | `'The rest of the window is locked until this is finished.'` |
| `STRIP_NOTE` | `'You can work here meanwhile'` |
| `STRIP_DONE` | `'Finished. Go back to the main window to continue.'` |
| `CARD_WIDTH` | `480` |
| `STRIP_TEXT_WIDTH` | `210` |

## Classes

### `Beside` *(extends `NamedTuple`)*

A window the user may use while the main window is locked.

### `WaitCover` *(extends `QWidget`)*

Dims one window and shows the "please wait" card in the middle of it.

The card is filled before it shows, and then painted as a whole. A bar
paints itself at once when its value changes, so on a card that still
waits to be painted the title and the bar would show up alone for a
moment, without the card around them.

Args:
    window (QWidget): Window to cover.
    state (tuple): Title, text and percent, see :meth:`set_state`.
    beside (tuple[Beside]): Windows the user may open from the card.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, state, beside=())` |  |
| `_button` | `(self, entry)` | A button that opens one of the windows that stay free. |
| `set_state` | `(self, title, text, percent)` | Update the card. |
| `set_percent` | `(self, percent)` | Move only the bar; see :meth:`set_state`. |
| `remove` | `(self)` | Take the cover off its window. |
| `_place` | `(self)` |  |
| `_center` | `(self)` |  |
| `eventFilter` | `(self, obj, event)` | Follow the size of the window. |
| `paintEvent` | `(self, event)` | Darken the window. |

### `WaitStrip` *(extends `QFrame`)*

One line at the bottom of a free window that shows how far the work is.

Args:
    window (QWidget): Window to put it in, below what the window shows.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `_restyle` | `(self, *_)` |  |
| `set_state` | `(self, title, text, percent)` | Show how far the work is; see :meth:`WaitCover.set_state`. |
| `set_percent` | `(self, percent)` | Move only the bar; see :meth:`WaitCover.set_state`. |
| `set_done` | `(self)` | Say that the work is finished, until the window is hidden. |
| `remove` | `(self)` | Take the strip out of its window. |
| `eventFilter` | `(self, obj, event)` | Go away with the window once the work is finished. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_bar` | `()` | A bar that looks like the one at the bottom right of the main window. |
