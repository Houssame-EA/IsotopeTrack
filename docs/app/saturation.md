# `saturation.py`

The detector linear-range filter applied to a project's samples.

:class:`SaturationFilter` keeps the filter's settings and moves the particles of
events above the limit of an isotope out of the detection results, and back
again. The limits are found in the samples themselves, see
:mod:`app.linear_limits`, or typed; the windows are computed in
:mod:`core.detection.saturation`. The button, menu and settings dialog of the
filter are in :mod:`ui.dialogs.saturation`.

---

## Constants

| Name | Value |
|------|-------|
| `SETTINGS_KEYS` | `{'highlight': ('filters/saturation_highlight', True)}` |
| `WINDOW_ATTRIBUTES` | `{'saturation_filter_enabled': 'enabled', 'saturation_high…` |
| `SOURCE_MEASURED` | `'measured'` |
| `SOURCE_TYPED` | `'typed'` |
| `SOURCE_CALCULATED` | `'calculated'` |
| `SOURCE_NONE` | `'none'` |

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
    overrides (dict): Limits typed for all samples, ``{isotope: counts per point}``.
    sample_overrides (dict): Limits typed for one sample,
        ``{sample: {isotope: counts per point}}``.
    calculated (dict): Limits from three other isotopes of the sample, see
        :mod:`app.three_isotopes`, ``{sample: {isotope: counts per point}}``.
    measured (app.linear_limits.LinearLimits): The limits that were found.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Create the filter of *window*, off, with the saved settings. |
| `_window` | `(self)` | The main window, held weakly so the filter never keeps a closed window alive. |
| `load_settings` | `(self)` | Read the saved settings; a missing one keeps its default. |
| `save_settings` | `(self)` | Save the settings for the next sessions. |
| `limit_info` | `(self, sample_name, isotopes=None)` | Each isotope's limit in a sample, with where it comes from. |
| `set_limit` | `(self, sample_name, isotope, limit)` | Type the limit of an isotope in one sample. |
| `limits` | `(self, sample_name, isotopes=None)` | Each isotope's limit in a sample, in counts per point. |
| `particles_above` | `(self, sample_name, isotope, limit)` | Particles of one isotope above *limit*, kept or already removed. |
| `_merge_back` | `(self, sample_name, detected)` |  |
| `particles_of` | `(self, sample_name, isotope)` | The particles of one isotope, kept or already removed. |
| `count_of` | `(self, sample_name, isotope)` | How many particles of one isotope there are, kept or already removed. |
| `forget_events` | `(self, sample_name=None)` | Look for the particles above the limits again when they are asked for. |
| `events_above` | `(self, sample_name)` | Particle events of a sample that go above the limit of any isotope. |
| `apply` | `(self, samples=None, alive=None)` | Re-evaluate the filter from scratch for each sample. |
| `restore` | `(self, samples=None)` | Merge previously filtered particles back into the results, in time order. |
| `excluded_time` | `(self, sample_name=None)` | Time the filter removes from a sample's analysis, in seconds. |
| `highlighted` | `(self, sample_name, isotope)` | Particles of one isotope to highlight in the signal plot. |
| `trigger_events` | `(self, sample_name)` | Every particle of a sample above its own isotope's limit. |
| `highlight_groups` | `(self, sample_name, isotope)` | Particles of one isotope to mark in the signal plot, split by cause. |
| `isotopes_removed` | `(self, removed_isotopes)` | Forget the filtered particles of isotopes removed from the selection. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_sort_by_left` | `(particles)` |  |
