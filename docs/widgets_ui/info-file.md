# `info_file.py`

File information display dialogs and menus for viewing method and run information.

---

## Constants

| Name | Value |
|------|-------|
| `METHOD_SECTIONS` | `(('Hexapole', 'HexapoleConfig', (('Cell Entrance', 'CellE…` |

## Classes

### `InfoPalette`

Colour tokens used by the file-info dialog and its sub-widgets.
All fields are hex strings.

### `Divider` *(extends `QFrame`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |

### `SectionHeader` *(extends `QWidget`)*

Compact section title with accent bar on the left.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, parent=None)` |  |

### `ParamRow` *(extends `QWidget`)*

Single label/value row with optional unit.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, label, value, unit='', alternate=False, parent=None)` |  |

### `StatusRow` *(extends `QWidget`)*

Label/value row where value is coloured by enabled/disabled state.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, label, enabled, alternate=False, parent=None)` |  |

### `Card` *(extends `QWidget`)*

White card with border and title, containing stacked rows.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, parent=None)` |  |
| `add_row` | `(self, label, value, unit='')` |  |
| `add_status_row` | `(self, label, enabled)` |  |
| `add_divider` | `(self, sub_title)` | Add a visual sub-group divider with a label. |

### `CollapsibleCard` *(extends `Card`)*

Card whose rows are hidden until its header is clicked.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, parent=None)` |  |
| `toggle` | `(self)` | Show or hide the rows. |

### `SummaryBar` *(extends `QWidget`)*

Dark top bar showing key stats at a glance.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, stats, parent=None)` |  |

### `FileInfoDialog` *(extends `QDialog`)*

Dialog for displaying detailed file information.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, sample_name, run_info, method_info, time_array, masses, parent=` |  |
| `_disconnect_theme` | `(self, *_)` | Stop following theme changes once the dialog is closed, while the |
| `_rebuild` | `(self, *_)` | Re-create the entire UI so every sub-widget picks up the new |
| `setup_ui` | `(self)` |  |
| `_insert_card` | `(self, card)` | Insert card before the trailing stretch. |
| `_build_content` | `(self)` |  |
| `_build_method_card` | `(self, segment)` | What the method asked for, in a card that opens with a click. |
| `_tuning_row` | `(self, card, label, keys, unit='')` | Add one tuning row, joining several registers with ' / '. |
| `_tuning_status` | `(self, card, label, key)` | Add an on/off row for one register, if present. |
| `_build_tuning_cards` | `(self)` | Add the instrument tuning cards read from the run's Snapshot.tuning. |
| `_build_blanking_card` | `(self)` | Windows blanked by the method and periods closed by autoblanking. |
| `_build_run_info_card` | `(self)` |  |

### `FileInfoMenu`

| Method | Signature | Description |
|--------|-----------|-------------|
| `create_menu` | `(sample_name, run_info, method_info, time_array, masses, parent=None, ` |  |
| `show_file_info` | `(sample_name, run_info, method_info, time_array, masses, parent=None, ` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `info_palette` | `() → InfoPalette` | Build the card-UI palette from the current global theme. |
| `_fmt_value` | `(value)` | Format a tuning value for display. |
| `_mass_range_text` | `(limits)` | Mass range of a method, such as ``'20.0 – 239.0'``. |
| `attenuation_text` | `(run_info)` | The attenuation of a run as shown to the user. |
| `_fmt_analysis_date` | `(info)` | Date and time of the analysis as one string, or '' when unknown. |
