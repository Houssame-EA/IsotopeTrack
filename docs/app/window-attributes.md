# `window_attributes.py`

Attributes of the main window whose values now belong to another object.

Code written before the split still reads and sets them on the window, and so
do the projects and the undo steps.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `forward_attributes` | `(owner, names, convert=None)` | Class decorator: attributes that read and write those of an object the class holds. |
