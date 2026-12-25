# `signals.py`

The signal of an isotope in a sample, with what was detected in it.

---

## Classes

### `Trace`

What a plot needs to show an isotope of a sample.

Attributes:
    isotope (Isotope): The isotope.
    time (np.ndarray | None): Time of each point in seconds, None when the
        sample has no time axis that fits the signal.
    signal (np.ndarray): Counts of each point.
    peaks (list[dict] | None): Its peaks, None when it was not detected yet.
    background (float | np.ndarray): Background, one value or one per point.
    threshold (float | np.ndarray): Detection threshold, likewise.

| Method | Signature | Description |
|--------|-----------|-------------|
| `peaks_between` | `(self, start, end)` | The peaks that have a part in a time range. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `trace_of` | `(window, sample, isotope)` | The signal of an isotope in a sample. |
