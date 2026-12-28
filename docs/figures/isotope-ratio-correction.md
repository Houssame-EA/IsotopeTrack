# `isotope_ratio/correction.py`

The correction of the ratios for mass bias.

A figure has one setup for all its samples, see :mod:`results.mass_bias`.
Older projects keep the reference in settings of their own, one for all samples
or one for each. They still work, until the user opens the correction settings.

---

## Constants

| Name | Value |
|------|-------|
| `EXPONENTIAL` | `'Exponential Law (instrumental mass fractionation)'` |
| `OLDER` | `{'correction_method': 'None', 'ref_isotope_num': '', 'ref…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `settings_for` | `(config, sample=None)` | The settings with the correction that counts for a sample. |
| `is_corrected` | `(config, sample=None)` | Whether the ratios of a sample are corrected. |
| `factor_of` | `(settings, measured=None)` | What the ratio is multiplied by; 1 when it cannot be corrected. |
| `factors_for` | `(config, sample, sources, counts_of, elsewhere)` | What the ratio of each particle is multiplied by. |
| `_ratio_of_sums` | `(above, below)` | The ratio of two isotopes over the particles that hold both, or None without any. |
| `measured_elsewhere` | `(sample, above, below, windows, mean_signals=None)` | The ratio of two isotopes in the data of a sample that is not in the figure as particles. |
