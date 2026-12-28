# `plot_look.py`

How the user wants the plots of the main windows to look.

What the user changes in :mod:`widget.plot_settings` is kept for every sample
and isotope, for all plots of the same kind, and for the next start of the app.
Only what was changed is kept; the rest follows the theme and the plot itself.

---

## Constants

| Name | Value |
|------|-------|
| `USUAL` | `{'family': 'Times New Roman', 'size': 20, 'title_size': 2…` |
| `LINE_STYLES` | `{'Solid': Qt.PenStyle.SolidLine, 'Dash': Qt.PenStyle.Dash…` |
| `SYMBOLS` | `{'Circle': 'o', 'Square': 's', 'Triangle Up': 't', 'Trian…` |
| `SAME_LINE` | `{'Raw Signal {isotope}': 'Mass {isotope}'}` |

## Classes

### `Dressed`

A ``pg.PlotWidget`` that looks as the user wants it, whatever is drawn on it.

Attributes:
    look_kind (str | None): Plots of the same kind look the same. The look
        of a plot without a kind is its own and is not kept.
    title_kind (str | None): Under which name the title of the user is
        kept, None when the plot writes its own titles.
    usual (dict): What differs from :data:`USUAL` in this plot.
    tick_share (float): Size of the numbers on the axes, as a part of that
        of their names.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin_look` | `(self)` | Take part in what the user changes, now and later. |
| `changes` | `(self)` | dict: What the user changed, see :func:`changes_of`. |
| `look` | `(self)` | dict: Everything in :data:`USUAL`, as this plot has it now. |
| `change_look` | `(self, changes, keep=False)` | Look like this from now on. |
| `text_style` | `(self, size='size', share=1.0)` | The style of a text. |
| `names_now` | `(self)` | dict[str, str]: What is open, such as the sample, for names that change with it. |
| `pattern_of` | `(self, text)` | A name with ``{sample}`` and ``{isotope}`` in place of those that are open now. |
| `_written` | `(self, pattern)` |  |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme. |
| `ground` | `(self)` | str: The colour behind the lines, of the theme or chosen by the user. |
| `wear_look` | `(self)` | Look as the user wants, with what is drawn now. |
| `setLabel` | `(self, side, text=None, units=None, **_)` | Name an axis, in the style of the user and with the name that the user gave it. |
| `axis_name` | `(self, side)` | What an axis shows and its unit, as the user wants it. |
| `_write_axis` | `(self, side)` | Write the name and the numbers of an axis. |
| `_write_title` | `(self)` |  |
| `setTitle` | `(self, title=None, **_)` | Give the plot a title; one that the user gave stays. |
| `_draw_grid` | `(self, look)` |  |
| `_style_legend` | `(self, legend)` | Give the legend the colours of the plot. |
| `_parts` | `(self)` | The lines and points that have a name. |
| `part_of` | `(self, item)` | Under which name the look of a line or of points is kept. |
| `_usual_of` | `(item)` | What a line or points look like by themselves. |
| `set_usual` | `(self, item, **look)` | Change what a line or points look like by themselves, such as after another theme. |
| `_dress` | `(self, item, look)` | Give a line or points their look and their name. |
| `_own_name` | `(self, part, look)` | The name that the user gave a line or points, for the open isotope or for all. |
| `_name_in_legend` | `(self, item, usual, own, hidden)` | Show or hide an item, and write its name. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `redraw_axes` | `()` | Write the numbers at the axes of every open plot again, after the notation changed. |
| `make_trace_pen` | `(color, width, style=Qt.PenStyle.SolidLine)` | Build a pen for a line of a plot. |
| `name_of` | `(names, value, usual)` | The name that a table such as :data:`SYMBOLS` has for a value. |
| `_settings` | `()` |  |
| `changes_of` | `(kind)` | What the user changed for the plots of a kind. |
| `_types_of` | `(key)` | The types that a setting can have, none for one that is not known. |
| `show_changes` | `(kind, changes)` | Let all plots of a kind look like this. |
| `keep_changes` | `(kind)` | Keep the look of a kind for the next start of the app. |
