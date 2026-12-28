# `isobaric_window.py`

The window that corrects isotopes for others of the same mass.

---

## Classes

### `_Preview` *(extends `StyledPlotWidget`)*

The signal of an isotope before and after its correction.

### `IsobaricCorrectionDialog` *(extends `PageWindow`)*

Shows the equation of each isotope with a preview, and applies those with a tick.

One window is used again and again, see :func:`ui.dialogs.isobaric.open_dialog`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, main_window, parent=None)` | Build the window for the isotopes of a project. |
| `_build_list` | `(self, columns)` | The isotopes with their equations. |
| `_build_equation` | `(self, columns)` | The preview, and the equation that the user can change. |
| `_build_buttons` | `(self)` | Which samples are corrected, and the buttons. |
| `reload` | `(self)` | Show the project as it is now, when the window is opened again. |
| `_fill_table` | `(self, row=None)` | List the isotopes again. |
| `_write_row` | `(self, number)` | Write the equation of an isotope and whether it can be used. |
| `_chosen` | `(self)` | The equation of the row that is chosen, None when there is none. |
| `_show_chosen` | `(self)` | Show the equation of the chosen isotope, and what it does. |
| `_say_problem` | `(self, problem, text)` | Say whether an equation can be calculated, and what to do when it cannot. |
| `_draw` | `(self)` | Draw the signal of the chosen isotope, before and after the correction. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme, also in the list. |
| `_equation_edited` | `(self, text)` | Use the equation that the user types, as soon as it can be calculated. |
| `_equation_changed` | `(self, text)` |  |
| `_back_to_usual` | `(self)` | Use the equation of the reference table again. |
| `_use` | `(self, equation, on)` | Correct an isotope, or leave it as it is. |
| `_add_missing` | `(self)` | Add the isotopes that the equation needs to the project. |
| `_open_masses` | `(self)` | Open the masses of the isotopes, and show their signals again after a change. |
| `_targets` | `(self)` | list[str]: The samples that Apply and Take back are for. |
| `_corrected_targets` | `(self)` | Those of them that are corrected now. |
| `_name_scope` | `(self)` |  |
| `_sample_changed` | `(self, _name)` |  |
| `_on_apply` | `(self)` | Correct the samples. One that is corrected already starts from its measured signals. |
| `_on_revert` | `(self)` | Use the measured signals of the samples again. |
| `_say_state` | `(self, *_)` | Say which samples are corrected, and allow what can be done. |
| `changeEvent` | `(self, event)` | Keep the font of the equation when the style changes. |
