# `closed.py`

The warning about masses that the autoblanker closed for a while.

---

## Constants

| Name | Value |
|------|-------|
| `NOT_USED` | `'No particles are found there now.'` |

## Classes

### `ClosedKind` *(extends `RunKind`)*

Isotopes that were closed by the autoblanker. Their closed times can be left out.

They are left out as ordinary time ranges, which the user can also change
on the plot, and which every version of the app reads in a project.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `runs` | `(self)` | list: The runs that the messages are about. |
| `name_of` | `(self, run)` | str: Name of a run. |
| `blanking` | `(self, run)` | dict \| None: What the instrument blanked in a run, when it is known. |
| `show` | `(self, run, isotope)` | Show the signal of an isotope in a run. |
| `keep_regions` | `(self, run, regions)` | Give a run its time ranges, and use them. |
| `shown` | `(self)` | str \| None: The isotope that the window shows; the card shows its signal. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: One for the isotopes that were closed at the same times. |
| `_message` | `(self, signals, run, closed)` |  |
| `_show` | `(self, run, closed, isotope)` | Zoom to a single closed time, or show the whole run when there are more. |
| `_change` | `(self, run, closed, take_back)` | Leave the closed times out, or take these ranges back. |

### `SampleClosedKind` *(extends `ClosedKind`)*

The closed times of the open sample of a main window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `signals` | `(self)` | app.drift.SampleSignals: Those of the project. |
| `place` | `(self)` | str \| None: The open sample. |
| `runs` | `(self)` | list[str]: The open sample. |
| `name_of` | `(self, run)` | str: Name of a sample. |
| `blanking` | `(self, run)` | dict \| None: What the sample info says about it. |
| `shown` | `(self)` | str \| None: The open isotope. |
| `show` | `(self, run, isotope)` | Open the isotope in the Time view. |
| `keep_regions` | `(self, run, regions)` | Give a sample its time ranges. The isotopes wait for a new detection. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `windows_text` | `(blanking, isotopes)` | The masses that the autoblanker closed. |
| `_same` | `(region, other)` | Whether two time ranges are the same one, also after a project was saved. |
