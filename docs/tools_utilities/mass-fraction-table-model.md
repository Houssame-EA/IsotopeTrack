# `mass_fraction_table_model.py`

The compounds of the elements, for the table of the mass fraction calculator.

---

## Constants

| Name | Value |
|------|-------|
| `HEADERS` | `('Element', 'Compound', 'Mass fraction', 'Molar mass (g/m…` |
| `NUMBERS` | `(MassFractionColumn.MASS_FRACTION, MassFractionColumn.MOL…` |

## Classes

### `MassFractionColumn` *(extends `IntEnum`)*

The columns of the table.

### `MassFractionRow`

The compound that an element is in.

Attributes:
    element (str): Symbol of the element.
    formula (str): The compound; empty when a project tells the values but
        not the formula that they are from.
    mass_fraction (float): Part of the mass of the compound that is the element.
    molecular_weight (float): Molar mass of the compound, in g/mol.
    element_density (float): Density of the pure element, in g/cm³.
    compound_density (float): Density of the compound; 0 when it is not known.
    compound (Compound): What the database tells about it.
    differs (bool): Other samples that are chosen have another compound.
    kept (bool): The values are those of the project and were not touched.

### `MassFractionTableModel` *(extends `QAbstractTableModel`)*

The compounds, and what follows from them.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, elements, periodic_table_info, parent=None)` | List the elements as pure ones. |
| `_pure` | `(self, element)` |  |
| `rowCount` | `(self, parent=QModelIndex())` | Number of elements. |
| `columnCount` | `(self, parent=QModelIndex())` | Number of columns. |
| `headerData` | `(self, section, orientation, role=Qt.ItemDataRole.DisplayRole)` | The titles, on the side of what is below them. |
| `data` | `(self, index, role=Qt.ItemDataRole.DisplayRole)` | What a cell shows and how it looks; the compound of the row as ``UserRole``. |
| `flags` | `(self, index)` | The compound and its density can be changed. |
| `remark` | `(self, row)` | What the user should know about a compound. |
| `problems` | `(self)` | list[str]: The elements whose compound cannot be used. |
| `setData` | `(self, index, value, role=Qt.ItemDataRole.EditRole)` | Change the density of a compound. |
| `set_compound` | `(self, number, compound)` | Give an element another compound. |
| `use` | `(self, values)` | Show the compounds that a project has. |
| `reset_to_pure_elements` | `(self)` | Make every element a pure one. |
| `export_values` | `(self)` | What the rest of the app uses. |
| `_calculate` | `(self, row, compound)` |  |
| `_mass_fraction` | `(self, target, formula)` | Part of the mass of a compound that is an element; 1 when that cannot be calculated. |
| `_molecular_weight` | `(self, element, formula)` | Molar mass of a compound, that of the element when the formula has an unknown one. |
| `_changed` | `(self, number)` |  |
| `_all_changed` | `(self)` |  |
