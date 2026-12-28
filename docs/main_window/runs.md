# `runs.py`

A kind of warning that is looked for in the signals of runs.

---

## Classes

### `RunKind` *(extends `Kind`)*

Looks at the runs of a window, one after the other. Each window says where its signals are.

Attributes:
    found (dict[object, list]): What was found in each run.

Args:
    window (QWidget): The window; held weakly.
    search (app.drift.DriftSearch): Finds it, or a class with the same
        methods.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, search)` |  |
| `signals` | `(self)` | Where the signals are. |
| `clear` | `(self)` | Forget everything. |
| `steps` | `(self)` | Look at every run again. |
| `take` | `(self, result)` | Keep what was found in a run. |
| `end` | `(self)` | Forget the runs that are gone. |
