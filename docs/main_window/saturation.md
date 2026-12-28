# `saturation.py`

The warning about particles that are too high for the detector.

---

## Constants

| Name | Value |
|------|-------|
| `FEWEST` | `3` |
| `MOST_SPIKES` | `160` |

## Classes

### `SaturationKind` *(extends `Kind`)*

Particles above the linear range in the open sample of a main window. The filter helps.

Args:
    window (MainWindow): The window; held weakly.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `clear` | `(self)` | Forget everything. |
| `steps` | `(self)` | Look for the limits of every sample. |
| `take` | `(self, sample)` | Take note that the limits of a sample are known. |
| `end` | `(self)` | Nothing is left to do after the search. |
| `place` | `(self)` | str \| None: The open sample. |
| `button_text` | `(self, messages)` | str: With the number of events above a limit. |
| `messages` | `(self)` | list[ui.warnings.card.Message]: One for each isotope with particles that are too high. |
| `_look` | `(self, window, linear, sample)` |  |
| `_very_high` | `(linear, sample, names)` | How many particles of the isotopes of an element are about as high as other elements' limits. |
| `_spikes` | `(self, linear, sample, name, time, limit=None)` | The particles of an isotope as a drawing, its ends, and the highest one. |
| `_above` | `(self, linear, sample, name, counts, info, time)` | Particles of an element above a limit that is known; the isotope with the most is named. |
| `_typed` | `(self, linear, sample, name, counts, limit, time)` | Particles above a limit that the user typed. It can be changed. |
| `_message` | `(self, linear, sample, name, counts, limit, more='', **parts)` |  |
| `_not_found` | `(self, linear, sample, name, time)` | Particles that may be too high, of an isotope without a limit. |
| `_show` | `(self, name, limit)` | Open the isotope, with the whole run and what is above the limit. |
| `_set_limit` | `(self, sample, name, text)` | Keep the limit that the user typed. |
| `_filter` | `(self, sample, name, text)` | Switch the filter on or off, with the limit that stands in the card. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `range_sketch` | `(found)` | Measured against real counts, with the limit. |
| `spikes_sketch` | `(places, heights, limit=None)` | The highest particles over the run. |
