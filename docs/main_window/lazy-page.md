# `lazy_page.py`

A page of a window that is built when the user first looks at it.

---

## Classes

### `LazyPage` *(extends `QWidget`)*

Holds the place of a page and builds the page on its first show.

A window with many pages opens at once this way, because only the visible
page is made.

Args:
    build (callable): Returns the widget of the page.
    parent (QWidget | None): Parent widget.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, build, parent=None)` |  |
| `is_built` | `(self)` | Whether the page exists already. |
| `content` | `(self)` | The widget of the page, built now if needed. |
| `showEvent` | `(self, event)` | Build the page the first time it is shown. |
