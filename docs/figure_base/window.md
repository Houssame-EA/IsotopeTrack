# `window.py`

The window of a figure.

---

## Constants

| Name | Value |
|------|-------|
| `MOUSE_MODES` | `('Cursor', 'Zoom')` |

## Classes

### `FigureWindow` *(extends `QDialog`)*

The window of a figure: a line of text, the drawing and four buttons.

:class:`~results.figures.base.matplotlib_window.MatplotlibWindow` and
:class:`~results.figures.base.plot_window.PlotWindow` add the drawing area.
A figure gives its ``TITLE``, and

- :meth:`_draw` draws the particles with the settings of the figure,
- :meth:`_settings_window` makes the window with its settings,
- :meth:`_fill_menu` fills its right-click menu.

What a figure keeps besides its settings is made in :meth:`_begin`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node, parent_window=None)` | Build the window and draw the figure. |
| `_begin` | `(self)` | Set what the window keeps, before it is built and drawn. |
| `_build` | `(self)` | Put the line of text, the drawing and the buttons below each other. |
| `_build_canvas` | `(self)` | Make the drawing area. |
| `_button_row` | `(self)` | The buttons that every figure has. |
| `_is_multi` | `(self)` | Whether the figure shows several samples. |
| `_sample_names` | `(self)` | The names of the samples when there are several, else an empty list. |
| `_show_info` | `(self, *parts)` | Write what the figure shows in the line of text. |
| `_value` | `(self, key)` | A setting; one that an older project does not have is as in a new figure. |
| `_set` | `(self, key, value)` | Change a setting and draw the figure again. |
| `_toggle` | `(self, key)` | Turn a setting on or off and draw the figure again. |
| `_settings_window` | `(self, scope)` | Make the window with the settings of the figure. |
| `_open_plot_format_settings` | `(self)` | Let the user change how the figure looks. |
| `_open_configure_plot_quantities` | `(self)` | Let the user change what the figure shows. |
| `_open_settings` | `(self, scope)` | Let the user change settings. |
| `_use` | `(self, chosen, scope)` | Draw the figure with the settings that the user chose. |
| `_settings_changed` | `(self)` | Work out what follows from other settings, before the figure is drawn. |
| `_settings_used` | `(self, scope)` | Do what has to follow once the figure is drawn with the chosen settings. |
| `_ctx_menu` | `(self, place)` | Open the right-click menu of the figure. |
| `_fill_menu` | `(self, menu, place)` | Add what the figure has in its right-click menu. |
| `_add_toggles` | `(self, menu, toggles, unavailable=None)` | Add settings that are on or off. |
| `_add_choices` | `(self, menu, key, options)` | Add the values that a setting can have. |
| `_add_label_modes` | `(self, menu)` | Add the ways to write the isotopes. |
| `_add_mouse_modes` | `(self, menu, current)` | Add what the mouse does in the drawing. |
| `_add_subplot_export` | `(self, menu, export, hint)` | Add the export of the one plot that was clicked. |
| `_disable` | `(action, reason)` | Turn a menu entry off and say why. |
| `_drawing` | `(self)` | The widget that the figure is drawn on. |
| `_refresh` | `(self)` | Draw the figure again, from the particles and the settings as they are now. |
| `_draw` | `(self, config)` | Draw the figure on an empty drawing area. |
| `_set_mouse_mode` | `(self, mode)` | Let the mouse move the plots ("Cursor") or zoom in ("Zoom"). |
| `_reset_layout` | `(self)` | Put the plots back where they were before the user moved them. |
| `_copy_figure` | `(self)` | Copy the figure as a picture. |
| `_export_figure` | `(self)` | Save the figure in a file. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `file_name` | `(text, empty='subplot')` | A text as part of a file name: letters, digits, ``-`` and ``_`` only. |
