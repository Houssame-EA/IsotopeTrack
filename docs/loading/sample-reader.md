# `sample_reader.py`

Read the samples of Nu Vitesse folders and TOFWERK files.

Nothing here touches a window, so it can run in a worker thread
(`ui.progress.each_in_background`).

---

## Classes

### `SourceLostError` *(extends `OSError`)*

The folder or file of a sample is gone, as after unplugging a drive.

### `SampleReader`

Reads the selected masses of one sample.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, folder_path, selected_masses, sample_name, report=None)` | Prepare the reader of one sample. |
| `detect_data_format` | `(folder_path)` | Detect whether data is Nu Instruments or TOFWERK format. |
| `get_masses_only` | `(folder_path)` | Extract only masses from the data directory without loading full signals. |
| `find_closest_masses` | `(self, available_masses, target_masses, max_diff=0.5)` | Find the closest available masses to the target masses within tolerance. |
| `process_nu_data` | `(self)` | Process Nu Instruments data. |
| `process_tofwerk_data` | `(self)` | Process TOFWERK data. |
| `read` | `(self)` | Read the sample. |

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `source_is_readable` | `(path)` | Whether the folder or file of a sample can be read now. |
| `scan_samples` | `(paths, kind, report)` | Read what an import needs to know about each new sample, without its signals. |
| `read_samples` | `(jobs, report)` | Read the signals of many samples, one after the other. |
