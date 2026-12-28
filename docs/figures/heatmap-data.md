# `heatmap/data.py`

What the Heatmap shows, worked out from the particles.

A row stands for the particles that hold the same isotopes, or for a group of a
classifier. It is a dictionary with

- ``particle_count``: the number of its particles,
- ``pml``: the number of its particles in a mL of the sample,
- ``total_values``: isotope → its amount in each particle.

---

## Constants

| Name | Value |
|------|-------|
| `DISPLAY_MODES` | `(SUBPLOTS, SIDE_BY_SIDE, COMBINED)` |
| `SORTS` | `(BY_NUMBER, BY_SHARE, BY_TOTAL, BY_MEAN)` |
| `CENTERS` | `('Mean', 'Median', 'Mode', 'Geometric Mean')` |
| `SPREADS` | `('None', 'SD', 'SEM', 'IQR (Q1–Q3)', 'Min–Max', 'CV %')` |
| `PANEL_GROUP_CONFIG_KEY` | `'classifier_panel_group'` |
| `UNDERLINE_CONFIG_KEY` | `'underlined_combos'` |
| `OLD_UNDERLINE_CONFIG_KEY` | `'highlighted_combos'` |
| `DEFAULT_UNDERLINE_COLOR` | `'#000000'` |
| `DEFAULT_CONFIG` | `{'data_type_display': 'Counts', 'y_axis_unit': 'count', '…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `combination_rows` | `(particles, field, factor=0.0)` | A row for each combination of isotopes that the particles hold. |
| `together` | `(samples)` | The rows of several samples as those of one. |
| `marked_rows` | `(config)` | The rows that the user underlined, with their colour; an old project has a list. |
| `group_colors` | `(particles, field, input_data)` | The colours of the classifier for the combinations whose particles it put in a group. |
| `held_isotopes` | `(particle, field)` | The isotopes of a particle with a value above 0, from before the classifier. |
| `ranked` | `(rows, config)` | The rows that pass the filters of the figure, in their order. |
| `in_range` | `(ranks, config)` | The rows from the first to the last rank that the user chose. |
| `holds` | `(combination, searched, exact=False)` | Whether a combination has all isotopes or elements that the user searches. |
| `_is_part` | `(searched, isotope)` | Whether an isotope is meant by a text: it contains the text, or the element that the text names. |
| `element_symbol` | `(label)` | The element of a label such as ``"208Pb"``, ``"Pb208"`` or ``"Pb"``. |
| `_amounts_of` | `(row, element)` | The amounts of an element in the particles of a row, for each of its isotopes. |
| `element_total` | `(row, element)` | How much of an element the particles of a row hold together. |
| `element_mean` | `(row, element)` | How much of an element a particle of the row holds on average. |
| `signal_shares` | `(rows)` | How much of the signal of the sample each row has, in percent. |
| `cells` | `(rows, keys, isotopes, config)` | The values of the cells, and what is written in them. |
| `particle_shares` | `(amounts)` | How much of each particle every isotope is, in percent. |
| `sum_shares` | `(amounts)` | How much of the sum of all particles every isotope is, in percent, as a list with one value. |
| `center` | `(values, how)` | The middle of some values, one of :data:`CENTERS`; 0 without any. |
| `_densest` | `(values)` | The middle of the bin of a histogram that has the most values. |
| `spread_text` | `(values, how, kind=None)` | What a cell shows below its value about how much the values differ. |
| `number_text` | `(value, kind=None)` | A value as it stands in a cell; below 0.01 two digits that count are kept, so that none reads 0.00. |
| `strongest_isotopes` | `(combination, amounts, most)` | A combination without its weakest isotopes, for a shorter name. |
