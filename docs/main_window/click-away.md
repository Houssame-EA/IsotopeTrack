# `click_away.py`

Tell when the user clicks somewhere else in a window.

---

## Classes

### `ClickAway` *(extends `QObject`)*

Hears the clicks in a window that are not on some of its parts.

It listens to the window of the system, which only gets what the user does,
and only while it is asked to.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, widget, parts)` | Do not listen yet. |
| `listen` | `(self, on)` | Begin or stop to listen. |
| `eventFilter` | `(self, _handle, event)` | Look at a click before the window gets it. |
