# `menu_bar.py`

The menus of the main window, and what each of their commands starts.

---

## Constants

| Name | Value |
|------|-------|
| `_KEYS` | `QKeySequence.StandardKey` |
| `MENUS` | `{'File': ('fa6s.scale-balanced', (('New Window', 'fa6s.wi…` |

## Classes

### `MenuBar` *(extends `QMenuBar`)*

The menus of a main window. Their commands do nothing while the app is busy.

Attributes:
    commands (dict[str, QAction]): The commands, by name.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the menus. |
| `_look_for_a_step` | `(self)` | See whether something changed a moment ago, which can be undone too. |
| `_command` | `(self, name, icon, shortcut, start)` |  |
| `allow_undo` | `(self, undo, redo)` | Say whether there is something to undo and to redo. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
