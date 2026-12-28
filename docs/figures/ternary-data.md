# `ternary/data.py`

What the Ternary shows, worked out from the particles.

Every particle has a place in a triangle, by the shares of three isotopes in
their sum. They always stand in the same order, that of ``ISOTOPES``.

---

## Constants

| Name | Value |
|------|-------|
| `DISPLAY_MODES` | `(SUBPLOTS, COMBINED, OVERLAID)` |
| `PLOT_TYPES` | `(DOTS, DENSITY)` |
| `ISOTOPES` | `('element_a', 'element_b', 'element_c')` |
| `BASES` | `{'Counts (%)': 'elements', 'Element Mass (%)': 'element_m…` |
| `FILTERS` | `{ANY: 'Show particles with at least 1 selected element', …` |
| `TOTALS` | `{'total_counts': 'Total Counts', 'total_element_mass_fg':…` |
| `AMOUNTS` | `{'counts': 'Counts', 'element_mass_fg': 'Isotope Mass (fg…` |
| `WHOLE` | `(0.0, 0.0, 0.0)` |
| `DEFAULT_CONFIG` | `{'custom_title': 'Ternary Plot', **dict.fromkeys(ISOTOPES…` |

## Classes

### `Points`

The particles of a sample that stand in the triangle.

Attributes:
    shares (numpy.ndarray): The share of each of the three isotopes, from 0
        to 1, with a row for each particle.
    totals (numpy.ndarray): The three isotopes of each particle together.
    coverage (numpy.ndarray): The part of all isotopes of the particle that
        the three are, from 0 to 1.
    amounts (numpy.ndarray): What the colour of each particle stands for;
        0 when it stands for the number of particles.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__len__` | `(self)` |  |
| `only` | `(self, rows)` | Some of the particles. |
| `within` | `(self, least)` | The particles in a part of the triangle. |

### `Cells`

Small triangles with the particles in them.

Attributes:
    corners (numpy.ndarray): The shares at the three corners of each.
    values (numpy.ndarray): How many particles are in each, or the mean of
        what their colours stand for.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `together` | `(samples)` | The particles of several samples as those of one. |
| `chosen_isotopes` | `(config)` | The isotopes at the corners, or an empty list as long as one of them is not chosen. |
| `filter_of` | `(config)` | Which particles are shown: ``ANY``, ``ALL`` or ``ONLY``; old projects have another setting for it. |
| `layout_of` | `(input_data, config)` | How the samples are shown: ``SUBPLOTS``, ``COMBINED`` or ``OVERLAID``; a single one is ``COMBINED``. |
| `in_cells` | `(input_data, config)` | Whether the particles are counted in small triangles; overlaid samples are always shown as dots. |
| `color_meaning` | `(input_data, config)` | What the colours stand for. |
| `points_of` | `(particles, config, meaning)` | The places of particles in the triangle. |
| `_amounts` | `(particles, kind, isotope, quantity)` | What the colour of each particle stands for, see :func:`color_meaning`. |
| `points_by_sample` | `(input_data, config)` | The places of the particles of every sample in the triangle. |
| `cells` | `(points, side, least=WHOLE, mean=False)` | Sort the particles into small triangles. |
