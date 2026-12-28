# `results.py`

The panel with the results of the open sample, in two tables.

One has the peaks of the open isotope, the other one the particles with the
counts of all isotopes. The table that is not shown is empty. What the user
chooses in them is shown on the signal plot.

---

## Constants

| Name | Value |
|------|-------|
| `PEAK_HEADERS` | `['Peak Start (s)', 'Peak End (s)', 'Total Counts', 'Peak …` |
| `PEAK_FORMATS` | `[(None, '.4f'), (None, '.4f'), ('counts', '.0f'), ('count…` |
| `PARTICLE_HEADERS` | `['Particle #', 'Start Time (s)', 'End Time (s)']` |
| `PARTICLE_FORMATS` | `[(None, 'd'), (None, '.6f'), (None, '.6f')]` |

## Classes

### `ResultsPanel` *(extends `QWidget`)*

The peaks of the open isotope and the particles of the open sample.

Attributes:
    gets_room (bool): It uses the room of hidden panels, see :class:`ui.page.Page`.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the panel, still without results. |
| `_build_tabs` | `(self)` |  |
| `_build_table` | `(chosen)` | A table that calls *chosen* when the user selects a row, or clicks on it again. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
| `_peak_chosen` | `(self)` | Show the chosen peak on the plot. |
| `_particle_chosen` | `(self)` | Show the chosen particle on the plot. |
| `_show_table` | `(self)` | Show the table of the chosen tab, or none while the panel is folded. |
| `folded` | `(self)` | bool: Whether only the title is left. |
| `open_room` | `(self)` | int: The least height when it is open, in pixels. |
| `_tab_changed` | `(self, peaks)` | Show the other table. |
| `_fill` | `(self, table, headers, rows, formats)` | Fill a table; a row stays chosen only when it has the same rows already. |
| `show_peaks` | `(self)` | Show the peaks of the open isotope, after they or the isotope changed. |
| `show_particles` | `(self)` | Show the particles of the open sample, after they or the sample changed. |
| `_open_peaks` | `(self)` | The peaks of the open isotope in the open sample, None when not detected yet. |
| `_show_counts` | `(self)` | Show how many results each tab has, and of which isotope and sample. |
