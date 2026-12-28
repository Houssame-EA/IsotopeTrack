# `drift_plot.py`

The drift of the sensitivity on the signals of the standard that was measured several times.

---

## Constants

| Name | Value |
|------|-------|
| `VIEW` | `'Drift and correction'` |
| `GAP` | `0.06` |
| `LONGEST_NAME` | `26` |

## Classes

### `RepeatedRun`

One measurement of the standard that was repeated.

Attributes:
    name (str): Name of the run.
    time (np.ndarray): Time since its start of each point that is used, in seconds.
    rate (np.ndarray): Its signal in counts/s.
    factor (float): Its sensitivity as a part of that of the first one.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `repeated_runs` | `(fits, standards, isotope)` | The measurements that show the drift of an isotope, in their order. |
| `running_mean` | `(time, rate, steps)` | The mean of a signal in steps. |
| `draw_drift` | `(plot, isotope, concentration, runs, corrects)` | Draw the runs next to each other: the signal, its drift and the signal after the correction. |
| `_name` | `(run, change)` | The name of a run below the plot, with its change since the first one. |
| `_joined` | `(lines)` | Several lines as one, with a gap between them. |
