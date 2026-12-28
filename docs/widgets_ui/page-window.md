# `page_window.py`

The look that the windows of the Tools share: a title, cards, and the buttons at the bottom.

---

## Classes

### `PageWindow` *(extends `QDialog`)*

A window with a title and cards. It follows the theme until it is released.

Attributes:
    page (QVBoxLayout): Where the cards go, from top to bottom.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, about='', parent=None)` | Build the window, still without cards. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme. |
| `add_card` | `(self, title='', stretch=0)` | Add a card at the bottom. |
| `add_buttons` | `(self, left, right)` | Add the buttons at the bottom of the window. |

### `ColorField` *(extends `QAbstractButton`)*

Shows a colour and lets the user choose another one with a click.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, color='#000000', title='Choose Color')` | Show a colour. |
| `color` | `(self)` | str: The colour that is shown. |
| `show_color` | `(self, color)` | Show another colour, without saying that the user picked it. |
| `_choose` | `(self)` |  |
| `paintEvent` | `(self, event)` | Draw the colour as a rounded box. |
| `enterEvent` | `(self, event)` | Light up under the mouse. |
| `leaveEvent` | `(self, event)` | Become normal again. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `page_qss` | `(p)` | Style of a window made of cards. |
| `label` | `(text, look='', wrap=False)` | A text. |
| `make_card` | `(title='')` | A frame with a title. |
| `button` | `(text, clicked, look='', tip='')` | A button that is not pressed by Enter in a field next to it. |
| `set_up_table` | `(table, widths, stretched=None, row_height=30)` | Give a table the look of the cards. |
