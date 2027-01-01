# `window.py`

The window with the results canvas, its palette and the Insights.

---

## Classes

### `CanvasResultsDialog` *(extends `QDialog`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `batched_windows` | `(self)` | list[MainWindow]: The windows that the Batch Windows nodes take, also closed ones. |
| `refresh_data` | `(self, changed_samples=None)` | Update the nodes that use samples whose results changed. |
| `end` | `(self)` | Close for good: let go of the particles in the nodes, and free the window. |
| `_show_refresh_progress` | `(self, remaining, total)` | Show in the status bar how many nodes are still updating. |
| `_apply_chrome_theme` | `(self)` | Re-style the dialog chrome and its header controls for the current theme. |
| `_logo_style` | `()` |  |
| `_on_glass_active` | `(self, inset)` | Frosted backdrop is on: let the palette column run up under the window buttons. |
| `_palette_max_width` | `(self)` | Widest useful node list: every name visible, nothing more. |
| `_set_palette_width` | `(self, width)` | Resize the node list, kept between the minimum and the all-names-visible width. |
| `_restore_palette_width` | `(self)` | Apply the width chosen last time, once the buttons know their size. |
| `_save_palette_width` | `(self)` | Remember the node list width for the next time the canvas opens. |
| `_on_insights_dragged` | `(self, _pos, _index)` | Dragging the Insights edge past its minimum closes it, like its button. |
| `_toggle_palette` | `(self)` | Show or hide the node list; nodes stay reachable from the right-click menu. |
| `_restore_panels` | `(self)` | Reopen the node list and Insights as they were left last time. |
| `_save_insights_state` | `(self)` | Remember whether Insights is open and how wide it is. |
| `_build` | `(self)` |  |
| `_update_sel` | `(self, count)` |  |
| `_tool_btn_style` | `()` |  |
| `clear_canvas` | `(self)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `show_canvas_results` | `(parent_window)` |  |
