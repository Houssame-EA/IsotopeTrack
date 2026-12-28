# `isotope_masses.py`

The window that shows which measured mass each isotope takes, and lets the user choose another one.

---

## Constants

| Name | Value |
|------|-------|
| `COLUMNS` | `('Isotope', 'Periodic table (u)', 'Suggested (u)', 'Diffe…` |
| `SORTED_BY` | `Qt.ItemDataRole.UserRole` |

## Classes

### `_Masses` *(extends `QAbstractTableModel`)*

The isotopes with their masses, for some rules.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, rows, rules, chosen, parent=None)` |  |
| `use` | `(self, rules)` | Show other rules. |
| `rowCount` | `(self, parent=QModelIndex())` | Number of isotopes. |
| `columnCount` | `(self, parent=QModelIndex())` | Number of columns. |
| `headerData` | `(self, section, orientation, role=Qt.ItemDataRole.DisplayRole)` | The titles, above the numbers on their side. |
| `data` | `(self, index, role=Qt.ItemDataRole.DisplayRole)` | What a cell shows, how it looks, and by what it is sorted. |
| `_used` | `(self, place)` | The mass that an isotope takes, as a text. |
| `is_shown` | `(self, place, which, text)` | Whether an isotope belongs to what the user wants to see. |

### `_Shown` *(extends `QSortFilterProxyModel`)*

The isotopes that the user wants to see.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, model, parent=None)` |  |
| `look_for` | `(self, which, text)` | Show other isotopes. |
| `filterAcceptsRow` | `(self, row, parent)` | Whether an isotope is shown. |

### `_UsedMass` *(extends `QStyledItemDelegate`)*

Draws the used mass like a box that can be opened.

| Method | Signature | Description |
|--------|-----------|-------------|
| `paint` | `(self, painter, option, index)` | Draw the box, brighter under the mouse. |

### `IsotopeMassesDialog` *(extends `PageWindow`)*

Which measured mass each isotope takes.

Attributes:
    rules (MassRules): What the user has chosen.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, parent=None)` | Build the window. |
| `_build_choices` | `(self, some_chosen)` | The largest difference, what the list shows, and the search. |
| `_build_table` | `(self, card)` | The list of the isotopes. |
| `_build_buttons` | `(self)` | Back to what is suggested, Cancel and Apply. |
| `_largest_changed` | `(self, value)` |  |
| `_ask_mass` | `(self, index)` | Offer the measured masses near an isotope, after a click on the one that it takes. |
| `_choose` | `(self, row, mass)` | Let an isotope take a mass, None for no signal. |
| `_use` | `(self, rules)` | Show other rules, which are not applied yet. |
| `_show` | `(self, *_)` | Show the isotopes that the user wants to see. |
| `_refresh` | `(self)` | Count what the list can show, and say what Apply will do. |
| `_what_happens` | `(self)` | What Apply changes in the project. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `signed` | `(difference)` | A difference of two masses in thousandths of u, with a real minus sign. |
| `open_isotope_masses` | `(window, parent=None)` | Open the window for the isotopes of a project. |
| `_marked` | `(window)` | Names of the isotopes that are marked in the periodic table, but not confirmed yet. |
