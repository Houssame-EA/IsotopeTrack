# `importing.py`

Importing samples and choosing their isotopes, from the main window.

Here is the order of the steps, with the questions and messages that go with
them. Files are read in the background while the "please wait" card shows. What
is read goes to :mod:`app.samples` and :mod:`app.isotopes`.

---

## Constants

| Name | Value |
|------|-------|
| `SAMPLES_ARE` | `{'nu': 'folder(s)', 'tofwerk': 'TOFWERK file(s)', 'data':…` |

## Classes

### `_Closed` *(extends `Exception`)*

The main window was closed meanwhile.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `choose_and_import` | `(window)` | Let the user choose folders or files, and import them. |
| `import_samples` | `(window, paths)` | Import samples, then ask for their isotopes. |
| `_add_samples` | `(window, paths, kind, config)` | Add samples to the project, without their signals. |
| `_may_join` | `(window, paths, kind, config)` | Whether new samples can join the open ones, or else ask the user what to do. |
| `_first_masses` | `(paths)` | The masses of the first sample that can be read, None when none can. |
| `_open_in_new_window` | `(window, paths)` | Import samples in a window of their own. |
| `_scan` | `(window, paths, kind)` | Read name, masses and spectrum of new samples, and add them to the project. |
| `_stop_when_closed` | `(window)` |  |
| `_read_new_samples` | `(window)` | Give the chosen isotopes to the samples that have no signals yet. |
| `_read_runs` | `(window, jobs, begin=0, stop_when_lost=False)` | Read signals from the runs in the background, and add them to the samples. |
| `_read_reserve` | `(window, stored, missing, end)` | Read signals from the reserve of the open project, and add them to the samples. |
| `change_isotopes` | `(window, chosen, from_calibration=False)` | Load the isotopes that were added and take out the ones that were removed. |
| `change_masses` | `(window, rules)` | Let isotopes take other measured masses, and read their signals again. |
| `_say_not_here` | `(window, lost)` | Say why isotopes cannot take another mass: the runs of some samples are not here. |
| `_tell_calibrations` | `(window, moved)` | Let the open calibration windows take the same masses. |
| `_load_isotopes` | `(window, added)` | Give the samples the signals of new isotopes: from memory, the project or the runs. |
| `_in_reach` | `(window, jobs)` | What can be read, after asking the user to bring back a drive that is gone. |
| `isotopes_from_calibration` | `(window, chosen)` | Use the isotopes chosen in the sensitivity window for the samples too. |
