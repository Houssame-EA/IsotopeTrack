# `utils_sort.py`

---

## Constants

| Name | Value |
|------|-------|
| `_SUPERSCRIPTS` | `str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `extract_mass_and_element` | `(element_name)` |  |
| `sort_elements_by_mass` | `(elements)` | Sort elements by mass number from low to high. |
| `sort_element_dict_by_mass` | `(element_dict)` |  |
| `element_alphabetical_key` | `(label)` | Sort key that sorts by chemical symbol, ignoring any leading mass number. |
| `isotope_mass_key` | `(label)` | Sort key putting isotope labels from the lowest mass to the highest. |
| `sort_isotopes_by_mass` | `(labels)` | Isotope labels from the lowest mass to the highest (see :func:`isotope_mass_key`). |
