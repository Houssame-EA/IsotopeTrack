# `windows.py`

Freeing windows and plots that are not needed any more.

PySide and pyqtgraph keep each other alive in ways that Python cannot undo on
its own: a window that is only closed stays in memory with everything that it
draws. The functions here take such links apart.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_alive` | `(window)` | Whether Qt still has a window, and did not delete it behind Python's back. |
| `widgets_of_app` | `(windows_only=True)` | The windows of the app, or all of its widgets. |
| `release_window` | `(window)` | Free a window once it is closed. |
| `delete_on_close` | `(window)` | Free a window that stays open next to others as soon as the user closes it. |
| `free_plot_menus` | `(window)` | Delete the menus of all pyqtgraph plots in a window. |
| `clear_plot_layout` | `(canvas)` | Take all plots out of a drawing area before others are drawn, and free them. |
| `_items_in` | `(layout)` | Every item in a pyqtgraph layout and in the layouts in it. |
| `_free_menus` | `(items)` | Delete the menus of plots. |
