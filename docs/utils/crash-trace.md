# `crash_trace.py`

Write down where the app was when it crashed.

A crash inside Qt or another compiled library ends the program at once, so
nothing reaches the log. ``faulthandler`` can still write to a file that is
already open. Every session opens one next to the logs and deletes it when the
app closes normally; a file that is still there belongs to a session that did
not.

---

## Constants

| Name | Value |
|------|-------|
| `KEEP` | `20` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_memory` | `()` | Installed and free memory, as text. |
| `_header` | `()` | The app, its libraries and the computer, for the top of the file. |
| `start` | `(folder)` | Record crashes of this session in a new file. |
| `stop` | `()` | Delete the file of this session: the app closes normally. |
