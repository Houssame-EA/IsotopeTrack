# `saturation.py`

The detector linear-range filter applied to a project's samples.

:class:`SaturationFilter` keeps the filter's settings, works out each
isotope's count limit per sample and moves the particles of events above the
limit out of the detection results, and back again. The limits and windows
are computed in :mod:`core.detection.saturation`; its button, menu and
settings dialog are in :mod:`ui.dialogs.saturation`.

---

## Constants

| Name | Value |
|------|-------|
| `SETTINGS_KEYS` | `{'highlight': ('filters/saturation_highlight', True)}` |
| `WINDOW_ATTRIBUTES` | `{'saturation_filter_enabled': 'enabled', 'saturation_high…` |
| `SOURCE_EQUATION` | `'equation'` |
| `SOURCE_TYPED` | `'typed'` |
| `SOURCE_NONE` | `'none'` |
| `CHANNEL_MATCH_DA` | `0.3` |

## Classes

### `SaturationFilter`

Settings and actions of the linear-range filter of one main window.

The filter works on the window's per-sample data: detected peaks, run
info, stored spectra, time arrays and the filter's own per-sample stores.

Attributes:
    enabled (bool): Whether the filter is on.
    highlight (bool): Whether particles above the limit are highlighted in the plot.
    remove (bool): True to remove events above the limit on all isotopes
        and take their time out; False to keep them and only highlight them.
    overrides (dict): Typed limits, ``{isotope: counts per point}``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Create the filter of *window*, off, with the saved settings. |
| `_window` | `(self)` | The main window, held weakly so the filter never keeps a closed window alive. |
| `load_settings` | `(self)` | Read the saved settings; a missing one keeps its default. |
| `save_settings` | `(self)` | Save the settings for the next sessions. |
| `_isotope_table` | `(self)` |  |
| `_channel` | `(self, sample_name, mass)` | Signal of one mass in a sample: selected, deselected this session, or stored reserve. |
| `_factor_key` | `(self)` |  |
| `factor_info` | `(self)` | The project's day correction ``k`` and the isotope pairs it was measured on. |
| `_measure_factor` | `(self)` |  |
| `limit_info` | `(self, sample_name, isotopes=None)` | Each isotope's limit in a sample, with where it comes from. |
| `limits` | `(self, sample_name, isotopes=None)` | Each isotope's limit in a sample, in counts per point. |
| `accumulations_measured` | `(self, sample_name)` | Whether a sample was acquired at the accumulations the limits were measured at. |
| `particles_above` | `(self, sample_name, isotope, limit)` | Particles of one isotope above *limit*, kept or already removed. |
| `_merge_back` | `(self, sample_name, detected)` |  |
| `apply` | `(self, samples=None)` | Re-evaluate the filter from scratch for each sample. |
| `restore` | `(self, samples=None)` | Merge previously filtered particles back into the results, in time order. |
| `excluded_time` | `(self, sample_name=None)` | Time the filter removes from a sample's analysis, in seconds. |
| `highlighted` | `(self, sample_name, isotope)` | Particles of one isotope to highlight in the signal plot. |
| `trigger_events` | `(self, sample_name)` | Every particle of a sample above its own isotope's limit. |
| `highlight_groups` | `(self, sample_name, isotope)` | Particles of one isotope to mark in the signal plot, split by cause. |
| `isotopes_removed` | `(self, removed_isotopes)` | Forget the filtered particles of isotopes removed from the selection. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_closest` | `(masses, target, tol=CHANNEL_MATCH_DA)` |  |
| `_sort_by_left` | `(particles)` |  |
