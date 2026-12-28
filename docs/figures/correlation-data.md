# `correlation/data.py`

The particles that the Correlation figure shows.

---

## Constants

| Name | Value |
|------|-------|
| `KINDS` | `('Counts', 'Element Mass (fg)', 'Particle Mass (fg)', 'El…` |
| `NO_COLOR` | `'None'` |
| `DEFAULT_CONFIG` | `{'mode': SIMPLE, 'x_element': '', 'y_element': '', 'color…` |

## Classes

### `Points`

The particles of a sample as they stand on the axes.

Attributes:
    x (numpy.ndarray): Where each one is on the x axis; the logarithm on a
        logarithmic one.
    y (numpy.ndarray): The same for the y axis.
    amounts (numpy.ndarray | None): The amount of the isotope that gives the colour.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `points_of` | `(particles, config)` | Where the particles stand that have a value above 0 on both axes. |
| `amounts_of` | `(particles, names, config)` | The amounts of some isotopes in the particles that are not saturated. |
| `top_pairs` | `(particles, names, config)` | The pairs of isotopes that go together best. |
