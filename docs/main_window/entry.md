# `entry.py`

How the user gets to the laser images: a part of the sidebar that is hidden until its keys are pressed.

---

## Constants

| Name | Value |
|------|-------|
| `KEYS` | `'Ctrl+Alt+L'` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings` | `()` |  |
| `is_wanted` | `()` | Whether the user has shown the part, now or the last time. |
| `show_or_hide` | `(window)` | Show the part in every main window, or hide it, and keep it so for the next start. |
| `listen` | `(window)` | Let the keys work in a main window. |
| `open_images` | `(window)` | Show the laser window of a main window, with the images that are still in it. |
