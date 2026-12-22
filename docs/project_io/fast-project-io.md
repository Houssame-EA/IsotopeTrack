# `fast_project_io.py`

---

## Constants

| Name | Value |
|------|-------|
| `MAX_LOAD_WORKERS` | `8` |
| `FORMAT_V2_MAGIC` | `b'ITPROJ_V2\n'` |
| `FORMAT_V1_GZIP_MAGIC` | `b'\x1f\x8b'` |
| `_ELEMENT_DICT_KEYS` | `['elements', 'element_mass_fg', 'element_moles_fmol', 'pa…` |
| `_SCALAR_KEYS` | `['start_time', 'end_time', 'left_idx', 'right_idx', 'max_…` |
| `ARRAY_FINGERPRINT_VERSION` | `1` |

## Classes

### `_SaveTimer`

Time spent in each stage of a project save, written to the log.

Each call to :meth:`mark` closes the stage running since the previous
mark. Stages with the same name add up.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `mark` | `(self, name)` | Close the running stage under *name*. |
| `report` | `(self, filepath, include_reserve)` | One log line with each stage's time, its share, and the file size. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_particles_to_columnar` | `(particles)` | Convert a list of particle dicts to a columnar dict of numpy arrays. |
| `_columnar_to_particles` | `(col_data)` | Reconstruct list of particle dicts from columnar representation. |
| `build_metadata` | `(mw: MainWindow)` | Build the light (non-array) project metadata dict for the v2 format. |
| `_read_spectrum` | `(folder_path)` | Read a sample's resolved spectrum from its run folder, or None when out of reach. |
| `_array_digest` | `(arr)` | Checksum of one array's dtype, shape and bytes. |
| `fingerprint_sample_arrays` | `(sample_names, data_by_sample, time_array_by_sample)` | Checksum of everything each sample stores in ``arrays/<sample>.npz``. |
| `_write_sample_arrays` | `(zf, entry, sample_data, time_arr)` | Compress one sample's time array and signals into ``arrays/<sample>.npz``. |
| `_read_sample_arrays` | `(stored)` | Decompress one sample's entry written by :func:`_write_sample_arrays`. |
| `_read_all_arrays` | `(zf, entries)` | Read the raw signals of many samples, several at a time. |
| `_archive_part_sizes` | `(zf)` | Stored size and entry count of each top-level part of an archive. |
| `_report_sample_memory` | `(mw, reason)` | Log the samples' memory; never lets a measuring error reach the save or load. |
| `save_project_v2` | `(filepath, mw: MainWindow, progress_callback=None, include_reserve=Tru` | Save project in optimized v2 format. |
| `load_project_v2` | `(filepath, mw: MainWindow, progress_callback=None)` | Load project from v2 format. |
| `_restore_metadata` | `(mw: MainWindow, metadata)` | Restore metadata dict to MainWindow attributes. |
| `load_project_v1` | `(filepath, mw: MainWindow, progress_callback=None)` | Load project from old v1 gzip+pickle format. |
| `detect_format` | `(filepath)` | Detect project file format version. |
| `load_project_auto` | `(filepath, mw, progress_callback=None)` | Auto-detect format and load project. |
| `estimate_project_size` | `(mw)` | Estimate uncompressed project size for progress bar calibration. |
