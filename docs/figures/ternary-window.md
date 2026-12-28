# `ternary/window.py`

The window of the Ternary figure.

---

## Constants

| Name | Value |
|------|-------|
| `TOGGLES` | `(('show_grid', 'Show Grid'), ('show_colorbar', 'Show Colo…` |

## Classes

### `TernaryWindow` *(extends `MatplotlibWindow`)*

A triangle for every sample, or one for all, with a dot for each particle.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_begin` | `(self)` |  |
| `_build` | `(self)` |  |
| `_settings_window` | `(self, scope)` |  |
| `_fill_menu` | `(self, menu, place)` |  |
| `_sample_at` | `(self, place)` | The sample whose own plot is at a place of the drawing, or None. |
| `_examine` | `(self, sample)` | Open a window with the triangle of one sample alone. |
| `_zoom_in` | `(self, least)` | Show only the part with at least some share of each isotope, in all plots. |
| `_zoom_to_particles` | `(self)` | Show the smallest triangle that holds all particles, with a margin. |
| `_show_all` | `(self)` | Show the whole triangle again. |
| `_refresh` | `(self)` |  |
| `_draw` | `(self, config)` |  |
| `_why_empty` | `(self)` |  |
| `_which_particles` | `(self, renderer)` | Which particles are shown, such as ``"with Ti, Fe and Al"``. |
| `_add_plots` | `(self, config, titles)` | Add an empty triangle for each title; their places are found later. |
| `_draw_groups` | `(self, groups, config)` | Draw the particles of each plot with the same colours, and their average. |
| `_draw_overlaid` | `(self, shown, config)` | Draw every sample in its colour, the stronger the larger the amount in a particle, and name them. |
| `_add_legend` | `(self, shown, colors, stars, config)` | Name the overlaid samples, with the average of their particles. |
| `_add_bar` | `(self, colors, config)` | Add the bar that shows which amount has which colour, at the right side. |
| `_isotope_names` | `(self, renderer=Renderer.MATHTEXT)` | The three isotopes as the user wants them written. |
| `_color_label` | `(self, config)` | What the colours stand for, with the unit. |
| `_show_about` | `(self, found, shown, config)` | Tell which particles are shown, and how much of them the three isotopes are. |
| `_lay_out` | `(self)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_spread` | `(shares)` | The mean and the standard deviation of shares, in percent. |
