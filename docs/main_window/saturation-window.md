# `saturation_window.py`

The window with the limits of the detector in a sample, and what happens to the particles above them.

---

## Constants

| Name | Value |
|------|-------|
| `ABOUT` | `'Dev new. Above its limit, the detector (ADC) counts an i…` |
| `SOURCE_TEXT` | `{SOURCE_MEASURED: 'measured here', SOURCE_CURVE: 'mass cu…` |
| `LEGEND` | `{SOURCE_MEASURED: 'measured in this sample', SOURCE_CURVE…` |
| `MOST_NAMED` | `7` |

## Classes

### `SaturationWindow` *(extends `PageWindow`)*

The limits of the open sample, over the mass, and what to do with the particles above them.

Nothing is changed before :meth:`keep`.

Args:
    window (MainWindow): The window, with a sample open.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` |  |
| `_open_history` | `(self)` | Open the history. A curve that is chosen there is shown here at once, and used with Apply. |
| `reject` | `(self)` | Close the window, with the curve that was used before. |
| `_look_again` | `(self)` | Work out every limit again, and the particles above it. |
| `_limits_card` | `(self)` |  |
| `_choice_card` | `(self)` |  |
| `_plot_card` | `(self)` |  |
| `_about_curve` | `(self)` | What stands below the plot. |
| `_change_curve` | `(self)` | Put every limit on the curve, or go back to those that were measured. Typed ones stay. |
| `_measured` | `(self)` | dict[str, float]: The limits that this sample shows, above the background. |
| `_look_up` | `(self, name)` | The limit of an isotope when none is typed. |
| `limit_of` | `(self, name)` | The limit of an isotope as the window shows it. |
| `_particles_above` | `(self, name)` | The particles of an isotope above its limit, by their first and last point. |
| `_events` | `(self, names)` | How many particles are above the limit of any of some isotopes; one with several counts once. |
| `_show` | `(self)` |  |
| `_tell` | `(self)` |  |
| `_listed` | `(elements)` |  |
| `_draw` | `(self)` |  |
| `_name_points` | `(self, points)` | Write the names beside the points, first of those with the most particles above the limit. |
| `_edited` | `(self, item)` |  |
| `_reset` | `(self)` |  |
| `keep` | `(self)` | Give the filter what was typed and chosen. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `parse_limit` | `(text)` | The limit that a user typed. |
| `_superscript` | `(name)` |  |
