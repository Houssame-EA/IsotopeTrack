# `isotope_chooser.py`

The periodic table of a main window, in which the isotopes are chosen.

---

## Classes

### `IsotopeChooser`

Keeps the periodic table in step with the samples and their isotopes.

Attributes:
    table (PeriodicTableWidget | None): The table, None until it is needed.
    waiting (bool): The table shows as soon as the user comes back from a
        calibration window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Make the chooser, still without a table. |
| `prepare` | `(self)` | Make the table if there is none, and tell it what was measured. |
| `follow_masses` | `(self)` | Offer the isotopes that have a signal with other mass rules, and only those. |
| `_open_masses` | `(self)` | Open the window with the masses of the isotopes, on top of the table. |
| `mark_selection` | `(self)` | Mark the chosen isotopes in the table, and no others. |
| `follow_sample` | `(self)` | Tell the table which sample is open, and what was measured in it. |
| `follow_sample_on_screen` | `(self)` | The same after another sample was opened, for a table that is on screen. |
| `show` | `(self)` | Show the table to a user who wants to choose other isotopes. |
| `_open` | `(self)` |  |
| `show_after_import` | `(self)` | Show the table for new samples. |
| `_works_in_calibration` | `(self)` | Whether a calibration window is open and the main window is not in front. |
| `show_soon` | `(self)` | Show the table that waits, once the present event is handled. |
| `show_waiting` | `(self)` | Show the table when it waits for the user. |
| `close` | `(self)` | Close the table for good, with its window. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `mark_isotopes` | `(table, chosen)` | Mark isotopes in a periodic table: those of a selection and no others. |
