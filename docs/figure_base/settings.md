# `settings.py`

The windows with the settings of a figure.

---

## Classes

### `SettingsWindow` *(extends `QDialog`)*

Half of the settings of a figure in boxes, with Apply, Done and Cancel.

A figure gives the boxes of each half in :meth:`_add_format_boxes` and
:meth:`_add_quantity_boxes`. A setting that is added with :meth:`_check`,
:meth:`_choice`, :meth:`_number` or :meth:`_color` is shown and collected
by its name, and so is a box with ``build()`` and ``collect()`` that is
added with :meth:`_add`. Only the settings of the half that is open are
changed.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, input_data, parent=None, scope=QUANTITIES)` | Make the window. |
| `_begin` | `(self)` | Keep what the figure needs for its boxes, before they are made. |
| `_build_ui` | `(self)` | Put the boxes on a page that scrolls, above the buttons. |
| `_add_boxes` | `(self)` | Add the settings of the half that is open. |
| `_add_format_boxes` | `(self)` | Add the settings of how the figure looks. |
| `_add_quantity_boxes` | `(self)` | Add the settings of what the figure shows. |
| `_button_row` | `(self)` | The buttons below the settings. |
| `_apply` | `(self)` | Draw the figure with the settings, and stay open. |
| `collect` | `(self)` | The settings that the user chose. |
| `collect_one` | `(self, key)` | What the user chose for one setting. |
| `field` | `(self, key)` | The field of a setting, or None when it is in the other half. |
| `_box` | `(self, title)` | Add an empty box. |
| `_add` | `(self, part)` | Add a box that figures share, such as the font or the names of the samples. |
| `_add_classifier` | `(self, arity, disabled_roles=None)` | Add how the groups of a Particle Classifier are shown. |
| `_sample_colors` | `(self)` | Add the names of the samples and their colours, when there are several. |
| `_font_and_export` | `(self)` | Add the font, and how the figure is exported. |
| `_only_with` | `(choice, field, counts, reason)` | Turn a field off while it does nothing for what is chosen in another one. |
| `_value` | `(self, key)` | A setting as it is now, or as in a new figure. |
| `_field` | `(self, form, key, label, field, hint='')` | Add the field of a setting to a box. |
| `_check` | `(self, form, key, label, hint='')` | Add a setting that is on or off. |
| `_choice` | `(self, form, key, label, options, hint='', quantities=False)` | Add a setting that is one of several values. |
| `_number` | `(self, form, key, label, low, high, step=1, decimals=0, suffix='', at_` | Add a setting that is a number. |
| `_in_unit` | `(self, key, kind)` | A number in the unit that the user chose; the settings keep it in the unit it is stored in. |
| `_color` | `(self, form, key, label, hint='')` | Add a setting that is a colour. |
| `_line` | `(self, form, label, shown, name)` | Add a line that is drawn over the data: whether it is there, its colour, style and width. |
| `_range` | `(self, form, label, axis, decimals=4, kind=None)` | Add from where to where an axis goes, unless it follows the data. |
| `_row` | `(form, label, *widgets)` | Add several fields next to each other. |
| `_add_axis_boxes` | `(self, log_x='Log X:', log_y='Log Y:', decimals=4, kind=None, cut=True` | Add the kind and the range of both axes, and the part of the y axis that is left out. |
| `_frame` | `(self, form)` | Add whether the plots have a frame, and on which side the ticks are. |
| `_grid` | `(self, whole=1.0)` | Add the box with the background and the lines of the grid. |
| `_statistics` | `(self, form)` | Add the lines at the median, the mean and the mode. |
| `_band` | `(self, form, options, label='Shaded Region:')` | Add the region that is shaded. |
| `_saturation` | `(self, form)` | Add whether the particles that saturate the detector are left out. |
| `_markers` | `(self, form, largest=30)` | Add how the dots look. |
| `_limit` | `(self, kind=None)` | Add the box with the line at a detection limit that the user types. |
| `_outliers` | `(self, form)` | Add whether the lowest and highest values are left out. |
| `_bins` | `(self, form, low, high, step, decimals=2, kind=None)` | Add the bins of a histogram. |
| `_count_unit` | `(self, form)` | Add whether the particles are counted, or given per mL of the sample. |
| `_text` | `(self, form, key, label, empty='', hint='')` | Add a setting that is a text. |
| `_label_modes` | `(self, form)` | Add the ways to write the isotopes. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_value_of` | `(field)` | What the user chose in a field. |
