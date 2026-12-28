# `single_multiple/data.py`

What the Single/Multiple figure shows, worked out from the particles.

---

## Constants

| Name | Value |
|------|-------|
| `CHARTS` | `(PIES, HEATMAPS)` |
| `DISPLAY_MODES` | `(SUBPLOTS, SIDE_BY_SIDE, COMBINED)` |
| `BASES` | `(NUMBER, MASS, MOLES)` |
| `NAMES` | `{NUMBER: 'Particles', MASS: 'Mass', MOLES: 'Moles'}` |
| `UNITS` | `{NUMBER: ('P', 'P/mL'), MASS: ('fg', 'fg/mL'), MOLES: ('f…` |
| `CELLS` | `('Quantity', 'Percentage', 'Both')` |
| `MOST_ROWS` | `30` |
| `DEFAULT_CONFIG` | `{'custom_title': 'Single vs Multiple Element Analysis', '…` |

## Classes

### `Amounts`

How many particles there are, and what they hold.

Attributes:
    particles (float): Their number.
    mass (float): Their mass.
    moles (float): Their moles.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__add__` | `(self, other)` | Both together. |
| `of` | `(self, basis)` | The amount on one of the :data:`BASES`. |

### `Analysis`

The combinations of isotopes in the particles of a sample.

Attributes:
    basis (str): What the shares are made of, one of :data:`BASES`.
    total (Amounts): All particles.
    combinations (dict): Combination, such as ``"208Pb, 56Fe"`` → its :class:`Amounts`.
    single (dict): Those of one isotope that reach the threshold, the largest first.
    multiple (dict): Those of several isotopes, in the same way.

| Method | Signature | Description |
|--------|-----------|-------------|
| `share` | `(self, amounts)` | The share of some amounts in all particles, in percent. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `analyses` | `(input_data, config)` | The combinations of isotopes in the particles of each sample. |
| `together` | `(found, config)` | The particles of all samples as those of one. |
| `basis_of` | `(found)` | What the figure is made of as a whole: mass or moles when any sample has them. |
| `_count` | `(particles)` | The amounts of all particles, and those of each combination. |
| `_analysis` | `(total, combinations, config)` | The analysis of a sample, with the combinations that reach the thresholds of the figure. |
| `per_ml_factors` | `(input_data, config, samples)` | What one particle counts for in a mL of each sample. |
| `in_ml` | `(input_data, config)` | Whether the amounts are given per mL: the user wants it, and the transport rate is known. |
| `unit_of` | `(basis, per_ml)` | The unit of an amount, such as ``"P"`` or ``"fg/mL"``, in the units that the user chose. |
| `number_text` | `(value, basis)` | An amount without its unit: a whole number of particles, or three digits that count. |
| `heatmap` | `(found, factors, several)` | How much of each combination every sample has. |
| `statistics_table` | `(found, factors, per_ml, several)` | The numbers behind the figure. |
