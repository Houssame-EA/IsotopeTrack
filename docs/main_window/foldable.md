# `foldable.py`

Panels of the main window whose content is hidden by a click on their title.

---

## Constants

| Name | Value |
|------|-------|
| `QWIDGETSIZE_MAX` | `(1 << 24) - 1` |
| `TIPS` | `{False: 'Click to hide', True: 'Click to show'}` |

## Classes

### `FoldTitle` *(extends `QLabel`)*

A title with an arrow, that hides what belongs to it with a click.

Attributes:
    folded (bool): Whether it is hidden.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, text, name)` | Make the title. |
| `_show` | `(self, folded)` |  |
| `mousePressEvent` | `(self, event)` | Hide or show with the left button. |

### `FoldableBox` *(extends `QGroupBox`)*

A box whose content is hidden by a click on its title.

A subclass fills its layout first and calls :meth:`restore_fold` then.

Attributes:
    folded (bool): Whether the content is hidden.
    open_room (int): Its least height when it was open the last time, in pixels.
    gets_room (bool): Whether it can use the room of hidden panels, see :class:`ui.page.Page`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, name)` | Make the box, still open and empty. |
| `_show_title` | `(self)` |  |
| `restore_fold` | `(self)` | Hide the content when it was hidden the last time. |
| `fold` | `(self, folded)` | Hide the content, or show it again. |
| `_on_title` | `(self, event)` | Whether the mouse is on the title. |
| `mouseMoveEvent` | `(self, event)` | Show that the title can be clicked. |
| `mousePressEvent` | `(self, event)` | Hide or show the content with a click on the title. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings` | `()` |  |
| `was_folded` | `(name)` | Whether the user had hidden the content of a panel when the app was closed. |
| `remember_fold` | `(name, folded)` | Keep for the next start whether the content of a panel is hidden. |
| `fit_when_folded` | `(panel, folded)` | Leave the room of a folded panel to the others. |
