# `results_box_plot.py`

Distribution Plot Node – Box / Violin / Strip / Bar-with-errors.

Keeps **PyQtGraph** for interactive zoom/pan.
Sidebar replaced by **right-click context menu** + settings dialog.
Uses shared_plot_utils for fonts, colors, sample helpers, and download.

---

## Constants

| Name | Value |
|------|-------|
| `PLOT_SHAPES` | `['Box Plot (Traditional)', 'Violin Plot', 'Box + Violin (…` |
| `BOX_DATA_TYPES` | `['Counts', 'Element Mass (fg)', 'Particle Mass (fg)', 'El…` |
| `BOX_DATA_KEY_MAP` | `{'Counts': 'elements', 'Element Mass (fg)': 'element_mass…` |
| `BOX_LABEL_MAP` | `{'Counts': 'Intensity (counts)', 'Element Mass (fg)': 'El…` |
| `BOX_DISPLAY_MODES` | `['Side by Side', 'Subplots by sample', 'Subplots by isoto…` |
| `BOX_SORT_OPTIONS` | `['No Sorting', 'Ascending', 'Descending', 'Alphabetical']` |
| `DEFAULT_ELEMENT_COLORS` | `['#663399', '#2E86AB', '#A23B72', '#F18F01', '#C73E1D', '…` |
| `DEFAULT_CONFIG` | `{'data_type_display': 'Counts', 'plot_shape': 'Box Plot (…` |
| `_DISPLAY_MODE_ALIASES` | `{'Individual Subplots': 'Subplots by sample', 'Grouped by…` |
| `_SHAPE_DRAWERS` | `{'Box Plot (Traditional)': _draw_box, 'Violin Plot': _dra…` |

## Classes

### `BoxPlotSettingsDialog` *(extends `QDialog`)*

Scope-aware settings dialog for Box Plot format or quantity controls.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, cfg, input_data, parent=None, scope='all')` | Preserved behavior: |
| `_build_ui` | `(self)` | Build settings widgets for the selected scope. |
| `_try_apply` | `(self)` |  |
| `_try_done` | `(self)` |  |
| `_pick_shade_color` | `(self)` |  |
| `_on_shade_type_changed` | `(self, text)` |  |
| `_move_up` | `(self)` |  |
| `_move_down` | `(self)` |  |
| `collect` | `(self)` | Collect settings from the active scope without touching missing widgets. |

### `_BoxMarks`

Collects what the boxes of one plot are made of and adds it in one go.

Every item added to a plot costs more than the one before it, and each box
has up to seven lines and markers. All lines with the same pen are therefore
drawn by one item, and so are all outliers and all means. The coloured
bodies stay separate items, since each one can be recoloured by itself.

Attributes:
    layer (int): Where new marks go. A higher layer is drawn on top.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, plot_item)` | Start an empty collection. |
| `_current` | `(self)` | The bodies, lines and points of the current layer. |
| `add_body` | `(self, item)` | Add a coloured body, such as a box, violin or cloud of dots. |
| `add_line` | `(self, x, y, color, width)` | Add a straight line between two points; one that is not finite is left out. |
| `add_points` | `(self, x, y, kind, **style)` | Add markers that share one look. |
| `flush` | `(self)` | Add everything collected to the plot, lowest layer first. |

### `BoxPlotDisplayDialog` *(extends `QDialog`)*

