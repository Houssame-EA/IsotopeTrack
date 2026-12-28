# `board.py`

Which warning a window shows: a button for each kind, and one card at the top right.

---

## Classes

### `Kind`

A kind of warning. Each window has its own, which say what is wrong now.

Attributes:
    title (str): Such as ``"Signal drift"``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `place` | `(self)` | What the messages are about, such as the open sample. |
| `messages` | `(self)` | What is wrong now. |
| `button_text` | `(self, messages)` | What stands on the button. |

### `WarningBoard` *(extends `QObject`)*

The warnings of one window.

The button of a kind stays as long as there is something to say. The card
never comes by itself: a click on a button opens it. Its ✕, a click
anywhere else in the window or another sample hides it again. Nothing is
removed.

Attributes:
    card (WarningCard): The card.
    buttons (dict[Kind, WarningButton]): In the order of the kinds.
    shown (Kind | None): The one in the card.

Args:
    window (QWidget): The window; held weakly.
    toasts (tools.toast.ToastManager): What keeps the card at the top
        right, above the small messages.
    add_button (callable): Puts a button into the window.
    kinds (list[Kind]): What it warns about, the most important one first.
    behind (QWidget | None): What fills the window, when that is not the
        central widget of a QMainWindow.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, toasts, add_button, kinds, behind=None)` |  |
| `_apply_theme` | `(self, *_)` |  |
| `clear` | `(self)` | Start again, such as when the project is closed. |
| `refresh` | `(self)` | Ask every kind what is wrong now, and show it. |
| `_choose` | `(self)` | Update the buttons, and the card when the user has opened it. |
| `message` | `(self)` | The one in the card. |
| `_fill` | `(self)` |  |
| `toggle` | `(self, kind)` | Open the card with a kind of warning, or hide it when it shows it already. |
| `open` | `(self, kind)` | Open the card. |
| `close` | `(self)` | Hide the card until the user asks for it. Its buttons stay. |
| `step` | `(self, by)` | Go to another message of the same kind, around at the ends. |
| `_show_in_window` | `(self)` |  |
| `_act` | `(self, typed)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `tick` | `(messages)` | A tick when nothing is left to do. |
