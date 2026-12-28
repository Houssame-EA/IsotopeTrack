# `periodic_table_widget.py`

---

## Constants

| Name | Value |
|------|-------|
| `PRESET_LISTS` | `{'71A': ['Ag', 'Al', 'As', 'B', 'Ba', 'Be', 'Ca', 'Cd', '…` |
| `_LOADED_LISTS_KEY` | `'periodic_table/loaded_lists'` |

## Classes

### `AnimatedButton` *(extends `QPushButton`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialize the animated button for periodic table elements. |
| `set_element_data` | `(self, element_data)` | Cache element data to avoid repeated lookups. |
| `set_isotope_display` | `(self, display)` | Set the isotope display widget for this button. |
| `paintEvent` | `(self, event)` | Paint the button with highlight gradient overlay. |
| `set_highlight` | `(self, percentage, accumulate=True)` | Set or accumulate highlight percentage for the button. |
| `remove_highlight` | `(self, percentage)` | Remove a specific highlight percentage value. |
| `clear_highlights` | `(self)` | Clear all highlight values from the button. |
| `mousePressEvent` | `(self, event)` | Handle mouse press events for isotope selection. |

### `SelectableIsotopeLabel` *(extends `QLabel`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, text, isotope_mass, is_preferred=False, parent=None)` | Initialize selectable isotope label. |
| `setSelected` | `(self, selected)` | Set the selection state of the label. |
| `updateStyle` | `(self)` | Update the visual style based on selection and preference state. |
| `mousePressEvent` | `(self, event)` | Handle mouse press events on the label. |
| `enterEvent` | `(self, event)` | Handle mouse enter events for hover effect. |
| `leaveEvent` | `(self, event)` | Handle mouse leave events to restore normal style. |

### `IsotopeDisplay` *(extends `QFrame`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialize the isotope display panel. |
| `get_selected_isotopes_data` | `(self)` | Return selected isotopes in a serializable format. |
| `load_selected_isotopes` | `(self, isotopes_data)` | Load selected isotopes from saved data. |
| `set_available_masses` | `(self, available_masses)` | Set the available masses from loaded data. |
| `is_isotope_available` | `(self, isotope_mass)` | Whether an isotope was measured. |
| `set_isotopes` | `(self, element)` | Set the isotopes to display for an element. |
| `set_parent_button` | `(self, button)` | Set the parent button for this isotope display. |
| `toggle_at_position` | `(self, pos)` | Toggle visibility of the display at a specific position. |
| `hide_with_animation` | `(self)` | Hide the display with animation effect. |
| `_on_hide_finished` | `(self)` | Handle animation finished event for hiding. |
| `show_at_position` | `(self, pos)` | Show the display at a specific position with animation. |
| `mousePressEvent` | `(self, event)` | Handle mouse press events on the display. |
| `get_selected_isotopes` | `(self)` | Get list of selected isotopes. |
| `select_preferred_isotope` | `(self, mass)` | Select the preferred isotope with given mass. |
| `on_isotope_clicked` | `(self, label, isotope_mass)` | Handle isotope label click events. |
| `clear_selection` | `(self)` | Clear all selections and update button state. |

### `PeriodicTableWidget` *(extends `QDialog`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialize the periodic table widget. |
| `showEvent` | `(self, event)` | Keep the window invisible until the frosted backdrop is attached on first show. |
| `resizeEvent` | `(self, event)` | Keep the tint panel behind the grid the same size as the window. |
| `_on_glass_active` | `(self, inset)` | Frosted backdrop is on: keep the grid below the window buttons and repaint. |
| `apply_theme` | `(self, *_)` | Re-apply the theme-driven chrome of the periodic table. |
| `_refresh_all_element_buttons` | `(self)` | Re-apply the correct style to every element button based on |
| `_refresh_element_button_labels` | `(self, btn, enabled)` | Update the four internal labels (atomic number, symbol, name, |
| `_toolbar_btn_style` | `(p) → str` | Style for the small control-panel buttons (Clear/Save/Load/Confirm). |
| `_big_btn_style` | `(p, kind) → str` | Style for the big Save/Load Selections buttons. |
| `_disabled_element_style` | `(self) → str` | Style for an element button whose isotopes aren't in the |
| `add_control_panel` | `(self)` | Add control panel with preset lists and save/load buttons. |
| `offer_masses` | `(self, opened)` | Show the button for the masses that the isotopes take. |
| `confirm_selections` | `(self)` | Gather all selected elements and isotopes, close, then emit the signal. |
| `add_save_load_buttons` | `(self)` | Add save and load buttons to the dialog. |
| `save_selections` | `(self)` | Save selected isotopes to a simple text file. |
| `load_selections` | `(self)` | Load selected isotopes from a simple text file. |
| `update_selection` | `(self, selections_by_element: dict[str, list[float]]) → tuple[int, lis` | Updates the buttons with a batch selection of elements by masses. |
| `initUI` | `(self)` | Initialize the user interface and periodic table grid. |
| `create_element_button` | `(self, element)` | Create a button for a periodic table element. |
| `on_preset_selected` | `(self, preset_name)` | Handle preset list selection events. |
| `on_element_button_clicked` | `(self, element)` | Handle element button click events. |
| `on_isotope_selected` | `(self, element, mass, abundance)` | Handle isotope selection with abundance. |
| `get_element_style` | `(self, element, highlighted=False)` | Get the style for an element button. |
| `update_element_states` | `(self, available_masses, low_count_elements)` | Update element button states based on available masses. |
| `validate_selections_against_new_range` | `(self)` | Validate and clear selections that are no longer available in the new mass range. |
| `set_sample_context` | `(self, sample_name, sample_masses, blanking=None, acquisition=None)` | Restrict the table to the masses of the sample that is open. |
| `_blanking_marks` | `(self, symbol)` | Blanking mark, isotope notes and tooltip text for one element. |
| `_build_legend` | `(self)` | Legend of the element marks, in the empty space above the transition metals. |
| `_legend_swatch` | `(self, kind)` | Small picture of one element mark, drawn like the buttons. |
| `_refresh_legend` | `(self)` | Redraw the legend for the current theme and show it while a sample is open. |
| `_update_sample_label` | `(self)` | Show the followed sample, its mass range, dwell time, accumulations and cycles. |
| `usual_isotope` | `(self, symbol)` | The isotope that a click on an element chooses. |
| `_measured` | `(self, symbol, masses, only=None)` | The masses at which the isotopes of an element were measured. |
| `update_available_masses` | `(self, available_masses)` | Update which elements are available based on detected masses. |
| `get_element_by_symbol` | `(self, symbol)` | Get element data by symbol using O(1) lookup. |
| `close_all_isotope_displays_except` | `(self, current_button)` | Close all isotope displays except for the specified button. |
| `clear_all_highlights` | `(self)` | Clear all element highlights. |
| `clear_all_selections` | `(self)` | Clear all selected isotopes and highlights, respecting available mass range. |
| `clear_selections_in_range_only` | `(self)` | Clear only selections for elements within the available mass range. |
| `get_elements` | `(self)` | Return cached elements list using O(1) operation. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `loaded_lists` | `()` | Element lists loaded from files in the periodic table, by name. |
| `remember_loaded_list` | `(name, symbols)` | Remember the element list *name* (see :func:`loaded_lists`). |
| `named_element_lists` | `()` | Built-in presets and the lists loaded from files, by name. |
| `paint_chosen` | `(painter, tile, part)` | Show on the tile of an element that it is chosen: a grey level inside its frame, as high as its part. |
