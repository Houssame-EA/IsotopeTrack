# `SIA_manager.py`

The single-ion distribution of a main window: loading it, σ that follows from it, and its history.

:mod:`loading.sia_reader` reads it and :mod:`loading.sia_stats` works with σ of
the masses. The windows are in :mod:`ui.dialogs.sia`.

---

## Classes

### `SingleIonDistributionManager` *(extends `QObject`)*

Unified SIA Manager — Nu Vitesse + TOFWERK.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, main_window)` | Initialise the SIA manager. |
| `main_window` | `(self)` | Return the parent MainWindow, or None if it has been destroyed. |
| `_themed_msgbox` | `(self, kind: str, parent, title: str, text: str, buttons=None, default` | Show a QMessageBox styled to the active theme palette. |
| `_apply_theme` | `(self, *_)` | Use the colours of the current theme for the buttons and the text beside them. |
| `_loaded_button_qss` | `() → str` | QSS for the upload button once a SIA has been loaded. |
| `_style_upload_button` | `(self, loaded)` | Show the upload button in its loaded or empty state. |
| `create_sia_buttons` | `(self, parent_layout)` | Create and add the three SIA control buttons to a layout. |
| `get_effective_sigma` | `(self) → float` | Return the sigma the application should use from the loaded SIA. |
| `_sigma_mode_is_per_isotope` | `(self) → bool` | Whether the main window is in per-isotope sigma mode. |
| `_apply_sigma` | `(self, value: float)` | Put a sigma into the Sigma box and push it to every sample. |
| `set_exclude_outliers` | `(self, exclude: bool)` | Exclude or include per-mass outliers and update the sigma in use. |
| `_source_label_qss` | `(self) → str` | QSS for the small label that says where sigma comes from. |
| `_source_text` | `(self) → str` | Short text describing where the sigma in the Sigma box comes from. |
| `refresh_source_label` | `(self)` | Update the label next to the SIA buttons that says where sigma comes from. |
| `_isotopes` | `(self)` | Natural isotopes of the periodic table, built once. |
| `_selected_labels` | `(self)` | Labels such as ``'56Fe'`` for the isotopes selected for analysis. |
| `mass_label` | `(self, mass: float) → str` | Label an m/z value with its isotopes, analysed isotopes first. |
| `isotope_text` | `(self, mass: float) → str` | Plain isotope list for an m/z value, e.g. ``'58Ni / 58Fe'``. |
| `history` | `(self)` | The SIA history store, opened on first use. |
| `_record_history` | `(self)` | Add the loaded SIA to the history. |
| `_history_message` | `(result) → str` | Sentence for the load message about how this SIA compares to earlier ones. |
| `export_state` | `(self)` | SIA data to store in a project file. |
| `import_state` | `(self, state)` | Restore SIA data saved with a project. |
| `info_window` | `(self)` | The open window of the SIA, None when there is none or while it closes. |
| `show_single_ion_info` | `(self)` | Open the window of the SIA, or bring it to the front. |
| `show_history_dialog` | `(self, parent=None)` | Open the window with the sessions that were loaded so far. |
| `clear_overlay` | `(self)` | Stop comparing with another SIA. |
| `upload_single_ion_distribution` | `(self)` | Let the user choose an SIA and use it. |
| `upload_overlay_distribution` | `(self)` | Let the user choose another SIA to compare the loaded one with. |
| `_ask_and_read` | `(self, title, overlay)` | Ask for the instrument and the data, and read them in the background. |
| `_start_sia_processing` | `(self, data_path: str, file_type: str='nu')` | Spawn a QThread, move a SIAWorker onto it, and start processing. |
| `_on_progress` | `(self, value: int)` | Forward a progress value to the main-window progress bar. |
| `_on_status` | `(self, text: str)` | Forward a status string to the main-window status label. |
| `_on_finished` | `(self, result: dict)` | Store results, update UI, and notify the user on successful processing. |
| `_on_error` | `(self, msg: str)` | Handle a processing error emitted by the worker. |
| `_on_thread_cleanup` | `(self)` | Let go of the worker and its thread after the thread has finished. |
| `_reset_processing_state` | `(self)` | Restore the upload button and hide the progress bar. |
| `_update_ui_after_load` | `(self)` | Enable the SIA buttons and show where sigma comes from. |
| `_apply_sia_to_all_samples` | `(self)` | Trigger a parameters-table refresh so all samples reflect the new SIA. |
| `_show_success_message` | `(self, history=None)` | Display a QMessageBox summarising the loaded SIA. |
| `_assign_per_mass_sigma` | `(self, quiet: bool=False)` | Assign each element's sigma from its closest per-mass SIA. |
| `clear_single_ion_distribution` | `(self)` | Prompt the user to confirm, then clear all SIA data and reset sigma. |
| `_clear_sia_data` | `(self)` | Reset all stored SIA data (primary and overlay) and restore sigma to |
| `_update_ui_after_clear` | `(self)` | Disable info/clear buttons and reset the upload button style after clear. |
| `is_sia_loaded` | `(self) → bool` | Check whether a single-ion distribution is currently loaded. |
| `get_sia_info` | `(self) → dict` | Return a copy of the current SIA info dictionary. |
| `get_calculated_sigma` | `(self) → float` | Return the sigma value derived from the loaded SIA. |
| `get_per_mass_sigma` | `(self, target_mass: float, tolerance: float=sia_stats.MASS_MATCH_TOL) ` | Look up the per-mass sigma for a given target mass. |
| `is_overlay_loaded` | `(self) → bool` | Check whether overlay SIA data is loaded. |
| `stop_processing` | `(self)` | Request the background worker to stop and reset the UI. |
| `cleanup` | `(self)` | Gracefully stop the worker thread and release all references. |
