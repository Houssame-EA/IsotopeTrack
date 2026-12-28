# `values.py`

The values of the isotopes in the particles that reach a figure.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_view` | `(input_data, config)` | How the groups of a classifier are shown, and which isotopes of a particle count for them. |
| `isotopes_in` | `(input_data, config)` | The isotopes that the particles hold, or the groups of a classifier, by mass. |
| `by_mass` | `(input_data, names)` | Isotopes, or groups of a classifier, from the lightest to the heaviest. |
| `not_saturated` | `(particles, config)` | Which particles have less of every isotope than the saturation threshold. |
| `table_of_values` | `(particles, field)` | The values of every isotope, with a row for each particle. |
| `values_by_sample` | `(input_data, config, groups=None)` | The values of each isotope in each sample. |
