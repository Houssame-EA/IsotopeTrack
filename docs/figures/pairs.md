# `pairs.py`

How two isotopes go together, for the Correlation Matrix and the Network.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `pair_mask` | `(first, second, zero_mode)` | The particles that a pair is correlated over. |
| `correlate_columns` | `(columns, labels, min_particles=5, zero_mode=ZERO_MODE_BOTH)` | Pearson's r of every pair of columns. |
| `isotope_columns` | `(particles, labels, field, raw=False)` | A value per particle for each isotope, 0 for the particles without it. |
| `clean_value` | `(value, field)` | One value of a particle: negative values and NaN are 0, except for the counts. |
| `_finite` | `(values)` | The values as floats with NaN and infinity as 0, copied only when needed. |
