# `run_warnings.py`

The warnings inside the calibration windows: a signal that drifts or has spikes, and a point that is not on the line.

The Sensitivity window (:mod:`calibration_methods.ionic_warnings`) and the
Transport Rate window (:mod:`calibration_methods.te_warnings`) say here where
their runs and their points are. How a drift is found, the card and its buttons
are the ones of the main window, see :mod:`ui.warnings`.

---

## Constants

| Name | Value |
|------|-------|
| `MEAN_CHANGE` | `0.005` |

## Classes

### `RunSignals`

The signals of the runs of a calibration, for :class:`app.drift.DriftSearch`.

Args:
    runs (dict[object, object]): The runs, with their ``time``, ``dwell``
        and ``regions``.
    names (callable): Gives the names of the isotopes to look at in a run.
    read (callable): Gives the counts of an isotope in a run, None when it
        was not measured.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, runs, names, read)` |  |
| `runs` | `(self)` | list: The key of every run. |
| `first` | `(self)` | None: Every run is as important as the others. |
| `isotopes` | `(self, key)` | list[str]: The isotopes to look at in a run. |
| `clock` | `(self, key)` | tuple[float, float] \| None: Time of the first point, and from one point to the next, in seconds. |
| `regions` | `(self, key)` | list[dict]: The time ranges that are left out. |
| `signal` | `(self, key, name, used=True)` | The counts of an isotope, see :meth:`app.drift.SampleSignals.signal`. |

### `CalibrationDrift` *(extends `RunDriftKind`)*

Slow drift inside the runs of a calibration.

| Method | Signature | Description |
|--------|-----------|-------------|
| `run_of` | `(self, key)` | The run with this key, None when it is gone. |
| `show` | `(self, key, isotope)` | Show the signal of an isotope in a run. |
| `changed` | `(self, key)` | Use a run again, after a time range was left out or taken back. |
| `solution` | `(self, key, drift)` | What helps against a drift. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: One for each drift of every run. |
| `_message` | `(self, key, run, drift, **more)` |  |
| `_show` | `(self, key, drift, isotope)` |  |

### `CalibrationSpikes` *(extends `RunKind`)*

Spikes inside the runs of a calibration.

The time of a spike can be left out of a standard. It stays in the card
then, so that it can be taken back. The runs and how they are shown are
those of the kind that looks for drift.

Args:
    window (QWidget): The window; held weakly.
    drift (CalibrationDrift): That kind.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, drift)` |  |
| `signals` | `(self)` | RunSignals: The chosen isotopes in every run. |
| `place` | `(self)` | object: What the window shows. |
| `matters` | `(self, key, moment)` | bool: Whether a spike changes what is worked out from the run. |
| `solution` | `(self, key, moment)` | What helps against a spike. |
| `clear` | `(self)` | Forget everything. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: One for each moment of every run. |
| `_message` | `(self, key, run, moment, **more)` |  |
| `_show` | `(self, key, moment, isotope)` |  |
| `_leave_out` | `(self, key, moment)` | Leave the time of a spike out of a run, for all isotopes. |
| `_take_back` | `(self, key, region)` |  |

### `CalibrationClosed` *(extends `ClosedKind`)*

The closed times in the runs of a calibration.

The runs and how they are shown are those of the kind that looks for drift.

Args:
    window (QWidget): The window; held weakly.
    drift (CalibrationDrift): That kind.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, drift)` |  |
| `signals` | `(self)` | RunSignals: The chosen isotopes in every run. |
| `place` | `(self)` | object: What the window shows. |
| `name_of` | `(self, run)` | str: Name of a run. |
| `show` | `(self, run, isotope)` | Show the signal of an isotope in a run. |
| `keep_regions` | `(self, run, regions)` | Give a run its time ranges, and use it again. |

### `Points`

The points of a calibration that a line goes through.

Attributes:
    isotope (str): Name of the isotope.
    keys (tuple): What each point is, such as the path of its standard.
    names (tuple[str, ...]): Its amount as a text, such as ``"5 ppb"``.
    x (tuple[float, ...]): Its amount.
    y (tuple[float, ...]): Its signal.

### `NotLinearKind` *(extends `Kind`)*

Points of a calibration that are not on the line of the others. They can be left out.

A standard that is wrong in several isotopes gives one message. What was
left out here stays in the card, so that it can be taken back.

Args:
    window (QWidget): The window; held weakly.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `lines` | `(self)` | Every line of the window. |
| `place_of` | `(self, key)` | str: Where a point is, such as the name of its standard. |
| `effect` | `(self, isotope, key)` | What leaving out a point does to the line. |
| `show` | `(self, isotope, key)` | Show the line of an isotope that has a point. |
| `is_left_out` | `(self, isotope, key)` | bool: Whether a point is left out now. |
| `leave_out` | `(self, isotopes, key, out)` | Leave a point out of the lines of isotopes, or take it back. |
| `shown` | `(self)` | str \| None: The isotope that the window shows; the card shows its line. |
| `forget` | `(self)` | Look at the lines again next time, because they changed. |
| `clear` | `(self)` | Forget everything. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: One for each point that is not on its line. |
| `_look` | `(self)` |  |
| `_message` | `(self, key, mine)` |  |
| `_change` | `(self, isotopes, key, out, solved=None)` |  |

### `CalibrationWarnings` *(extends `QObject`)*

The warnings of a calibration window. Nothing is looked for while the window is hidden.

Attributes:
    closed (CalibrationClosed): Isotopes that the autoblanker closed.
    drift (CalibrationDrift): Signals that change slowly.
    spikes (CalibrationSpikes): Signals that change for a moment.
    lines (NotLinearKind): Points that are not on a line.
    board (WarningBoard): What shows them.
    toasts (ToastManager): The small messages of the window.

Args:
    window (QWidget): The window.
    toolbar (QWidget): Its toolbar, which the card leaves free.
    add_button (callable): Puts a button into the toolbar.
    drift (CalibrationDrift): Finds signals that change slowly.
    lines (NotLinearKind): Finds points that are not on a line.
    closed (CalibrationClosed): Finds what the autoblanker closed.
    spikes (CalibrationSpikes): Finds signals that change for a moment.
    behind (QWidget | None): See :class:`ui.warnings.board.WarningBoard`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, toolbar, add_button, drift, lines, closed, spikes, behi` |  |
| `is_looking` | `(self)` | bool: Whether the search goes on. |
| `look` | `(self)` | Look at all runs again, because there are other signals. |
| `refresh` | `(self)` | Show what is wrong now, because the lines changed. |
| `clear` | `(self)` | Forget everything, such as when another project is opened. |
| `eventFilter` | `(self, window, event)` | Do what was waiting, once the window can be seen. |
| `_take` | `(self, kind, result)` |  |
| `_end` | `(self, kind)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_seconds` | `(moment)` |  |
