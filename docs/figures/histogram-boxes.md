# `histogram/boxes.py`

The boxes that only the settings of the Histogram figure have.

---

## Classes

### `GroupBox`

The groups of isotopes whose values are added up in each particle.

Args:
    config (dict): The settings of the figure.
    isotopes (list[str]): The isotopes that can be in a group.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, isotopes)` |  |
| `build` | `(self)` | Make the box: the groups, and the name, colour and isotopes of the chosen one. |
| `_build_details` | `(self)` | Make the fields for the chosen group. |
| `_list_groups` | `(self)` | Write the groups in the list, and keep the chosen one. |
| `_chosen` | `(self)` | The chosen group, or None. |
| `_show` | `(self, _row)` | Show the name, the colour and the isotopes of the chosen group. |
| `_add` | `(self)` | Add an empty group. |
| `_remove` | `(self)` | Remove the chosen group. |
| `_rename` | `(self, text)` | Give the chosen group the name that the user types. |
| `_recolor` | `(self)` | Give the chosen group the colour that the user chose. |
| `_choose_members` | `(self)` | Put the marked isotopes in the chosen group. |
| `collect` | `(self)` | The groups that have an isotope. |

### `LimitBox`

The detection limit of each isotope, with a column for the user's own value.

The values from the data are those that the figure shows: the highest of the
samples in a plot. A value that the user types replaces it, for the kind of
data that the figure shows; it is kept in the unit in which the data are stored.

Args:
    config (dict): The settings of the figure.
    input_data (dict | None): The particles that the figure shows.
    isotopes (list[str]): The isotopes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, input_data, isotopes)` |  |
| `build` | `(self)` | Make the box with the table. |
| `_build_table` | `(self)` | Make the table with a row for each isotope. |
| `show_for` | `(self, kind)` | Let the user type limits while the kind of data is the one of the table. |
| `_forget` | `(self)` | Empty the column with the user's own values. |
| `collect` | `(self)` | Whether the limits are shown, and those that the user typed, by kind of data. |
