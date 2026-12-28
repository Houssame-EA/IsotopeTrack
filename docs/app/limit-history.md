# `limit_history.py`

The limits of the detector on earlier days, kept in a small file for all projects.

Each entry is a day, an instrument and a dwell time. Nu and TOFWERK runs are
never put together, and neither are dwell times that are far apart.

---

## Constants

| Name | Value |
|------|-------|
| `FILE` | `'detector_limits.json'` |
| `SAME_DWELL` | `2.0` |

## Classes

### `Day`

What the samples of a day showed.

Attributes:
    instrument (str): :data:`NU` or :data:`TOFWERK`.
    day (str): Date of the measurement, ``"2026-12-11"``.
    dwell (float): Dwell time in ms.
    accumulations (int | None): Extractions in a point.
    samples (dict[str, dict[str, float]]): The limits of each sample, in
        counts above the background, by isotope.

| Method | Signature | Description |
|--------|-----------|-------------|
| `key` | `(self)` | tuple: What makes it another entry. |
| `limits` | `(self)` | dict[str, float]: The middle limit of each isotope. |

### `LimitHistory`

The entries of the file.

Args:
    path (str | None): The file; None for the one of the user.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, path=None)` |  |
| `_load` | `(self)` |  |
| `_save` | `(self)` |  |
| `remember` | `(self, days)` | Keep what samples showed. A sample that is there already is replaced. |
| `forget` | `(self, key)` | Take an entry out. |
| `like` | `(self, instrument, dwell)` | The entries that can be compared with a run. |
