# `ionic_CAL.py`

The Sensitivity window: how much signal 1 ppb of each isotope gives, from ionic standards.

It has three tabs: the standards with their concentrations, the slopes that are
typed by hand (:mod:`calibration_methods.ionic_manual`) and the fits
(:mod:`calibration_methods.ionic_results`). What is worked out from the
standards is in :class:`core.calibration.sensitivity_fits.SensitivityFits`.

---

## Constants

| Name | Value |
|------|-------|
| `CPS` | `'Normalized (CPS)'` |

## Classes

### `IonicCalibrationWindow` *(extends `QMainWindow`)*

Calibrates the sensitivity of the chosen isotopes.

Attributes:
    standards (dict[str, core.calibration.standards.Standard]): The
        standards by the path of their run.
    selected_isotopes (dict[str, list[float]]): The chosen isotopes, masses
        by element symbol.
    fits (SensitivityFits): What was worked out from the standards.
    data_modified (bool): There are changes that a session file misses.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the window, still without standards. |
| `_build_toolbar` | `(self)` | Build the card at the top, which ends with the one accent button, Calculate. |
| `_action` | `(self, text, tip, slot=None, keys=None)` | Something the user can do with a button or its keys. |
| `_tool` | `(self, action, icon)` | A flat button of the toolbar. |
| `_build_data_tab` | `(self)` | Build the tab with the standards, and the signal of one of them. |
| `_build_samples` | `(self, layout)` |  |
| `_build_signal` | `(self, layout)` |  |
| `apply_theme` | `(self, *_)` | Use the colours of the present theme. |
| `_back_to_main` | `(self)` |  |
| `_go_to_tab` | `(self, step)` |  |
| `_mark_changed` | `(self)` | Remember that the session was changed. |
| `_slope_typed` | `(self, _to_save)` | Show and use the fits after a slope was typed by hand in its tab. |
| `_fit_changed` | `(self, to_save)` | Use the fits after the user changed them. |
| `_share_results` | `(self)` | Give the fits to the main window, which uses them from then on, and show their drift again. |
| `use_fits` | `(self, results, chosen)` | Work with the fits that the main window uses. |
| `_isotopes` | `(self)` | list[Isotope]: The chosen isotopes, by mass. |
| `use_isotopes` | `(self, selection)` | Calibrate these isotopes. |
| `on_selection_confirmed` | `(self, selection)` | Calibrate the isotopes that the user chose in the periodic table, and tell the main window. |
| `show_periodic_table` | `(self)` | Let the user choose the isotopes. |
| `update_periodic_table` | `(self)` | Tell the periodic table what was measured, in the standards and in the samples of the main window. |
| `_masses_of_samples` | `(self)` |  |
| `load_folders` | `(self)` | Let the user choose runs, and add them to the standards. |
| `add_standards` | `(self, paths)` | Read runs and add them to the standards. |
| `remove_selected_samples` | `(self)` | Remove the standards that have a selected cell, after the user agreed. The fits are cleared. |
| `auto_fill_concentrations` | `(self)` | Take the concentrations from the names of the standards, where none was typed. |
| `show_signal` | `(self, path, isotope)` | Show the signal of an isotope in a standard. The user can leave out time ranges there. |
| `show_standard` | `(self, path, isotope)` | Go to the tab with the signals, and show an isotope of a standard. |
| `show_fit` | `(self, isotope)` | Go to the tab with the results, and show the fit of an isotope. |
| `leave_out` | `(self, isotopes, path, out)` | Leave a standard out of the fits of isotopes, or take it back. |
| `_signal` | `(self)` | What is on the plot: the cell that was clicked last, or else the first one. |
| `_draw_signal` | `(self)` | Draw the signal of a standard, and the time ranges of it that are left out. |
| `_draw_drift` | `(self, isotope)` | Draw the runs of the standard that was measured several times, with the drift and its correction. |
| `show_drift` | `(self, isotope)` | Go to the tab with the signals, and show the drift of an isotope with its correction. |
| `_keep_regions` | `(self)` | Keep the time ranges that the user left out on the plot, for the next calculation. |
| `_use_mass_rules` | `(self)` | Let the standards take the same masses as the samples. |
| `masses_changed` | `(self)` | Show the signals of the masses that the isotopes take now. The slopes stay until they are calculated again. |
| `regions_changed` | `(self)` | Use the standards again after a warning left out a time range of one, or took it back. |
| `calculate_calibration` | `(self)` | Fit every isotope: the mean signal of the standards at their concentration. |
| `_ask_about_single_points` | `(self, isotopes)` | Ask whether to go on when isotopes have one standard only. |
| `_correct_drift` | `(self, on)` | Fit again with or without the drift correction. |
| `_check` | `(self, record=False)` | Look for problems of the calibration, and count them on the Checks button. |
| `show_checks` | `(self)` | Show the checks of the calibration. |
| `_state` | `(self, rows=None)` | What a session file and a project keep: the isotopes, the table and the fits. |
| `_restore` | `(self, state, paths=())` | Show what a session file or a project kept. |
| `export_project_state` | `(self)` | What a project keeps of the window besides the signals of the standards. |
| `restore_project_state` | `(self, state, standards)` | Show the calibration of a project. |
| `save_session` | `(self)` | Write the calibration to a session file. |
| `load_session` | `(self)` | Open a session file. |
| `prompt_save_changes` | `(self)` | Ask whether to save changes in a session file. |
| `closeEvent` | `(self, event)` | Ask about changes that are not saved before the window closes. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_log` | `(kind, text, **details)` | Write what the user did to the log. |
