# `main_window.py`

The main window: it holds the open project and puts the parts of the app together.

The parts are the menus (:mod:`ui.menu_bar`), the sidebar (:mod:`ui.sidebar`),
the panels (:mod:`ui.panels`) and the status bar (:mod:`ui.status_bar`). What the
user starts is passed on to them, to the dialogs (:mod:`ui.dialogs`) and to
:mod:`app`. How a window begins and ends is in :mod:`ui.session`.

---

## Classes

### `MainWindow` *(extends `QMainWindow`)*

A window with one project: its samples, their isotopes and what was found in them.

Attributes:
    samples (SampleStore): Everything that belongs to one sample.
    current_sample (str | None): Name of the sample that is open.
    selected_isotopes (dict[str, list[float]]): The isotopes that are
        analysed, as masses by element.
    open_isotope (Isotope | None): The one that the plot and the tables show.
    all_masses (list[float] | None): Every mass that was measured.
    calibration (Calibration): Transport rate and sensitivities.
    unsaved_changes (bool): Something changed since the project was saved.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` | Open a window with an empty project. |
| `_start_project` | `(self)` | Hold a project without samples, and what works on it. |
| `_place_on_screen` | `(self)` | Take most of the screen, in the middle of it. |
| `_build` | `(self)` | Put the parts in their places: the sidebar on the left, the panels next to it. |
| `apply_theme` | `(self)` | Use the colours of the current theme in every part of the window. |
| `_hold_plot` | `(self, sliding)` | Leave the plot as it is while the sidebar slides, and draw it once after that. |
| `showEvent` | `(self, event)` | Finish the look of the window as soon as it is on screen. |
| `_finish_look` | `(self)` | Let the desktop show through the sidebar, and close the sidebar if it was closed last time. |
| `_join_title_bar` | `(self)` | Let the window run up under its title bar, where macOS merges the two. |
| `changeEvent` | `(self, event)` | Log under the name of the window that is in front, and show it the periodic table that waits. |
| `keyPressEvent` | `(self, event)` | Leave the full screen with Escape or F11. |
| `closeEvent` | `(self, event)` | Offer to save the project, then close the window for good. |
| `notify` | `(self, message, level='info', duration=3500)` | Show a short message over the window, which goes away by itself. |
| `set_progress` | `(self, value=None, visible=None)` | Change the progress bar, see :meth:`ui.status_bar.StatusBar.set_progress`. |
| `set_status` | `(self, text)` | Show a text in the status bar, see :meth:`ui.status_bar.StatusBar.set_text`. |
| `select_folder` | `(self)` | Import samples that the user chooses, see :mod:`ui.importing`. |
| `import_samples` | `(self, paths)` | Import samples, then ask for their isotopes. |
| `on_sample_selected` | `(self, item)` | Open the sample in a row of the sample list. |
| `open_sample` | `(self, name)` | Show a sample, with the isotope that is open when it is selected. |
| `show_open_sample` | `(self)` | Show the open isotope and the particles again, after the peaks of the sample changed. |
| `_show_results` | `(self, row=-1)` | Show the particles of the open sample and one of its isotopes. |
| `clear_all_displays` | `(self)` | Show nothing any more, after the last sample was removed. |
| `data` | `(self)` | dict[str, ndarray]: The signals of the open sample, by isotope. |
| `time_array` | `(self)` | ndarray \| None: The time of each point of the open sample, in seconds. |
| `detected_peaks` | `(self)` | dict[str, list[dict]]: The detected peaks of the open sample, by isotope. |
| `multi_element_particles` | `(self)` | ParticleTable \| list: The particles of the open sample. |
| `show_periodic_table` | `(self)` | Show the periodic table, to choose other isotopes. |
| `handle_isotopes_selected` | `(self, selected_isotopes)` | Use the isotopes chosen in the periodic table. |
| `handle_isotopes_from_calibration` | `(self, selected_isotopes)` | Use the isotopes chosen in the sensitivity window for the samples too. |
| `isotopes` | `(self)` | list[Isotope]: The selected isotopes, in the order of the selection. |
| `isotope_named` | `(self, name)` | The selected isotope with a name. |
| `open_isotope_named` | `(self, name)` | Open an isotope, and select its row in the detection settings. |
| `parameters_table_clicked` | `(self, row, _column)` | Open the isotope in a row of the detection settings. |
| `detect_particles` | `(self)` | Detect the isotopes that wait, see :meth:`ui.panels.detection.DetectionPanel.detect`. |
| `show_results` | `(self)` | Open the results canvas, see :class:`ui.results_canvas.ResultsCanvas`. |
| `export_data` | `(self)` | Export the results to files, see :mod:`save_export.export_utils`. |
| `show_calibration_info` | `(self)` | Show the results of every calibration, and use the methods chosen there. |
| `handle_calibration_result` | `(self, method, calibration_data)` | Use the result of a calibration window (see :func:`app.calibration.take_result`). |
| `handle_mass_fractions_updated` | `(self, data)` | Use the compounds of the calculator (see :func:`app.calibration.take_compounds`). |
| `_calibration_changed` | `(self)` | Show what depends on the calibration again, and ask to save it. |
| `_units_changed` | `(self, *_)` | Show the summary in the units that were chosen. |
| `save_project` | `(self)` | Save the project in its file, and ask for a file when it has none. |
| `save_project_as` | `(self)` | Save the project in another file. |
| `_save` | `(self, name, save_as=False)` |  |
| `load_project` | `(self, filepath=None)` | Open a project in place of the one in this window. |
| `take_project_file` | `(self, path)` | Say which file the project is in. It is saved there, and it names the window. |
| `reset_data_structures` | `(self)` | Take out every sample, and what is known about them. |
