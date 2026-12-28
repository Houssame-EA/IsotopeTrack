# `sample_dialog.py`

The window of the Single Sample node.

---

## Classes

### `SampleSelectorDialog` *(extends `ShowsDilutions, RowHighlight, QDialog`)*

Single-sample configurator: samples on the left, isotope chips on the right.

Each sample shows its particle count. Shift-click ticks a range. The
arrow buttons step to the previous or next sample; when the node passes
``on_step``, each step is applied at once so the connected plots update
while the dialog stays open.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent, samples, current_selection=None, current_isotopes=None,` |  |
| `_restyle_base` | `(self)` | Re-apply the dialog's base stylesheet after a theme switch. |
| `_build` | `(self)` |  |
| `_make_section_label` | `(self, text)` |  |
| `_build_sample_list` | `(self, samples)` |  |
| `_load_isotopes` | `(self)` |  |
| `_visible_samples` | `(self)` | Samples shown under the current search, in list order. |
| `_on_check` | `(self, sample)` |  |
| `_on_clicked` | `(self, sample, checked)` | Tick or untick a range when Shift is held. |
| `_hl_actions` | `(self)` | What the action bar and right-click menu can do with the highlighted samples. |
| `_include_highlighted` | `(self)` | Tick the highlighted samples. |
| `_exclude_highlighted` | `(self)` | Untick the highlighted samples. |
| `_step` | `(self, delta)` | Show the previous or next sample on its own, and apply it when the node allows. |
| `_filter_samples` | `(self, text)` |  |
| `_select_all` | `(self)` |  |
| `_clear_all` | `(self)` |  |
| `_update_preview` | `(self)` |  |
| `get_selection` | `(self)` |  |
