# `steps.py`

Doing something long in small steps, between the events of a window.

---

## Constants

| Name | Value |
|------|-------|
| `STEP_S` | `0.004` |
| `REST_MS` | `6` |

## Classes

### `InSteps` *(extends `QObject`)*

Runs a generator so that nobody notices.

It waits while the app is busy, and begins again after that.

Args:
    parent (QObject): Ends it.
    make_steps (callable): Gives a new generator. It yields None after a
        step, :data:`app.linear_limits.WAITING` while its threads work, and
        anything else for a result.
    take (callable): Called with each result.
    done (callable): Called at the end.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent, make_steps, take, done)` |  |
| `is_running` | `(self)` | bool: Whether it is at work. |
| `start` | `(self)` | Begin as soon as the app is not busy; what runs already ends. |
| `stop` | `(self)` | End it, and let go of what the generator holds. |
| `_begin` | `(self)` |  |
| `_work` | `(self)` | Go on for a moment. |
