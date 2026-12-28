# `ionic_session.py`

Session files of the Sensitivity window.

A session is one row of a CSV file, with JSON in its cells. A second file, whose
name ends with ``_summary_5sec``, has the signal of each isotope in the first
five seconds of each standard.

---

## Constants

| Name | Value |
|------|-------|
| `SECONDS` | `5.0` |
| `IN_JSON` | `('selected_isotopes', 'calibration_results', 'table_data'…` |
| `LONGEST_CELL` | `2 ** 31 - 1` |

## Classes

### `NumpyEncoder` *(extends `json.JSONEncoder`)*

Writes the numbers and arrays of numpy as those of Python.

| Method | Signature | Description |
|--------|-----------|-------------|
| `default` | `(self, obj)` | The Python value of a numpy one. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `save_session_to_csv` | `(path, session, standards=(), isotopes=())` | Write a session file, and the one with the first seconds of the standards. |
| `_write` | `(path, rows)` |  |
| `_beginning` | `(standard, isotope, points)` | The first points of an isotope in a standard, by the titles of the columns. |
| `load_session_from_csv` | `(path)` | Read a session file. |
