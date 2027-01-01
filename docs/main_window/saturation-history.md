# `saturation_history.py`

The window with the limits of all earlier sessions, and the fit of the mass curve from them.

---

## Constants

| Name | Value |
|------|-------|
| `FONT` | `'Times New Roman'` |
| `ABOUT` | `'Every sample that shows its own limits is added here by …` |
| `FIELDS` | `('date', 'project', 'sample', 'instrument', 'dwell_ms', '…` |
| `COLUMNS` | `('Fit', 'Date', 'Project', 'Instrument', 'Dwell time', 'S…` |
| `KEY` | `Qt.ItemDataRole.UserRole` |
| `DATE_WIDTH` | `0.2` |
| `FLAT` | `CurveShape(0.0, 0.0, {})` |

## Classes

### `SaturationHistoryWindow` *(extends `PageWindow`)*

The limits of all sessions over the mass, and the curve that suits them.

Attributes:
    shapes (dict[str, dict]): The shapes that the project uses, by
        instrument. Another one than at the start when the user chose it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, shapes, parent=None, instrument=None, kept=None)` | Show the sessions. |
| `used` | `(self)` | CurveShape \| None: The shape that the project uses now, None when none is known for the instrument. |
| `_plots` | `(self)` |  |
| `_sessions_card` | `(self, there)` |  |
| `_other_instrument` | `(self, _)` |  |
| `_rows_chosen` | `(self)` | Show the instrument of the rows that were clicked, when it is another one. |
| `_choose_rows` | `(self, keys)` | Choose the rows of some sessions again, after the table was filled. |
| `_here` | `(self)` | list[Day]: The sessions of the instrument that is shown. |
| `_for_fit` | `(self)` | list[Session]: What the ticked sessions have for a fit. |
| `_height` | `(self, day, form)` | The middle height of the curves of a session. |
| `_fill` | `(self)` | Show the sessions in the table again. |
| `_ticked` | `(self, item)` |  |
| `_chosen` | `(self)` | set[str]: The keys of the sessions whose rows are chosen. |
| `_say_state` | `(self)` |  |
| `_show` | `(self)` |  |
| `_tell` | `(self)` | Write the numbers of the curve, and what can be done. |
| `_about` | `(self, sessions)` | What stands below the table. |
| `_draw` | `(self)` | Draw the limits over the mass, and the heights. |
| `_draw_limits` | `(self, form)` |  |
| `_points` | `(plot, spots, size)` |  |
| `_name_elements` | `(self, spots, form)` | Write the elements beside their points, first of those that are far from the curve. |
| `_write` | `(plot, text, x, y, anchor, size)` |  |
| `_draw_heights` | `(self, days, form)` | Draw the height of each session, from the oldest; those with the same dwell time are joined. |
| `_fit` | `(self)` | Fit the ticked sessions, still without using it. |
| `_choose` | `(self, form)` | Use a shape in this project and in new ones, and close the window. |
| `_remove` | `(self)` | Take the chosen sessions out, after asking. |
| `_export` | `(self)` | Save every limit of the history as a CSV file. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme, also in the plots. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `draw_axes` | `(plot, left, bottom)` | Give a plot the look of the figures. |
| `tiles_qss` | `(p)` | str: The look of the cards with the results, in the colours of palette *p*. |
| `_name` | `(element, mass)` |  |
| `_percent` | `(part)` |  |
| `_arrow` | `(before, after)` | What a value was and is, once when nothing was fitted. |
