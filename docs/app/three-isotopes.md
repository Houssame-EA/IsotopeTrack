# `three_isotopes.py`

Calculated limits of the detector for the samples of a window, see :mod:`core.checks.three_isotopes`.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `instrument_of` | `(window, sample)` | str: :data:`~app.limit_history.NU` or :data:`~app.limit_history.TOFWERK`. |
| `isotopes_in` | `(window, sample)` | The isotopes detected in a sample, also those of which all particles were filtered. |
| `measured_in` | `(window, sample)` | The limits that a sample shows by itself. |
| `choices` | `(window, sample)` | The isotopes that can stand for each part of the mass range. |
| `day_of` | `(window, sample)` | What a sample adds to the history. |
| `_background` | `(window, sample, name)` |  |
| `calculate_for` | `(window, sample, chosen, history)` | The limits of the isotopes of a sample that do not show their own. |
| `as_limits` | `(window, sample, found)` | Calculated limits as the filter needs them. |
