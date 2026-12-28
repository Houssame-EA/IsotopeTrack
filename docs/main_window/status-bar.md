# `status_bar.py`

The status bar of the main window: what the app does, and how far it is.

---

## Classes

### `StatusBar` *(extends `QStatusBar`)*

A line of text, and a progress bar while something is going on.

Work that ends after its window was closed changes nothing any more.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the status bar. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
| `set_text` | `(self, text)` | Show another text. |
| `set_progress` | `(self, value=None, visible=None)` | Change the progress bar. |
