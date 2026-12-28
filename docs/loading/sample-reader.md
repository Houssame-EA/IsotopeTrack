# `sample_reader.py`

Read samples from Nu Vitesse folders, TOFWERK files and data files.

Nothing here touches a window, so it can run in a worker thread; see
:func:`ui.progress.each_in_background`.

---

## Constants

| Name | Value |
|------|-------|
| `DATA_FILE_SUFFIXES` | `('.csv', '.txt', '.xls', '.xlsx', '.xlsm', '.xlsb')` |
| `DETAIL_READERS` | `{'nu': {'masses': _read_masses, 'method_info': read_nu_me…` |

## Classes

### `SourceLostError` *(extends `OSError`)*

The folder or file of a sample is gone, as after unplugging a drive.

Args:
    path (str | Path): Run folder or file.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, path)` |  |

### `Job` *(extends `NamedTuple`)*

What to read of a sample.

Attributes:
    name (str): Name of the sample.
    path (str | Path): Its run folder, TOFWERK file or data file.
    masses (dict[str, float]): The mass of each isotope to read, by its name.
    setup (dict | None): How to read a data file, see
        :mod:`loading.csv.reader`.
    rules (MassRules): Which measured mass each isotope takes.

### `SampleReader`

Reads the selected isotopes of one sample.

Args:
    folder_path (str): Run folder or TOFWERK file.
    selected_masses (dict[str, float]): The mass of each isotope to read, by its name.
    sample_name (str): Name of the sample, for the log.
    report (callable | None): Called with the percent that is done.
    rules (MassRules): Which measured mass each isotope takes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, folder_path, selected_masses, sample_name, report=None, rules=M` |  |
| `detect_data_format` | `(folder_path)` | Detect whether data is Nu Instruments or TOFWERK format. |
| `get_masses_only` | `(folder_path)` | Extract only masses from the data directory without loading full signals. |
| `process_nu_data` | `(self)` | Process Nu Instruments data. |
| `process_tofwerk_data` | `(self)` | Process TOFWERK data. |
| `read` | `(self)` | Read the sample. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `source_is_readable` | `(path)` | Whether the folder or file of a sample can be read now. |
| `source_kind` | `(path)` | What kind of sample a path is, told from the path alone. |
| `_read_masses` | `(path)` |  |
| `_read_nu_acquisition` | `(path)` |  |
| `read_details` | `(path, fields=None)` | Read what a run folder or file tells about its sample, without the signals. |
| `scan_samples` | `(paths, kind, report, only_masses=False)` | Read what an import needs to know about each new sample, without its signals. |
| `read_samples` | `(jobs, report)` | Read the signals of many samples, one after the other. |
| `read_every_mass` | `(path, setup=None)` | Read the signals of all masses of a run, as the Sensitivity window needs them. |
| `_read` | `(job, report)` |  |
| `_measured_masses` | `(isotopes, masses, rules)` | The measured mass of each isotope. |
