# `isotope_ratio/data.py`

The ratios that the Isotope Ratio figure shows.

---

## Constants

| Name | Value |
|------|-------|
| `KINDS` | `('Counts', 'Element Mass (fg)', 'Particle Mass (fg)', 'El…` |
| `DEFAULT_CONFIG` | `{'element1': '', 'element2': '', 'x_axis_element': '', 'c…` |
| `MOST_FOR_MODE` | `5000` |

## Classes

### `Ratios`

The particles of a sample that hold both isotopes. All arrays have an entry for each of them.

Attributes:
    x (numpy.ndarray): What stands on the x axis.
    ratio (numpy.ndarray): The ratio, corrected for mass bias.
    counts (numpy.ndarray): The counts of the isotope below the line.
    factor (numpy.ndarray): What the measured ratio was multiplied by.
    amounts (numpy.ndarray | None): The amount of the isotope that gives the colour.
    rows (numpy.ndarray): The place of each particle in the sample.
    mean (float): The mean of the measured ratios, also of those particles
        that have no place on a logarithmic x axis.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `ratios_of` | `(particles, config, sample=None, elsewhere=lambda *_: None)` | The ratio of the two isotopes in each particle that holds both. |
| `mode_of` | `(ratios, log=False)` | The most common ratio: where a smooth curve through the ratios is highest. |
