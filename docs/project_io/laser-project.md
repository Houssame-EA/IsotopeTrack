# `laser_project.py`

Files of the laser window: its images with their numbers, and how they were shown.

A file is a zip archive with ``about.json`` and an array for each image that was worked out, so an image opens again
without its run folders. They are only needed for another pixel or delay, and for the shots.

---

## Constants

| Name | Value |
|------|-------|
| `ENDING` | `'.itlaser'` |
| `ARRAYS` | `('masses', 'net', 'blank', 'blank_sd')` |
| `NUMBERS` | `('pixel', 'dwell', 'spectra', 'together', 'delays', 'shot…` |
| `TUPLES` | `('cell_gas', 'together')` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `save` | `(path, images, made, shown)` | Write a file. A file that is there already is only replaced when all went well. |
| `load` | `(path)` | Read a file of :func:`save`. |
| `_numbers` | `(file, name)` |  |
| `_plain` | `(value)` | A value of NumPy as one that JSON knows. |
| `_line` | `(kept)` | A line from the file; what a newer version added is left out. |
