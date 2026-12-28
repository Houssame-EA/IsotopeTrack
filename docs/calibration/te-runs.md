# `te_runs.py`

The runs of a Transport Rate window: its particle samples and its ionic standards.

They are chosen, found and read here, in the same way as the samples of the
main window. Of each run only the signal of the chosen isotope is kept.

---

## Classes

### `Run`

A particle sample or an ionic standard.

Attributes:
    path (str): Its run folder or file.
    name (str): Name of the sample; each run of a list has another one.
    kind (str): ``"nu"``, ``"tofwerk"`` or ``"data"``.
    masses (list[float]): Every mass that was measured.
    setup (dict | None): How a data file is read, see :mod:`loading.csv.reader`.
    info (dict): What is known about the run once it was read.
    stored (dict | None): Where its signal is in the open project.
    rules (MassRules): Which measured mass each isotope takes.
    error (str): Why there is no signal; empty when there is one, or when
        no isotope was chosen yet.
    signal (np.ndarray | None): Counts of the chosen isotope.
    time (np.ndarray | None): Time of each point since the start, in seconds.
    dwell (float): Time of one point, in seconds.
    regions (list[dict]): The time ranges that are left out, see
        :mod:`core.detection.exclusions`.
    diameter (float | None): Diameter of its particles in nm, None until
        the user types one.
    density (float | None): Their density in g/cm³, None for that of the
        element.
    found (dict | None): What was detected, see
        :func:`calibration_methods.te_detection.detect_sample`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `duration` | `(self)` | float: How long it was measured, in seconds. |
| `left_out` | `(self)` | float: How much of that time is left out, in seconds. |
| `particles` | `(self)` | list[dict]: The particles that were detected. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `choose_runs` | `(window, title, add)` | Let the user choose run folders, data files or TOFWERK files. |
| `add_runs` | `(window, runs, paths, isotope=None, project=None)` | Add runs to a list, with their signals when the isotope is chosen already. |
| `_data_files` | `(config)` | The data files of an import, and those without a column for an isotope. |
| `_find` | `(window, paths, kind)` | The runs at some paths with their names and masses, and those that cannot be read. |
| `mass_rules_of` | `(window)` | Which measured mass each isotope takes, as the main window above a calibration window says. |
| `read_signals` | `(window, runs, isotope, project=None)` | Read the signal of an isotope from runs. What they had before is dropped. |
| `_signal_of` | `(run, isotope, project)` | The signal of an isotope in a run, its times, and what is known about the run. |
| `_dwell_time` | `(run)` | The time of one point in seconds, as a data file tells it or else from the times. |
| `each_with_progress` | `(window, items, text, name=lambda run: run.name)` | Go through runs with a progress window, until the user cancels. |
| `arrays_of` | `(runs, isotope)` | The signals of runs, to store them in a project. |
| `notes_of` | `(run)` | What a project keeps of a run besides its signal. |
| `run_from` | `(path, notes, stored, masses=())` | A run of a project. |
