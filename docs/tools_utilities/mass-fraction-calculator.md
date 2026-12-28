# `mass_fraction_calculator.py`

The mass fraction calculator: which compound each element of the project is in.

---

## Classes

### `MassFractionCalculator` *(extends `PageWindow`)*

Shows the compounds that the chosen samples have, and changes them on Apply.

Attributes:
    mass_fractions_updated (Signal): What the user applied, as
        :func:`app.calibration.take_compounds` takes it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the window. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme, also for the list of the samples. |
| `chosen_samples` | `(self)` | list[str]: The samples that Apply is for. |
| `_show_compounds` | `(self)` | Show what the chosen samples have now, that of the open one when they differ. |
| `_samples_changed` | `(self)` | Show the compounds of the samples, as long as the user has not changed any. |
| `_changed` | `(self, *_)` |  |
| `_say` | `(self)` | Say for which samples the compounds are, or why they cannot be used. |
| `_show_database` | `(self)` | Say how many compounds the user can choose from. |
| `_load_database` | `(self)` |  |
| `_apply` | `(self)` | Give the compounds to the samples. |
