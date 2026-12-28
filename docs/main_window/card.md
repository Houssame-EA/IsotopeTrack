# `card.py`

The square card of a warning, and the small button of each kind of warning.

---

## Constants

| Name | Value |
|------|-------|
| `WIDTH` | `356` |
| `INSIDE` | `WIDTH - 32` |

## Classes

### `Message`

What a card says about one problem.

Attributes:
    key (object): Tells it from the others, so that the card stays on it.
    isotope (str): Such as ``"⁵⁶Fe"``.
    place (str): Where the problem is, such as ``"in Sample 1"``.
    value (str): The one number that matters, such as ``"−35 %"``.
    sketch (Sketch): A small drawing of it.
    ends (tuple[str, str]): What is at the left and the right of the drawing.
    fact (str): When, or above what, in a few words.
    advice (str): What helps, or what was done.
    solved (bool): Nothing is left to do.
    calm (bool): It only tells something; the other warnings of its kind decide whether all is done.
    more (str): A longer text for the mouse over the fact.
    show (callable | None): Shows it in the window.
    action (str): The button that does what is advised.
    action_tip (str): A longer text for the mouse over it.
    act (callable | None): Does it; takes what was typed.
    entry (str | None): What to type, None when there is nothing.
    typed (str): What stands there at first.

### `_Sign` *(extends `QWidget`)*

The sign of the card.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, size=20)` |  |
| `paintEvent` | `(self, event)` | Draw it. |

### `WarningCard` *(extends `GlassCard`)*

Shows a :class:`Message`: which isotope, how much, a drawing, and what to do.

Args:
    window (QWidget): Window that it belongs to.
    behind (QWidget | None): See :class:`ui.widgets.glass_card.GlassCard`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, behind=None)` |  |
| `_label` | `(name)` |  |
| `_button` | `(text)` |  |
| `_small` | `(text, tip)` |  |
| `_arrange` | `(self)` |  |
| `show_message` | `(self, title, message, page, pages)` | Show another message. |
| `_name_place` | `(self, text)` | Show the place beside the isotope, or in a line of its own when it is long. |
| `_font` | `(self, pixels, bold=False)` |  |
| `apply_theme` | `(self)` | Use the colours of the current theme. |

### `WarningButton` *(extends `QPushButton`)*

The button of a kind of warning. It stays as long as there is something to say.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `say` | `(self, text, tip, is_open)` | Show another text. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `percent` | `(change)` | A change as a text, such as ``"−34 %"``. |
| `some` | `(count, word)` | A number with its word, such as ``"1 isotope"`` or ``"1,200 isotopes"``. |
| `draw_sign` | `(painter, side)` | Draw a triangle with an exclamation mark, in blue lines. |
