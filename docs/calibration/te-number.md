# `TE_number.py`

The number method: the transport rate from how many particles were detected.

The rate is the number of particles that reached the detector per second,
divided by the number of particles per mL of the standard.

---

## Constants

| Name | Value |
|------|-------|
| `SOURCES` | `{'nu': 'Folder', 'data': 'CSV', 'tofwerk': 'TOFWERK'}` |
| `NO_RATE` | `('Transport rate', '—', 'no sample could be calculated')` |

## Classes

### `NumberMethodWidget` *(extends `ParticleMethod`)*

The window of the number method.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the window, still without samples. |
| `_build_samples` | `(self, layout)` |  |
| `_list_samples` | `(self)` |  |
| `_build_results` | `(self)` |  |
| `_calibration` | `(self)` | The panel with what is known about the standards, and the rates. |
| `_show_whole_titles` | `(table)` | Give a table columns as wide as their titles, and the room that is left to the names. |
| `_new_isotope` | `(self, before)` |  |
| `_clear_results` | `(self)` |  |
| `_typed` | `(self)` | What is in the rows of the samples. |
| `fill_calibration_table` | `(self)` | Give each sample a row with its particles and the time they are from. |
| `calculate_transport_rates` | `(self)` | Calculate the transport rate of each sample that is used, and their average. |
| `refresh_efficiency` | `(self)` | Show the average rate, also after the sample flow rate changed. |
| `_summary` | `(self)` | str: The same for version 1.15, which shows it when it opens the project. |
| `_more_state` | `(self)` |  |
| `_restore_results` | `(self, state, names)` | Put back what was typed for each sample, and the rates. |
