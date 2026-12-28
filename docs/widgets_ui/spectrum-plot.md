# `spectrum_plot.py`

The plot of a resolved mass spectrum, with the check of a peak.

---

## Classes

### `SpectrumPlotWidget` *(extends `Dressed, pg.PlotWidget`)*

Resolved mass spectrum for the Spectrum view, styled like the signal plot.

Choosing an isotope zooms onto its peak, shades the integration window
(green) and the baseline windows (orange), and shows the peak check in a
box in the top-right corner of the plot.

  Double-click             → Plot Settings, at what was clicked
  ⤢ button                 → full spectrum
  Right-click              → Zoom to isotope / Show full spectrum / Plot Settings…

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `resizeEvent` | `(self, event)` | Move the View All button and the overlays with the plot. |
| `names_now` | `(self)` | The open sample, for a title that changes with it. |
| `wear_look` | `(self)` | Look as the user wants, also the line, the box and the message. |
| `open_plot_settings` | `(self)` | Let the user change how the plot looks. |
| `mouseDoubleClickEvent` | `(self, event)` | Let the user change what is under the mouse. |
| `set_units` | `(self, units)` | Show the unit of the intensity. |
| `_style_action_button` | `(self)` | Give the button under the message the theme's accent colour. |
| `_on_action` | `(self)` | Run the callback of the button under the message. |
| `set_spectrum` | `(self, key, masses, intensity)` | Show a spectrum; nothing is redrawn when the same one is shown again. |
| `set_isotope` | `(self, target, windows, rows, markers=None)` | Mark the selected isotope and zoom onto its peak. |
| `zoom_to_isotope` | `(self)` | Zoom onto the selected isotope. |
| `show_full_spectrum` | `(self)` | Show the whole mass range. |
| `show_message` | `(self, text, action=None)` | Clear the plot and show a message in its centre. |
| `_render_info` | `(self)` | Draw the peak check box from the stored rows. |
| `_update_info_visibility` | `(self, *args)` | Show the peak check box only while the view is zoomed onto the selected isotope. |
| `_alert_color` | `(p, alert, default)` | Return the colour of a value: danger, warning or the default. |
| `_info_row_html` | `(self, p, name, value, alert)` | Return one table row of the peak check box. |
| `_render_markers` | `(self)` | Draw the expected and interfering m/z as labelled vertical lines. |
| `_place_overlays` | `(self, *args)` | Keep the peak check box in the top-right corner and the message centred. |
