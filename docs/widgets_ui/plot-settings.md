# `plot_settings.py`

The window in which the user changes how a plot looks: its texts, its grid, its lines and points.

---

## Constants

| Name | Value |
|------|-------|
| `PREFERRED` | `('Times New Roman', 'Arial', 'Helvetica', 'Helvetica Neue…` |

## Classes

### `PlotSettingsDialog` *(extends `PageWindow`)*

Changes the look of a plot while the user looks at it.

Attributes:
    parts (dict[str, _PartRow]): The rows of the lines and points, by
        their name in the look.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, plot, parent=None)` | Build the window, with the look that the plot has now. |
| `_card` | `(self, title)` |  |
| `_build_names` | `(self)` | The title and the names of the axes. |
| `_build_text` | `(self)` | Font, sizes and colour of all texts, and the legend. |
| `_build_back` | `(self)` | The background and the grid. |
| `_build_parts` | `(self)` | A row for each line and for the points. |
| `_fill` | `(self)` | Show the look that the plot has now. |
| `_show_state` | `(self)` |  |
| `go_to` | `(self, part)` | Show the place where something is changed. |
| `_change` | `(self, key, value)` | Give the plot another value of the look. |
| `change_part` | `(self, key, part, value)` | Give a line, points or an axis another look. |
| `_title_changed` | `(self, text)` |  |
| `_axis_changed` | `(self, side, text)` | Give an axis another name, or its own one again when the field is empty. Its unit stays. |
| `_reset` | `(self)` | Take back every change. |
| `accept` | `(self)` | Keep the look, also for the next start of the app. |
| `reject` | `(self)` | Go back to the look that the plot had before. |

### `_PartRow` *(extends `QWidget`)*

Colour, width or size, style or symbol, name and visibility of a line or of points.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, item, part, dialog)` |  |
| `fill` | `(self, look)` | Show the look that it has now. |
| `_changed` | `(self)` |  |
| `_name_changed` | `(self, text)` | Keep the name for all isotopes when it has the name of the open one in it, else for this one. |
| `_shown_changed` | `(self, on)` |  |

### `_OwnColor` *(extends `QWidget`)*

A colour that is that of the theme until the user chooses another one.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, changed)` |  |
| `show_color` | `(self, own, usual)` | Show the colour of the user, or that of the theme when it is None. |
| `_picked` | `(self, color)` |  |
| `_take_back` | `(self)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `get_system_font_families` | `()` | The fonts that are installed. |
| `open_plot_settings` | `(plot, part=None)` | Open the window for a plot. |
| `_solid` | `(color)` | A colour without its transparency. |
| `_line` | `(hint, parent=None)` | A field for a text, with a hint while it is empty. |
| `_toggle` | `(text, tip)` | A small button that stays pressed. |
| `_row` | `(*widgets)` | Widgets next to each other; a number is a gap of so many pixels, None takes the free width. |
