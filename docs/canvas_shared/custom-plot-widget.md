# `custom_plot_widget.py`

The plots of signals over time, and of what is calculated from them.

How they look is changed in :mod:`widget.plot_settings` and kept by
:mod:`widget.plot_look`.

---

## Classes

### `CustomPlotItem` *(extends `pg.PlotItem`)*

A plot whose right-click menu opens the plot settings.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, *args, **kwargs)` |  |
| `getContextMenus` | `(self, event)` |  |

### `EnhancedPlotWidget` *(extends `Dressed, pg.PlotWidget`)*

The plot of a signal over time, with a cross under the mouse and time ranges that are left out.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `setup_interaction_features` | `(self)` |  |
| `setup_appearance` | `(self)` | Give the plot its axes and its legend, as the user wants them to look. |
| `wear_look` | `(self)` | Look as the user wants, also the cross under the mouse. |
| `open_plot_settings` | `(self)` | Let the user change how the plot looks. |
| `mouseDoubleClickEvent` | `(self, event)` | Let the user change what is under the mouse, but not in a range that is left out. |
| `resizeEvent` | `(self, event)` |  |
| `_install_exclusion_context_menu` | `(self)` | Add 'Add exclusion region here (this element / whole sample)' and |
| `_capture_context_menu_position` | `(self)` | Cache the data-X under the cursor when the context menu opens. |
| `_add_exclusion_region_at_cursor` | `(self, scope='element')` | Create a new band centred on the last right-click X-position. |
| `add_exclusion_region` | `(self, x_min, x_max, scope='element')` | Add a new exclusion band spanning [x_min, x_max] (data coords). |
| `remove_exclusion_region` | `(self, region)` | Remove a single exclusion band. Emits exclusionRegionsChanged. |
| `clear_exclusion_regions` | `(self)` | Remove every exclusion band. Emits exclusionRegionsChanged. |
| `exclusion_items` | `(self)` | The exclusion bands on the plot. |
| `get_exclusion_regions` | `(self)` | Return excluded X-ranges as a list of (x_min, x_max, scope). |
| `set_exclusion_regions` | `(self, regions)` | Replace the current set of exclusion bands with the given list. |
| `get_exclusion_mask` | `(self, x_array)` | Boolean mask the same length as `x_array`. |
| `_on_region_edited` | `(self, *_)` |  |
| `_emit_exclusion_changed` | `(self)` |  |
| `clear` | `(self)` |  |
| `wheelEvent` | `(self, event)` |  |
| `mouse_moved` | `(self, pos)` |  |

### `StyledPlotWidget` *(extends `EnhancedPlotWidget`)*

IsotopeTrack-styled plot for non-time data (regressions, histograms).

Same fonts, axes, legend and light/dark theming as the main time plot, but
without the crosshair and the time-exclusion right-click entries.

| Method | Signature | Description |
|--------|-----------|-------------|
| `setup_interaction_features` | `(self)` | Mouse zoom only; no crosshair lines. |
| `_install_exclusion_context_menu` | `(self)` | Time-exclusion bands do not apply to these plots. |
