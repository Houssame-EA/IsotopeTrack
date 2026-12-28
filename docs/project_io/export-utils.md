# `export_utils.py`

---

## Classes

### `_ExportWorker` *(extends `QThread`)*

Background worker that writes the export files off the UI thread.

Building a summary row means walking every particle of every selected
sample, so a large project used to lock the interface for the whole export
and the window stopped repainting. The worker performs only the file
writing; everything that reads a widget — sample selection, unit choices,
mass-limit recalculation and the isotope label cache — is resolved on the
main thread before the worker starts, so nothing here touches Qt.

Signals:
    progressed (int, str): Percent complete (0-100) and a status message.
    done (object): Emitted on completion with ``{'successful': int,
        'failed': [(name, error), ...], 'cancelled': bool}``.
    failed (str): Emitted when the run aborts with an unexpected error.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, main_window, export_dir, export_type, selected_samples, sample_` | Store everything the run needs, already resolved from the UI. |
| `cancel` | `(self)` | Request cancellation; the loop stops before the next file. |
| `_steps` | `(self)` | Number of files this run will attempt to write. |
| `run` | `(self)` | Write every requested file, reporting progress as each completes. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_method_cell` | `(main_window, sample_name, isotope, params)` | Return the detection method of an element for the exported parameters. |
| `export_data` | `(main_window: MainWindow)` | Export all sample data and summary file in one unified process with mass fraction, |
| `export_saturation_filter_info` | `(main_window, summary_file, selected_samples)` | Write the detector linear-range filter status to the summary export. |
| `export_mass_fraction_info` | `(main_window: MainWindow, file_handle, selected_samples, data_type)` | Export mass fraction configuration information with data type and molecular weights. |
| `export_summary_file_with_mass_fractions` | `(main_window: MainWindow, summary_file, selected_samples, isotopes, sa` | Export summary file with mixed element/particle calculations based on mass fractions and molecular weights. |
| `_signals_by_isotope` | `(main_window, sample_name, particles, isotopes, data_type)` | Counts, mass, moles and diameter of every signal of a sample, by isotope. |
| `_particle_rows` | `(particles, signals, units)` | The lines of the per-particle results, one particle at a time. |
| `export_sample_file_with_mass_fractions` | `(main_window: MainWindow, sample_name, file_path, isotopes, threshold_` | Export individual sample file with mixed element/particle calculations based on mass fractions and molecular weights. |
