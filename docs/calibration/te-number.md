# `TE_number.py`

---

## Classes

### `CollapsibleSection` *(extends `QWidget`)*

A themed collapsible panel.  Click the header bar to expand / collapse.
Use ``collapse(status)`` to fold it programmatically and show a summary
string; use ``expand()`` to re-open it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title: str, parent=None)` |  |
| `toggle` | `(self)` |  |
| `collapse` | `(self, status: str='')` |  |
| `expand` | `(self)` |  |
| `set_status` | `(self, text: str)` |  |
| `is_expanded` | `(self)` |  |

### `NoWheelDoubleSpinBox` *(extends `QDoubleSpinBox`)*

QDoubleSpinBox that ignores mouse-wheel events to prevent accidental changes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `wheelEvent` | `(self, event)` |  |

### `NoWheelIntSpinBox` *(extends `QSpinBox`)*

QSpinBox that ignores mouse-wheel events to prevent accidental changes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `wheelEvent` | `(self, event)` |  |

### `NoWheelComboBox` *(extends `QComboBox`)*

QComboBox that ignores mouse-wheel events to prevent accidental changes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `wheelEvent` | `(self, event)` |  |

### `NumberMethodWidget` *(extends `QMainWindow`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialize the Number Method Widget for particle-based calibration. |
| `apply_theme` | `(self, *_)` | Re-apply the themed stylesheet and refresh dynamic labels. |
| `initUI` | `(self)` | Build the single-page collapsible layout. |
| `_build_samples_content` | `(self)` | Populate the Samples collapsible section. |
| `_build_element_content` | `(self)` | Populate the Element Selection collapsible section. |
| `_build_detection_content` | `(self)` | Populate the Detection Parameters collapsible section. |
| `_build_plot` | `(self, parent_layout)` | Add the always-visible signal visualization plot to parent_layout. |
| `_build_results_calibration_content` | `(self)` | Populate the Results & Calibration collapsible section. |
| `select_folders` | `(self)` | Enhanced folder/file selection matching main window structure. |
| `select_tofwerk_files` | `(self)` | Handle TOFWERK .h5 file selection for particle analysis. |
| `_loaded_snapshot` | `(self)` | The loaded samples, so a load can add to them and an error can put them back. |
| `_restore_snapshot` | `(self, snapshot)` | Put back the samples recorded by :meth:`_loaded_snapshot`. |
| `handle_tofwerk_import` | `(self, h5_file_paths)` | Handle TOFWERK .h5 file import for particle analysis. |
| `select_nu_folders` | `(self)` | Handle NU folder selection for particle analysis. |
| `select_data_files` | `(self)` | Handle data file selection for CSV, TXT, and Excel formats. |
| `handle_folder_import` | `(self, selected_paths)` | Handle folder import - simplified logic without mass validation. |
| `handle_csv_import` | `(self, file_paths)` | Handle CSV file import with configuration dialog. |
| `extract_masses_from_csv_config` | `(self, config)` | Extract available masses from CSV configuration. |
| `show_periodic_table_after_csv_config` | `(self)` | Show periodic table after CSV configuration. |
| `process_csv_files_with_isotopes` | `(self, selected_isotopes)` | Process CSV files with selected isotopes. |
| `filter_csv_config_by_isotopes` | `(self, config, selected_isotopes)` | Filter CSV configuration to only include selected isotopes. |
| `handle_csv_finished` | `(self, data, run_info, time_array, sample_name, datetime_str)` | Handle completion of CSV processing. |
| `handle_csv_error` | `(self, error_message)` | Handle CSV processing errors. |
| `update_sample_table` | `(self)` | Update the sample overview table - supports folders, CSV files, and TOFWERK files. |
| `enable_ui_elements` | `(self)` | Enable UI elements after successful folder loading. |
| `show_periodic_table` | `(self)` | Show periodic table - handle case where masses aren't loaded yet. |
| `handle_isotopes_selected` | `(self, selected_isotopes)` | Handle isotope selection from periodic table - supports both folders and CSV. |
| `_update_periodic_table_selections` | `(self)` | Helper method to efficiently update periodic table selections. |
| `load_element_data_for_all_samples` | `(self)` | Load element data for all samples - supports NU folders, CSV files, and TOFWERK files. |
| `_visible_exclusion_entries_for` | `(self, sample_name)` | Return the list of exclusion entries stored for *sample_name*. |
| `_on_exclusion_regions_changed` | `(self)` | Sync the plot's current exclusion bands into the bookkeeping store. |
| `_rebuild_plot_exclusion_regions` | `(self)` | Redraw the plot's exclusion bands from the bookkeeping store. |
| `on_detection_params_selection_changed` | `(self)` | Handle selection change in detection parameters table to show sample preview. |
| `_show_raw_signal_for_new_element` | `(self)` | Show the raw signal of the newly selected element right away. |
| `plot_raw_signal_preview` | `(self, folder_path, sample_name)` | Plot raw signal preview for a sample. |
| `update_detection_parameters_table` | `(self)` | Update detection parameters table with all samples. |
| `apply_global_detection_params` | `(self, method)` | Apply global detection method to all samples. |
| `detect_particles_all_samples` | `(self)` | Detect particles for all samples with individual parameters. |
| `_show_detected_sample` | `(self)` | After detection, show a sample that has results in both the plot and the table. |
| `get_sample_detection_parameters` | `(self, row)` | Get detection parameters for a specific sample row. |
| `update_results_table` | `(self)` | Fill the Detection Results table with the particles of the selected sample. |
| `_result_rows` | `(self, folder=None)` | Build Detection Results rows for one sample, or for all samples. |
| `highlight_selected_particle` | `(self)` | Zoom in on selected particle in plot. |
| `highlight_particle_in_plot` | `(self, particle, results)` | Add highlighting to a specific particle in the plot. |
| `update_sample_visualization` | `(self, refresh_table=True)` | Update visualization for selected sample. |
| `plot_sample_results` | `(self, sample_name, signal, particles, lambda_bkgd, threshold, time_ar` | Plot results for a specific sample. |
| `update_calibration_data_table` | `(self)` | Update calibration data table with sample information and default values. |
| `auto_fill_calibration_data` | `(self)` | Automatically fill calibration data from detection results. |
| `calculate_transport_rates` | `(self)` | Calculate transport rates for all selected samples. |
| `_summary_html` | `(self, transport_rates)` | Summary of the transport rates, with the efficiency when a flow rate is set. |
| `refresh_efficiency` | `(self)` | Redraw the summary after the sample flow rate changed. |
| `_show_sample_table_menu` | `(self, position)` | Offer to remove the selected samples from the sample table's context menu. |
| `remove_selected_samples` | `(self)` | Remove the samples selected in the sample table, after confirmation. |
| `_project_info_for` | `(self, folder_path)` | Return where a sample is stored in the project file, or None. |
| `attach_project_store` | `(self, project_path, index)` | Read the samples stored in a project file from now on. |
| `export_memory_arrays` | `(self)` | Return the selected isotope signal of every loaded sample. |
| `export_project_state` | `(self)` | Return the window state stored inside a project file. |
| `_show_selected_element` | `(self, element)` | Show the selected element in its label and section header. |
| `_set_sample_detection_parameters` | `(self, row, params)` | Write saved detection parameters into one row of the parameters table. |
| `restore_project_state` | `(self, state, project_path, index, progress=None)` | Restore the window from a session stored in a project file. |
| `_report_restore` | `(self, fraction, message)` | Report restore progress to the caller, when it asked for it. |
| `_restore_project_state` | `(self, state, project_path, index)` | Do the work of ``restore_project_state`` with progress windows hidden. |
| `export_results_to_csv` | `(self)` | Export detection results to CSV file. |
