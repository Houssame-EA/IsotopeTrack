# `signals.py`

The signal of an isotope in a sample, with what was detected in it.

---

## Constants

| Name | Value |
|------|-------|
| `MOST_TRIED` | `8` |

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
| `peaks_of` | `(self, start, end, counts)` | The peaks of this isotope in a particle, without those of the particles beside it. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `used_signal` | `(window, sample, name, signal)` | A signal without the times that the user leaves out. |
| `trace_of` | `(window, sample, isotope)` | The signal of an isotope in a sample. |
