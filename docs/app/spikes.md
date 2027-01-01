# `spikes.py`

Spikes of the background in the samples of a project, and letting the detection follow them.

What a spike is and how it is found is in :mod:`core.checks.spikes`.

---

## Constants

| Name | Value |
|------|-------|
| `SHORT_S` | `1.5` |

## Classes

### `SpikeSearch` *(extends `DriftSearch`)*

Finds the spikes in runs, and remembers them while the data stay the same.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_look` | `(source, run, names, clock)` | The moments with spikes of a run; None when a signal is gone. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `measured` | `(window, sample, moments)` | The moments with the isotopes that the user still measures. |
| `window_seconds` | `(window, sample)` | The short moving window that follows a spike. |
| `_is_short` | `(own, step)` |  |
| `not_followed` | `(window, sample, names)` | The isotopes whose detection does not follow their spikes yet. |
| `follow` | `(window, sample, names, on=True)` | Let the detection follow the spikes of a sample, or stop it. |
