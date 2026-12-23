# `dilution_fields.py`

The dilution of each sample, wherever samples are listed.

The Dilution Factor window and the export window share one list
(:class:`DilutionList`) and store what is typed: that is the sample's dilution.
The Single Sample and Multi-Sample nodes show it too (:class:`ShowsDilutions`);
a dilution typed there is kept by the node and never stored.

---

## Constants

| Name | Value |
|------|-------|
| `_SUPERSCRIPTS` | `str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')` |
| `UNKNOWN_VOLUME` | `{'volume_ml': 0.0, 'te_available': False}` |

## Classes

### `SampleDilution`

The dilution of one listed sample.

Attributes:
    value (float | None): The dilution shown first; None when not known.
    stored (float | None): The sample's own dilution, None when never set.
    detected (float | None): The dilution its name or file says.
    meta (Callable[[], dict] | None): Its volume and whether a transport
        rate is known.

### `DilutionEdit` *(extends `QLineEdit`)*

A field to type a dilution in; Enter never presses a button of its window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, hint)` | Build the field. |
| `keyPressEvent` | `(self, event)` | Keep Enter from reaching the window's default button. |

### `DilutionField` *(extends `QWidget`)*

One sample's dilution, with a note telling where it comes from.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, place, changed, in_node)` | Build the field. |
| `set_value` | `(self, value)` | Use another dilution, or None for the sample's own one or none. |
| `take_typed` | `(self)` | Take over what was typed; a text that is not a dilution is undone. |
| `_note` | `(self)` | The note beside the field, and whether it asks for attention. |
| `_show` | `(self)` | Show the dilution and its note. |

### `DilutionColumn`

The dilution fields of one list of samples.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, places, changed, in_node=False)` | Build one field per sample. |
| `_one_changed` | `(self)` |  |
| `set_values` | `(self, values)` | Change several dilutions, and report it once. |
| `values` | `(self)` | The dilution of every sample, with what was typed last. |
| `own` | `(self)` | The dilutions a node uses instead of the samples' own. |
| `meta` | `(self, sample)` | Concentration metadata of a sample with the dilution now in its field. |
| `summary` | `(self, groups, counts)` | What the dilutions mean for the ticked samples, one sentence each. |

### `AppliesDilution`

One dilution for all highlighted rows, typed in the action bar.

Goes before :class:`RowHighlight`; the list provides ``self.dilution``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_apply_init` | `(self)` | Build the field shown in the action bar. |
| `_own_text` | `(self, text)` | Remember that the dilution in the bar was typed there. |
| `_offer` | `(self, sample)` | Put a sample's dilution in the bar, ready to apply to others. |
| `_hl_click` | `(self, sample, modifiers)` | Highlight, and offer the dilution of the first clicked sample. |
| `_field_menu` | `(self, sample, pos)` | Right-click menu of a dilution field: fill down, then the usual text entries. |
| `_fill_targets` | `(self, sample)` | Where a fill down takes its dilution from, and the samples it fills. |
| `_hl_menu_top` | `(self, menu, sample)` | Offer to fill the dilution down. |
| `fill_down` | `(self, sample)` | Copy a dilution to the rows below it, as in a spreadsheet. |
| `_hl_widgets` | `(self)` | The dilution for all highlighted samples. |
| `_hl_build_bar` | `(self)` | The action bar, with Apply off until a dilution is typed. |
| `_show_can_apply` | `(self, *_args)` | Turn Apply on only while the field holds a dilution. |
| `apply_typed` | `(self)` | Use the dilution typed in the bar for all highlighted samples. |

### `ShowsDilutions` *(extends `AppliesDilution`)*

The dilutions in a sample node's dialog, used by that node only.

The dialog also highlights rows (:class:`RowHighlight`) and provides
``counts`` and ``_update_preview()``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_dilution_init` | `(self, places)` | Prepare a dilution field for each sample. |
| `showEvent` | `(self, event)` | Keep a click on a button from taking the focus. |
| `_dilution_actions` | `(self)` | The dilution entry of the action bar and right-click menu. |
| `_dilution_text` | `(self, groups)` | What the dilutions mean for the ticked samples, on lines of their own. |

### `DilutionList` *(extends `AppliesDilution, RowHighlight, QWidget`)*

The samples of a main window with their dilutions, which it can store.

Click, Shift-click and Cmd/Ctrl-click highlight rows; a dilution typed in
the bar below is then applied to all of them.

Signals:
    ticked: A sample was ticked or unticked.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, samples, checkable=False, parent=None)` | Build the list. |
| `_row` | `(self, sample, checkable)` | One sample's row. |
| `_visible_samples` | `(self)` | Every sample, since the list is never filtered. |
| `_hl_click` | `(self, sample, modifiers)` | Highlight, and take the keyboard so Cmd/Ctrl+A and Esc act on the list. |
| `_hl_actions` | `(self)` | What the action bar and right-click menu can do with the highlighted samples. |
| `_tick` | `(self, on)` | Tick or untick the highlighted samples. |
| `read_names` | `(self)` | Use the dilution the name says for the highlighted samples, where it says one. |
| `save` | `(self)` | Store the dilutions in the main window. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `parse_factor` | `(text)` | The dilution a text says: ``100``, ``100x``, ``100×`` or ``1:100``. |
| `factor_text` | `(value)` | A dilution as shown in a field, or an empty text for None. |
| `_concentration_text` | `(value)` | A concentration such as ``1.46 × 10⁶``. |
