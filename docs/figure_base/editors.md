# `editors.py`

The small windows in which the user changes a text or the background of a figure.

---

## Classes

### `_Editor` *(extends `PageWindow`)*

A window with one card of fields, Cancel and Apply.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, plot, parent=None)` |  |
| `_add_style` | `(self, now)` | Add the fields for a font, its size, style and colour. |
| `_style` | `(self)` | TextStyle: What the user chose. |
| `apply` | `(self)` | Change the figure and close the window. |

### `AxisLabelEditorDialog` *(extends `_Editor`)*

Changes the name of an axis, and how the texts of the axis look. The unit is that of the Settings.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, plot_widget, axis_name, parent=None)` | Show what the axis has now. |
| `apply` | `(self)` | Write the name in the style, and give the figure what the user typed. |

### `TitleEditorDialog` *(extends `_Editor`)*

Changes the title of a figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, plot_widget, parent=None, text_only=False, title_apply_callback` | Show the title that the figure has now. |
| `apply` | `(self)` | Write the title, and give the figure what the user typed. |

### `BackgroundEditorDialog` *(extends `_Editor`)*

Changes the background of a figure and its grid.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, plot_widget, parent=None)` | Show the background that the figure has now. |
| `bg_color` | `(self)` | QColor: The background that the user chose. |
| `apply` | `(self)` | Give the figure its background and its grid. |
