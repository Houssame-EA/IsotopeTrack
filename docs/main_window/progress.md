# `progress.py`

Keep the window responsive while slow work runs.

:func:`run_in_background` runs one slow call (such as reading a Nu folder) in a
worker thread while the window keeps drawing and its Cancel button works.
:func:`each_in_background` does the same for many items, such as all the
samples of an import.

---

## Classes

### `_Worker` *(extends `QThread`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, fn, args, kwargs)` |  |
| `run` | `(self)` |  |

### `_Stopped` *(extends `BaseException`)*

Ends the reading of an item nobody waits for any more.

### `_Feed` *(extends `QThread`)*

Goes through the items of a generator in its own thread.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, make_items)` |  |
| `_report` | `(self, step)` |  |
| `run` | `(self)` | Hand over every item, then close the generator in this same thread. |

### `_Taker` *(extends `QObject`)*

Receives the items on the thread of the window, one at a time and in order.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, feed, on_item, on_step)` |  |
| `_stop` | `(self)` |  |
| `take` | `(self, item)` | Give the item to the caller, after the one it is still busy with. |
| `note` | `(self, step)` | Give a progress step to the caller. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `run_in_background` | `(fn, *args, **kwargs)` | Call ``fn(*args, **kwargs)`` in a worker thread, keeping the GUI responsive. |
| `each_in_background` | `(make_items, on_item, on_step=None)` | Make items in a worker thread and handle each one in the window's thread. |