Main dialog with PyQtGraph plot and right-click context menu.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node, parent_window=None)` |  |
| `_build_ui` | `(self)` | Build plot canvas, stats row, and standardized bottom action buttons. |
| `_ctx_menu` | `(self, pos)` | Show Box Plot custom right-click menu with Box-specific quick actions. |
| `_plot_item_at` | `(self, pos)` | Resolve the clicked subplot via ``mapRectToScene`` hit testing. |
| `_sanitize_filename_part` | `(value)` | Convert subplot context text into a filesystem-safe token. |
| `_export_subplot` | `(self, plot_item, subplot_ctx)` | Export one already-rendered Box Plot subplot using shared workflow. |
| `_toggle` | `(self, key)` |  |
| `_set` | `(self, key, value)` |  |
| `_open_settings` | `(self, scope='all', title_override=None)` | Open scoped Box Plot settings dialog and apply updates on accept. |
| `_open_plot_settings` | `(self)` | Open rich PyQtGraph visual settings dialog bound to one PlotItem. |
| `_open_plot_format_settings` | `(self)` | Open Box Plot visual format settings in a config-driven route. |
| `_open_configure_plot_quantities` | `(self)` | Open quantity/data Box Plot settings routed from bottom button. |
| `_export_figure` | `(self)` | Export the current Box Plot figure using the existing helper. |
| `_disable_native_pyqtgraph_context_menu` | `(self)` | Disable native PyQtGraph menus locally for Box Plot dialog only. |
| `_reset_layout` | `(self)` | Reset Box Plot view ranges to auto layout without changing data. |
| `_get_custom_title_map` | `(self)` | Return the canonical custom-title mapping for this Box Plot dialog. |
| `_title_key_for_combined_plot` | `(is_multi)` | Return the stable custom-title key for one combined Box Plot. |
| `_title_key_for_sample_plot` | `(sample_name)` | Return the stable custom-title key for one sample subplot. |
| `_title_key_for_element_plot` | `(raw_element_key)` | Return the stable custom-title key for one element subplot. |
| `_effective_title_for_key` | `(self, plot_key, default_title='')` | Resolve the effective title for one Box Plot panel key. |
| `_apply_title_text_to_plot` | `(self, plot_item, title_text)` | Apply a Box Plot title while preserving the current title styling. |
| `_store_custom_title_text` | `(self, plot_key, title_text)` | Store or clear one display-only Box Plot title override. |
| `_apply_custom_title_edit` | `(self, plot_item, plot_key, title_text, default_title='')` | Persist one Box Plot title edit and reapply the effective title. |
| `_configure_plot_title` | `(self, plot_item, plot_key, default_title='')` | Bind text-only title editing and render the effective Box Plot title. |
| `_get_custom_axis_label_map` | `(self)` | Return the canonical custom axis-label mapping for this Box Plot. |
| `_effective_axis_labels_for_key` | `(self, plot_key, default_axis_labels)` | Resolve effective bottom/left axis labels for one Box Plot key. |
| `_store_custom_axis_label` | `(self, plot_key, axis_name, text, units)` | Store or clear one display-only Box Plot axis-label override. |
| `_apply_effective_axis_labels` | `(self, plot_item, plot_key, default_axis_labels)` | Apply effective Box Plot axis labels and persistence callbacks. |
| `_category_sort_mode` | `(cfg)` | Return the active Box Plot category sort mode. |
| `_refresh` | `(self)` | Rebuild the Box Plot from extracted data and current config. |
| `_draw_single_sample` | `(self, pi, data, cfg)` | Draw one sample panel with element-only x-axis labels. |
| `_draw_combined` | `(self, pi, plot_data, cfg)` | Draw the dense multi-sample ``Side by Side`` combined layout. |
| `_draw_subplots` | `(self, plot_data, cfg)` | Draw ``Subplots by sample`` as one panel per sample. |
| `_draw_grouped` | `(self, plot_data, cfg)` | Draw ``Subplots by isotope`` with one panel per element/isotope. |
| `_draw_by_sample` | `(self, plot_data, cfg)` | X-axis = samples (time-ordered), one subplot per element. |
| `_update_stats` | `(self, plot_data, multi)` |  |

### `BoxPlotNode` *(extends `QObject`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent_window=None)` |  |
| `set_position` | `(self, pos)` |  |
| `configure` | `(self, parent_window)` | Open this node's figure, reusing one persistent (hide-on-close) window. |
| `process_data` | `(self, input_data)` |  |
| `classifier_role` | `(self)` | The GROUPS-or-OFF role in force for this render (see |
| `classifier_scope` | `(self)` | The DEFINITION-or-TOTAL-PARTICLE aggregation scope in force for |
| `extract_plot_data` | `(self)` |  |
| `_extract_single` | `(self, data_key)` |  |
| `_extract_multi` | `(self, data_key)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_y_label` | `(cfg)` |  |
| `_element_color` | `(element, index, cfg)` |  |
| `_fmt_elem` | `(elem, cfg)` |  |
| `_is_multi` | `(input_data)` |  |
| `_available_elements` | `(input_data)` |  |
| `_filter_values` | `(values, data_type, log_y, cfg=None)` |  |
| `_apply_box_overlays` | `(plot_item, all_values_flat, cfg)` | Apply horizontal band + detection limit + figure box to a finished plot. |
| `_normalize_box_display_mode` | `(mode)` | Normalize legacy Box Plot display-mode values to supported UI modes. |
| `_apply_boxplot_grid` | `(plot_item, cfg)` | Apply config-driven grid visibility to one Box Plot ``PlotItem``. |
| `_sort_box_category_records` | `(records, sort_mode)` | Return Box Plot display records in the requested display order. |
| `_sort_box_sample_records` | `(records, sort_mode)` | Return ``Subplots by isotope`` sample records in subplot display order. |
| `_tag_box_color_identity` | `(item, cfg)` | Tag a box rect with its colour identity so double-click edits persist. |
| `_fit_tick_labels` | `(labels, width_px, char_px=7.5)` | Shorten each line of crowded tick labels so neighbours do not run into each other. |
| `_draw_box` | `(marks, x, values, color, alpha, width, cfg)` |  |
| `_draw_violin` | `(marks, x, values, color, alpha, width, cfg)` |  |
| `_draw_box_violin` | `(marks, x, values, color, alpha, width, cfg)` |  |
| `_draw_strip` | `(marks, x, values, color, alpha, width, cfg)` |  |
| `_draw_half_violin_box` | `(marks, x, values, color, alpha, width, cfg)` |  |
| `_draw_notched_box` | `(marks, x, values, color, alpha, width, cfg)` |  |
| `_draw_bar_errors` | `(marks, x, values, color, alpha, width, cfg)` |  |
| `_draw_single_element` | `(marks, x, values, sample_name, element, cfg, is_multi)` | Dispatch one series to the configured Box Plot shape drawer. |
| `_add_empty_panel_message` | `(plot_item, message='No valid data')` | Add a small, panel-local empty-state note for subplot readability. |
| `_add_stats_text` | `(plot_item, plot_data, cfg)` | Add statistics text box. |
