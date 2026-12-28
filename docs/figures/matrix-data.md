# `matrix/data.py`

What the Correlation Matrix shows, worked out from the particles.

---

## Constants

| Name | Value |
|------|-------|
| `COLORMAPS` | `('RdBu_r', 'coolwarm', 'seismic', 'BrBG', 'PiYG', 'PRGn',…` |
| `DISPLAY_MODES` | `(SIDE_BY_SIDE, SUBPLOTS, DIFFERENCE)` |
| `CELL_LABELS` | `(CELL_R, CELL_COUNT, CELL_BOTH)` |
| `DEFAULT_HIGHLIGHT_COLOR` | `'#000000'` |
| `TRIVIALITY_MARKER` | `'*'` |
| `ZERO_MODE_CONFIG_KEY` | `'zero_handling'` |
| `ZERO_MODE_LABELS` | `{ZERO_MODE_BOTH: 'Both present - only particles carrying …` |
| `PANEL_GROUP_CONFIG_KEY` | `'classifier_panel_group'` |
| `PART_WHOLE_IN_STATS_KEY` | `'part_whole_in_stats'` |
| `UNSUMMABLE_FIELDS` | `('element_diameter_nm', 'particle_diameter_nm')` |
| `DEFAULT_CONFIG` | `{'data_type_display': 'Counts', 'min_particles': 5, 'cell…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `effective_zero_mode` | `(config)` | Which particles a pair is correlated over; an older project has "both". |
| `effective_min_particles` | `(config)` | How many particles a pair needs, at least 2. |
| `highlighted_rows` | `(config)` | The rows that the user marked, with their colour; an older project has a list. |
| `group_axis_names` | `(groups, isotopes)` | What the groups of the classifier are called on the axes. |
| `copies_by_particle` | `(particles, field='elements')` | The copies that a classifier made of each particle, together. |
| `build_mixed_columns` | `(particles, isotopes, groups, field, scope)` | A value per particle for each isotope and for each group of the classifier. |
| `triviality_masks` | `(labels, isotopes, groups, contributing, scope=None, zero_mode=None)` | The cells whose correlation is arithmetic rather than evidence. |
| `matrix_summary` | `(r_values, exclude=None)` | The mean \|r\| and the share of strong pairs, without the diagonal. |
| `pair_count_summary` | `(counts, min_particles)` | How many pairs have enough particles, or an empty text without pairs. |
| `difference` | `(first, second)` | The r of one sample minus that of another, for the isotopes of both. |
