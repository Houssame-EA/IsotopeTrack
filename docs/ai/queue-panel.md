# `queue_panel.py`

Questions that wait until the model has finished the one before.

---

## Constants

| Name | Value |
|------|-------|
| `SHOWN` | `4` |

## Classes

### `Waiting`

A question in the line.

Attributes:
    text (str): The question.
    files (list[dict]): What is attached to it.
    kind (str): :data:`ASK` or :data:`EXPLORE`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `title` | `(self)` | str: How it is shown, in one line. |

### `_Row` *(extends `QFrame`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, waiting, place, edit, remove)` |  |
| `resizeEvent` | `(self, event)` | End a long question with three points. |

### `QueuePanel` *(extends `QFrame`)*

The line of questions, above the box for a new one. Hidden while it is empty.

Attributes:
    edited (Signal): A question goes back to the box.
    resumed (Signal): The line may go on after it was held.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `add` | `(self, waiting)` | Put a question at the end of the line. |
| `take` | `(self)` | Take the next question out. |
| `hold` | `(self)` | Keep the questions, but do not ask them, such as after Stop or an error. |
| `resume` | `(self)` | Go on with the line. |
| `clear` | `(self)` | Forget all questions. |
| `_remove` | `(self, waiting)` |  |
| `_edit` | `(self, waiting)` |  |
| `_show` | `(self)` |  |
