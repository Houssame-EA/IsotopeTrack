# `qt_layouts.py`

Remove widgets from layouts without leaving stale PySide wrappers behind.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `remove_widgets` | `(layout, delete=True)` | Take every widget out of a layout; spacers and nested layouts stay. |
