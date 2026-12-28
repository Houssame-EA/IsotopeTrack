# `help_waves.py`

An example for the page Peak Integration: narrow particles on a high background with waves.

The signal is simulated and always the same, so the real counts of each particle are known. It is searched with the
code of the detection.

---

## Constants

| Name | Value |
|------|-------|
| `DWELL_S` | `0.002` |
| `THRESHOLD` | `3550.0` |
| `REAL` | `4000.0` |
| `SHAPE` | `(0.1, 0.45, 0.3, 0.1, 0.05)` |
| `SHOWN` | `80` |
| `USUAL` | `0.05` |
| `METHODS` | `('Background', 'Midpoint', 'Threshold')` |
| `WITHOUT` | `'Background, before'` |

## Classes

### `WavyEvent`

A part of the signal with one particle in the middle.

Attributes:
    signal (np.ndarray): Counts of the points that are shown.
    particles (dict[str, list[dict]]): What each method finds there, and :data:`WITHOUT`.
    main (dict[str, dict]): The particle in the middle.
    levels (dict[str, float]): What each method subtracts.
    errors (dict[str, float]): Mean error of all particles of the signal, 0.2 for 20 % too much.
    count (int): How many particles these are.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_signal` | `()` | The whole signal and where its particles are highest. |
| `_own` | `(particles, tops)` | The particle that has each of some points. |
| `wavy_event` | `()` | The example; worked out once. |
