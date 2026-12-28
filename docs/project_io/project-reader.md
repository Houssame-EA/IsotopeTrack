# `project_reader.py`

Read a project file part by part.

Nothing here touches a window, so :func:`read_project` can run in a worker
thread; :func:`save_export.fast_project_io.load_project_v2` gives the parts to
the main window.

---

## Constants

| Name | Value |
|------|-------|
| `MEASURED` | `'measured_'` |
| `MAX_LOAD_WORKERS` | `8` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_read_sample_arrays` | `(stored)` | Decompress one sample's entry written by :func:`_write_sample_arrays`. |
| `_read_all_arrays` | `(zf, entries)` | Read the raw signals of many samples, several at a time. |
| `_unpack_metadata` | `(stored, compression)` | The settings and results of a project as they were saved. |
| `_read_spectrum` | `(zf, sample_name, n_snapshots, meta, stored)` | Read the resolved spectrum of one sample. |
| `read_project` | `(filepath, report)` | Read a project file part by part, without touching any window. |
