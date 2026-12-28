# `samples_dialog.py`

The window of the Multi-Sample node.

---

## Classes

### `MultipleSampleSelectorDialog` *(extends `ShowsDilutions, RowHighlight, QDialog`)*

Multi-sample configurator: sample list with group fields, plus isotope chips.

Each sample shows its particle count and, once grouped, a colour tag
shared by its group. Shift-click ticks a range; "Group Checked" gives
the ticked samples one group name, suggested from their shared name when
the field is empty.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent, samples, current_selection=None, current_isotopes=None,` |  |
| `_restyle_base` | `(self)` | Re-apply the dialog's base stylesheet after a theme switch. |
| `_build` | `(self)` |  |
| `_make_section_label` | `(self, text)` |  |
| `_build_sample_list` | `(self, samples)` |  |
| `_load_isotopes` | `(self)` |  |
| `_visible_samples` | `(self)` | Samples shown under the current search, in list order. |
| `_one_update` | `(self)` | Refresh the dialog once after changing many samples, not after each. |
| `_on_change` | `(self, sample)` |  |
| `_on_clicked` | `(self, sample, checked)` | Tick or untick a range when Shift is held. |
| `_filter_samples` | `(self, text)` |  |
| `_select_all` | `(self)` |  |
| `_clear_all` | `(self)` |  |
| `_clear_groups` | `(self)` |  |
| `_group_targets` | `(self)` | The samples Group acts on: the highlighted ones, else the ticked shown ones. |
| `_suggestion` | `(self)` | Suggested group name for the samples Group would act on. |
| `_apply_group_to_checked` | `(self)` | Give the highlighted (or ticked) samples one group name and tick them. |
| `_hl_actions` | `(self)` | What the action bar and right-click menu can do with the highlighted samples. |
| `_include_highlighted` | `(self)` | Tick the highlighted samples. |
| `_exclude_highlighted` | `(self)` | Untick the highlighted samples. |
| `_ungroup_highlighted` | `(self)` | Clear the group of the highlighted samples. |
| `_hl_changed` | `(self)` | Keep the suggested group name in step with the highlight. |
| `_auto_group` | `(self)` | Detect sample groups by stripping common replicate suffixes and numeric endings. |
| `_group_colors` | `(self)` | A colour per group name, in the order the groups first appear. |
| `_update_preview` | `(self)` |  |
| `get_selection` | `(self)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `shift_held` | `()` | Whether Shift is held, for range selection in the sample lists. |
| `step_button` | `(text, tip)` | A small arrow button for stepping through samples. |
