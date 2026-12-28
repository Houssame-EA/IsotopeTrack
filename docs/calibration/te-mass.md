# `TE_mass.py`

The mass method: the transport rate from two calibrations of the same isotope.

Particles of a known size give the counts per fg that reach the detector. Ionic
standards give the counts per second at a concentration, see
:mod:`calibration_methods.te_standards`. The rate is the second divided by the
first.

---

## Constants

| Name | Value |
|------|-------|
| `FG_PER_UL` | `1000.0` |
| `LEFT_OUT` | `-1.0` |
| `COLORS` | `((30, 144, 255, 180), (50, 205, 50, 180), (255, 69, 0, 18…` |

## Classes

### `MassMethodWidget` *(extends `ParticleMethod`)*

The window of the mass method.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the window, still without samples. |
| `apply_theme` | `(self, *_)` | Use the colours of the theme. |
| `_draw_again` | `(self)` | Show the results again, because the colours or the units changed. |
| `_build_samples` | `(self, layout)` |  |
| `_list_samples` | `(self)` |  |
| `_open_settings` | `(self, item)` | Show the detection settings of the sample that was clicked. |
| `_build_results` | `(self)` |  |
| `_files` | `(self)` | The panel with the size of the particles of each sample. |
| `_build_analysis` | `(self, layout)` |  |
| `_runs` | `(self)` |  |
| `_new_isotope` | `(self, before)` |  |
| `_size_of` | `(self, run)` | The size of the particles of a sample. |
| `use_isotope` | `(self, element)` | Read an isotope from all samples and standards. |
| `fill_calibration_table` | `(self)` | Give each sample a row with the size of its particles and their average counts. |
| `_keep_typed` | `(self, item)` | Keep a diameter or a density that the user typed, also after a new detection. |
| `_clear_results` | `(self)` |  |
| `_clear_rate` | `(self)` |  |
| `calculate_mass_and_regression` | `(self)` | Fit a line through the average counts of the samples and the mass of their particles. |
| `standards` | `(self)` | dict[str, Run]: The ionic standards, by the path of their run. |
| `show_standard` | `(self, path)` | Show the signal of an ionic standard, and scroll to it. |
| `show_line` | `(self, of_standards)` | Scroll to a line of the calibration. |
| `used_sizes` | `(self)` | list[dict]: The points of the line through the particles, empty without one. |
| `effect_without` | `(self, diameter, density)` | What leaving a size out does to the line through the particles. |
| `is_size_left_out` | `(self, diameter, density)` | Whether a warning left out the samples of a size. |
| `leave_out_size` | `(self, diameter, density, out)` | Leave the samples of a size out of the line, or take them back. |
| `calculate_again` | `(self)` | Calculate the transport rate again, when there was one, after a line changed. |
| `_draw_regression` | `(self)` | Draw the mean ± SD of each diameter, and the line through them. |
| `calculate_transport_rate` | `(self)` | Divide the slope of the ionic standards by that of the particles. |
| `_show_rate` | `(self, source)` | Show the transport rate and what it is from. |
| `refresh_efficiency` | `(self)` | Show the transport rate again, such as after the sample flow rate changed. |
| `_rate_row` | `(self)` | list[str]: The transport rate in the texts of the table that version 1.15 has for it. |
| `_measure_sizes` | `(self, slope)` | The diameters of the detected particles. |
| `_draw_sizes` | `(self)` | Draw a histogram of the diameters of each sample. |
| `attach_project_store` | `(self, project_path, index, ionic_index=None)` | Read the signals of the samples and the standards from a project from now on. |
| `export_memory_arrays` | `(self)` | The signals of the samples and of the standards, to store them in a project. |
| `_more_state` | `(self)` |  |
| `_restore_runs` | `(self, state, project_path, index, ionic_index=None)` | Fill the lists of samples and standards from a project, without their signals. |
| `_restore_results` | `(self, state, names)` | Calculate the fit through the standards again, and put back the other results. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_line_through` | `(points)` | Fit a line through the particles and through 0 counts at 0 fg. |
| `_add_box` | `(plot, lines, size, x, y)` | Write lines of text in a plot, in a box. |
