# `drift.py`

Drift of the background in the samples of a project, and letting the detection follow it.

What drift is and how it is found is in :mod:`core.checks.drift`. The detection
follows a drift when the window of its background is short enough; then nothing
has to be said about it any more.

---

## Constants

| Name | Value |
|------|-------|
| `LEAST_WINDOW` | `50` |
| `SAME_POINTS` | `300` |

## Classes

### `SampleSignals`

The signals of a project that :class:`DriftSearch` looks at.

The runs of a calibration are looked at with a class of the same methods,
see :class:`calibration_methods.run_warnings.RunSignals`.

Args:
    window (MainWindow): Window holding the project; it should not be kept.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `runs` | `(self)` | list[str]: Every sample. |
| `first` | `(self)` | str \| None: The one to look at next, when it is still waiting. |
| `isotopes` | `(self, sample)` | list[str]: The isotopes to look at in a sample. |
| `clock` | `(self, sample)` | tuple[float, float] \| None: Time of the first point, and from one point to the next, in seconds. |
| `regions` | `(self, sample)` | list[dict]: The time ranges that are left out. |
| `signal` | `(self, sample, name, used=True)` | The counts of an isotope. |

### `DriftSearch`

Finds the drift in runs, and remembers it while the data stay the same.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `_state` | `(source, run, names, clock)` | What the result for a run depends on, None when a signal is gone. |
| `run` | `(self, source)` | Look at every run, in small steps so that the window can be kept alive. |
| `_levels` | `(source, run, names, clock)` | The background of a run, one isotope after the other; None when a signal is gone. |
| `forget` | `(self)` | Forget every run, such as when the project is closed. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `points_in` | `(seconds, step)` | The points of a moving window, as a number that can be read, such as 50,000 instead of 49,999. |
| `_step` | `(window, sample)` | Seconds from one point of a sample to the next, None when it has no time axis. |
| `measured` | `(window, sample, drift)` | The isotopes of a drift that the user still measures. |
| `not_followed` | `(window, sample, drift)` | The isotopes whose detection does not follow a drift yet. |
| `window_points` | `(window, sample, drift)` | Points of the moving window that follows a drift. |
| `follow` | `(window, sample, drift)` | Let the detection of a sample follow a drift, by a moving window for the background. |
| `stop_following` | `(window, sample, drift, before)` | Take the moving window of a drift away again. |
