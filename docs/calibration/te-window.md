# `te_window.py`

What the windows of the number and the mass method have in common.

Both methods get the transport rate from detected particles, so that both
windows begin in the same way: the samples, the isotope, the detection settings,
the plot and what was detected. :class:`ParticleMethod` has these parts. What
follows, and the calculation, is in :mod:`calibration_methods.TE_number` and
:mod:`calibration_methods.TE_mass`.

---

## Constants

| Name | Value |
|------|-------|
| `ICONS` | `{'nu': '📁', 'tofwerk': '⚗️', 'data': '📄'}` |
| `KINDS` | `{'nu': 'folders', 'data': 'CSV files', 'tofwerk': 'TOFWER…` |

## Classes

### `ParticleMethod` *(extends `QMainWindow`)*

A method that gets the transport rate from detected particles.

The samples are in ``samples``, by the path of their run. A method builds
its own parts of the window and takes over what was detected:

- :meth:`_build_samples` makes ``sample_view``, the widget with the samples,
  and :meth:`_list_samples` fills it.
- :meth:`_build_results` adds the sections below the plot. One of them holds
  :meth:`_detected_particles`.
- :meth:`fill_calibration_table` shows what the calculation starts from.
- :meth:`_clear_results` takes away results that do not apply any more, and
  :meth:`_new_isotope` what was typed for another isotope.
- :meth:`_more_state` and :meth:`_restore_results` keep the rest of the
  window in a project.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the window, still without samples. |
| `isotope` | `(self)` | Isotope \| None: The one that the particles are detected in. |
| `all_masses` | `(self)` | list[float]: Every mass that was measured in a sample. |
| `_ready` | `(self)` | list[Run]: The samples that have a signal. |
| `_shown` | `(self)` | Run \| None: The sample that is chosen above the plot. |
| `_efficiency` | `(self, transport_rate)` | The transport efficiency in %, None without a sample flow rate. |
| `apply_theme` | `(self, *_)` | Use the colours of the theme. |
| `_build_page` | `(self)` |  |
| `_add_section` | `(self, title, layout_type=QVBoxLayout)` | Add a section to the page. |
| `_build_samples` | `(self, layout)` |  |
| `_build_results` | `(self)` |  |
| `_sample_buttons` | `(self, text, tip)` | The buttons to add and to remove samples, and the label that counts them. |
| `_use_sample_view` | `(self, view, lowest, highest)` | Take a widget as the list of the samples. |
| `_build_element` | `(self, layout)` |  |
| `_build_detection` | `(self, layout)` |  |
| `_build_plot` | `(self)` |  |
| `_detected_particles` | `(self, height, export)` | The table with the detected particles of the sample above the plot. |
| `select_folders` | `(self)` | Let the user choose samples, and add them. |
| `add_samples` | `(self, paths)` | Add samples to those that are there. |
| `_show_samples` | `(self)` | List the samples, and tell how many there are of each kind. |
| `_list_samples` | `(self)` |  |
| `show_periodic_table` | `(self)` | Let the user choose the isotope of the particles. |
| `handle_isotopes_selected` | `(self, selected)` | Use the isotope that was chosen in the periodic table, the first one of several. |
| `use_isotope` | `(self, element)` | Read an isotope from all samples, to detect its particles. |
| `masses_changed` | `(self, isotopes)` | Read the signals again when the chosen isotope takes another measured mass now. |
| `_new_isotope` | `(self, before)` | Take away what was typed for another isotope. |
| `_runs` | `(self)` | list[Run]: Everything that the isotope is read from. |
| `_show_signals` | `(self)` | Show the samples that have a signal, in the tables and in the plot. |
| `fill_calibration_table` | `(self)` | Show what the calculation starts from: the particles of each sample. |
| `_clear_results` | `(self)` |  |
| `_choose` | `(self, run)` | Choose a sample above the plot, without showing it yet. |
| `_show_chosen_row` | `(self)` | Show the sample whose detection settings were clicked. |
| `detect_particles_all_samples` | `(self)` | Detect the particles of every sample, each one with its own settings. |
| `_detect` | `(self, run, settings)` | Detect the particles of a sample outside the ranges that are left out. |
| `show_run` | `(self, path)` | Show a sample, and scroll to its plot. |
| `use_settings` | `(self, path, settings)` | Change detection settings of a sample, and detect it again when it was detected before. |
| `show_sample` | `(self)` | Show the sample above the plot: its signal, and its particles once they were detected. |
| `_draw` | `(self, run)` | Draw a sample, and the time ranges that are left out of it. |
| `_show_regions` | `(self, regions)` | Show the time ranges that are left out of the sample above the plot. |
| `_keep_regions` | `(self)` | Keep the time ranges on the plot, and use the sample without them from now on. |
| `_draw_again` | `(self)` | Draw the sample again after its particles changed, without moving the view. |
| `_titles` | `(self)` | list[str]: The titles of the table with the particles. |
| `_formats` | `(self)` | list[str \| None]: How the numbers of each column of that table are written. |
| `_rows` | `(self, runs)` | The rows of the table with the particles; behind each row is its particle. |
| `_show_particles` | `(self)` | Show the particles of the sample above the plot, and count those of all samples. |
| `_show_particle` | `(self)` | Zoom to the particle whose row was clicked, and draw it in red. |
| `export_results_to_csv` | `(self)` | Export the particles of all samples to a CSV file. |
| `_chosen_samples` | `(self)` | list[Run]: The samples that are selected in the list. |
| `_show_sample_menu` | `(self, position)` | Offer to remove the selected samples. |
| `remove_selected_samples` | `(self)` | Remove the samples that are selected in the list, after the user agreed. |
| `attach_project_store` | `(self, project_path, index)` | Read the signals of the samples from a project from now on. |
| `export_memory_arrays` | `(self)` | The signals of the samples, to store them in a project. |
| `export_project_state` | `(self)` | What a project keeps of the window besides the signals. |
| `_more_state` | `(self)` |  |
| `restore_project_state` | `(self, state, project_path, index, *more, progress=None)` | Fill the window from a session that was saved in a project. |
| `_restore_runs` | `(self, state, project_path, index)` | Fill the list of samples from a project, without their signals. |
| `_restore_settings` | `(self, state, names)` | Give the samples the detection settings of a project. |
| `_restore_results` | `(self, state, names)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `rows_by_path` | `(rows, names, name_of)` | The rows of a table in a project, with the sample that each one is about. |
