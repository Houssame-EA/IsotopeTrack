# `collapsible.py`

A part of a page that the user can fold up.

---

## Classes

### `CollapsibleSection` *(extends `QWidget`)*

A header with the content below it; a click on the header folds the content up.

The content goes into ``content_widget``. The colours are those of
:func:`calibration_methods.te_common.section_stylesheet`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, parent=None)` | Build the section, still open and empty. |
| `_show` | `(self, expanded)` |  |
| `toggle` | `(self)` | Fold the content up, or open it again. |
| `collapse` | `(self, status='')` | Fold the content up. |
| `expand` | `(self)` | Open the content. |
| `set_status` | `(self, text)` | Tell something about the content in the header. |
