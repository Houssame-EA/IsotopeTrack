# `te_common.py`

Looks, small widgets and formulas that the calibration windows share.

---

## Constants

| Name | Value |
|------|-------|
| `ICON` | `'icon_name'` |
| `REMOVE_SAMPLES_TEXT` | `' Remove Selected Samples'` |
| `REMOVE_ICON` | `icons.REMOVE` |

## Classes

### `NumericDelegate` *(extends `QStyledItemDelegate`)*

Custom delegate that restricts table-cell editing to numeric values.

| Method | Signature | Description |
|--------|-----------|-------------|
| `createEditor` | `(self, parent, option, index)` | Create a QLineEdit with a QDoubleValidator for the given cell. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `base_stylesheet` | `(p) → str` | Stylesheet for the calibration and transport-rate windows. |
| `section_stylesheet` | `(p) → str` | Rules for the collapsible sections and panel headers of the TE windows. |
| `preview_styles` | `(p) → dict` | Stylesheets for the result-preview label, keyed 'default', 'error', |
| `return_button_style` | `(p) → str` | Stylesheet for the 'Back to Main' button of the calibration windows. |
| `return_button_icon_color` | `(p) → str` | Colour of the house icon on the 'Back to Main' button. |
| `hint_label` | `(text)` | A small grey text that explains a part of a window. |
| `panel_header` | `(text)` | The title of a part of a section. |
| `show_status` | `(label, text, done=True)` | Show how far a step is: in green when it is done, or else in grey. |
| `row_of` | `(*parts)` | A row of widgets at the left, as wide as they need. |
| `action_button` | `(text, slot, main=False, height=0, width=0, tip='', icon='')` | A button of a calibration window. |
| `color_icons` | `(window)` | Draw the icons of the buttons of a window in the colours of the theme. |
| `fixed_item` | `(text, data=None)` | A cell of a table that the user cannot edit. |
| `add_row` | `(table, texts)` | Add a row to a table. |
| `texts_of` | `(table)` | The texts in a table. |
| `create_scrollable_container` | `(parent_layout=None, spacing=15)` | Build a QScrollArea wrapping a container QWidget with a QVBoxLayout. |
| `save_csv` | `(parent, title, rows)` | Let the user choose a CSV file, write rows to it, and tell how it went. |
| `export_table_to_csv` | `(table, parent_widget, dialog_title='Export Detection Results')` | Export the contents of a QTableWidget or ResultsTableView to a CSV file. |
| `style_remove_button` | `(button, p=None)` | Give a Remove button the theme's danger colours and the icon of the main window. |
| `make_remove_button` | `(slot, tooltip)` | Create a themed "Remove Selected Samples" button. |
| `remove_menu_label` | `(count)` | Return the context-menu label for removing selected samples. |
| `remove_menu_icon` | `()` | Return the danger-coloured icon used in context menus, as in the main window. |
| `confirm_remove_samples` | `(parent, names, consequence)` | Ask before removing samples; Cancel is the default. |
| `mark_project_unsaved` | `(widget)` | Flag the main window's project as having unsaved changes. |
| `scroll_to` | `(widget)` | Scroll every scroll area around a widget to it, once the page has its new layout. |
| `particle_mass_from_diameter` | `(diameter_nm, density_g_cm3)` | Compute the mass of a spherical particle. |
| `number_method_transport_rate` | `(particles_detected, diameter_nm, concentration_ng_l, acquisition_time` | Calculate transport rate using the particle-number method. |
| `weight_method_transport_rate` | `(w_initial_g, w_final_g, w_waste_g, time_s)` | Calculate transport rate using the liquid-weight method. |
