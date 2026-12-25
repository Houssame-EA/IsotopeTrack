# `session.py`

How a main window begins and ends: its first steps, another window, a session that crashed, closing.

---

## Constants

| Name | Value |
|------|-------|
| `EXPORT_WAIT_MS` | `10000` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `main_windows` | `()` | The main windows that are open. |
| `open_another` | `(window)` | Open another main window, for a project of its own. |
| `plan_first_steps` | `(window)` | Greet the user, ask about crash reports and look for an update, soon after the app was started. |
| `_greet` | `(window)` | Show the welcome window, unless the user does not want it or is at work already. |
| `show_welcome` | `(window)` | Show the welcome window. |
| `_ask_about_crash_reports` | `(window)` | Ask once whether crash reports may be sent, as soon as the window can be seen. |
| `recover` | `(window, path)` | Get back a session that ended unexpectedly, from the copy that autosave kept. |
| `_offer_to_delete` | `(window, path)` | Ask what to do with the copy of a session that cannot be read. |
| `may_close` | `(window)` | Offer to save what the user did not save yet. |
| `end` | `(window)` | Stop what a window still does, close the windows that belong to it, and let go of its data. |
| `close_all` | `(window)` | Close every main window and quit the app, until the user wants to keep a window open. |
