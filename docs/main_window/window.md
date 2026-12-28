# `window.py`

The window with the images of a laser: import its lines, look at each isotope, copy and save the images.

---

## Constants

| Name | Value |
|------|-------|
| `FILES` | `f'Laser project (*{laser_project.ENDING})'` |
| `MOST_CURVES` | `6` |
| `PANELS` | `(('images', 'Images'), ('facts', 'Lines on the stage'), (…` |
| `TO_MEASURE` | `12` |
| `MOST_TOLD` | `6` |
| `CLICK` | `'Click one to see it large, Cmd- or Ctrl-click to see sev…` |

## Classes

### `LaserWindow` *(extends `PageWindow`)*

Shows the images of the laser lines that the user imported.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the window, still without images. |
| `_build_list` | `(self)` |  |
| `isotope` | `(self)` | str \| None: The isotope that is shown large, or that of the panel that was clicked. |
| `_build_image` | `(self)` |  |
| `_build_panel_button` | `(self)` | The button that leaves only the figure, with a menu for each panel around it. |
| `_panels_chosen` | `(self)` | Show the panels that are chosen in the menu, and keep that for the next start. |
| `show_only_figure` | `(self, only)` | Hide everything around the figure, or show it again. |
| `keyPressEvent` | `(self, event)` | Esc shows everything again before it closes the window. |
| `_add_switch` | `(self, row, choose, sides)` | Add a switch with two or more sides to a row; the first one is on. |
| `_connect_facts` | `(self)` | Do what the user sets in the card beside the image. |
| `_build_isotopes` | `(self)` |  |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme. |
| `choose_folders` | `(self)` | Let the user choose run folders, and add their images. |
| `add_runs` | `(self, folders)` | Add the images of run folders. |
| `_list_images` | `(self, chosen)` |  |
| `remove` | `(self)` | Take the open image out of the list. |
| `image` | `(self)` | LaserImage \| None: The image that is open. |
| `delay` | `(self)` | float \| None: The time from a shot to its signal that was chosen for the open image, in s. |
| `_open` | `(self)` | Read the lines of the chosen image, when that was not done yet, and show it. |
| `_use_delay` | `(self, delay)` | Work the open image out again with another time from a shot to its signal. |
| `_can_read` | `(self, rows)` | Whether the run folders of an image are there; tells the user when they are not. |
| `_use_pixel` | `(self, single)` | Work all images out again with a pixel for each shot, or for each spot. |
| `_show` | `(self)` | Show what is open, or that there is nothing yet. |
| `_show_nothing` | `(self, name, why)` | Tell in the place of the picture why there is none. |
| `_line_of_shots` | `(self, image)` | The line that the shots are shown for: the one that is read already, or the one with most shots. |
| `_places` | `(self)` | dict[str, int]: The isotopes that are shown, and the place of their mass. |
| `_list_isotopes` | `(self)` | Give every isotope that is shown its small image. |
| `_strength` | `(self, name)` | How strong the signal of an isotope is; one above the gas blank comes before all others. |
| `_arrange` | `(self)` | Put the small images in as many columns as there is room for. |
| `resizeEvent` | `(self, event)` | Use the new room for the small images. |
| `values_of` | `(self, name)` | The values of an isotope in the unit that is chosen. |
| `_unit_text` | `(self)` | The unit of the values, as it stands behind a number. |
| `_layer` | `(self, isotopes, values)` | An isotope or a ratio with the ends of its colour scale. |
| `look_of` | `(self, name)` | How an isotope is drawn: like all, or with colours of its own when several are shown. |
| `_shown` | `(self, layers, look=None)` | An image or curves with these layers. |
| `shown` | `(self, name=None)` | What the large image shows. |
| `all_shown` | `(self)` | list[Shown]: An image for each chosen isotope; with the same scale when the user wants that. |
| `curves` | `(self)` | Shown: The chosen isotopes together, for the profile. |
| `_draw_small` | `(self)` | Draw the small images again. |
| `_draw` | `(self, *_)` | Draw the image, the profile or the shots, and tell about it. |
| `_tell` | `(self, shown, view)` | Write what is shown, and set what can be used for it. |
| `_title_of` | `(self, shown, view)` | What is shown. |
| `_draw_shots` | `(self)` | Show the shots of the chosen line; it is read again, because an image keeps only its pixels. |
| `_read_shots` | `(image, row)` | The signal of a line at the masses of the image, and its time from a shot to the signal. |
| `_region_moved` | `(self)` | Tell about the region at its new place. |
| `_tell_region` | `(self)` | Write the mean and the spread in the region, for each chosen isotope. |
| `show_isotope` | `(self, name, besides=False)` | Show an isotope large. |
| `_pick` | `(self, number)` | Make a panel the one whose colours and scale the user changes. |
| `_scale_typed` | `(self)` | Keep the typed ends of the colour scale for what is shown. |
| `_kind_changed` | `(self)` | Show isotopes or ratios. |
| `show_unit` | `(self, unit)` | Show the images in another unit. |
| `show_view` | `(self, view)` | Show the pixels, the curves or the shots. |
| `_look_changed` | `(self)` | Draw in the new colours, and keep them. |
| `panels` | `(self)` | list[dict]: What is chosen, as panels of the Figure Builder. |
| `copy` | `(self)` | Copy what is chosen. |
| `open_in_figure_builder` | `(self)` | Put what is chosen on the page of the Figure Builder that belongs to this window. |
| `save` | `(self)` | Save what is chosen as a picture, or its numbers. |
| `may_go` | `(self)` | Offer to save the images before they are gone. |
| `save_project` | `(self, other=False)` | Keep all images and how they are shown in a file. |
| `open_project` | `(self, path=None)` | Show the images of a file instead of those that are open. |
| `_is_kept_in` | `(self, path)` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings` | `()` |  |
| `rounded_up` | `(value)` | The next round number above a value, for the top of the colour scale. |
| `_key_of` | `(rows)` | Which image it is: the keys of its lines. |
