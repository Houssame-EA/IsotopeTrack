# `overview.py`

The tab with what each cluster is made of.

---

## Classes

### `OverviewPart`

The overview tab and its figure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_build_overview_tab` | `(self)` |  |
| `_on_overview_view_changed` | `(self, text)` | Handle a change to the Strips/Heatmap toggle in the Overview toolbar. |
| `_open_overview_element_picker` | `(self)` | Pop a small multi-select menu of available elements. |
| `_clear_overview_elements` | `(self)` | Empty the selected-elements list and redraw. |
| `_refresh_overview_elem_btn` | `(self)` | Sync the picker button's label with the current selection. |
| `_draw_overview` | `(self)` | Render the Overview tab: composition strips (or heatmap) on the |
| `_draw_overview_into` | `(self, target_fig)` | Draw the Overview content into an arbitrary Figure. |
| `_restyle_heatmap_axes` | `(self, ax, fig, cfg)` | Re-apply font and theme to an externally-drawn heatmap axes. |
| `_on_color_by_changed` | `(self, text)` | Redraw the cluster scatter when the user changes the Color-by selection. |
| `_update_color_by_visibility` | `(self)` | Hide the Color-by picker for single-sample input. |
| `_apply_display_settings` | `(self)` | Rebuild display labels and redraw all figures without re-clustering. |
