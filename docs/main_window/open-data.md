# `open_data.py`

Choosing the data to import, and the questions and messages of an import.

:mod:`ui.importing` decides when they are shown.

---

## Constants

| Name | Value |
|------|-------|
| `SOURCES` | `{'nu': ('NU Folders (with run.info files)', '• Select fol…` |
| `FILE_FILTERS` | `{'data': ('Select Data Files', 'Data Files (*.csv *.txt *…` |
| `NAMES` | `{'nu': 'NU folders', 'tofwerk': 'TOFWERK (.h5)', 'data': …` |
| `MOST_NAMES` | `12` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `choose_paths` | `(window)` | Let the user choose what to import, without the panel of macOS. |
| `_choose_source` | `(window)` | Ask what kind of data to import. |
| `_answers` | `(dialog, text)` | The buttons at the bottom of a dialog: one to go on, and Cancel. |
| `_choose_folders` | `(window)` | Several folders at once, which only the dialog of Qt can do. |
| `ask_for_new_window` | `(window, loaded, new)` | Ask whether data of another kind may open in a window of its own. |
| `ask_about_masses` | `(window, other, own_window=True)` | Ask what to do with samples that were measured in another mass range. |
| `ask_to_reconnect` | `(window, unreachable)` | Ask the user to bring back the drive of some samples. |
| `show_not_read` | `(window, problems, title='Some samples were not read', text='These sam` | Tell which samples could not be read, in one message. |
