# `saturation.py`

Button, menu and settings dialog of the detector linear-range filter.

The filter itself is :class:`app.saturation.SaturationFilter`, reached as
``window.saturation_filter``. These functions take the main window, show or
change the filter's state, and refresh the window afterwards.

---

## Constants

| Name | Value |
|------|-------|
| `SOURCE_TEXT` | `{SOURCE_EQUATION: 'equation', SOURCE_TYPED: 'typed', SOUR…` |
| `LIMIT_COLUMN` | `1` |
| `PAIR_TABLE_HEIGHT` | `200` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_n_removed` | `(window, sample_name=None)` |  |
| `update_button_text` | `(window)` | Show the filter's state on its button. |
| `sync_button` | `(window)` | Match the button to the filter's state without triggering it, e.g. after loading a project. |
| `status_text` | `(window, n)` | Status-bar message after the filter ran. |
| `refresh_all` | `(window)` | Bring every sample of the window up to date after the filter changed. |
| `apply_again` | `(window)` | Follow the filter's settings after they were changed elsewhere, such as by Undo. |
| `on_toggled` | `(window, checked)` | Switch the filter on or off from its button. |
| `show_menu` | `(window, pos)` | Show the right-click menu of the filter's button. |
| `_limit_text` | `(limit)` |  |
| `_parse_limit` | `(text)` |  |
| `_isotopes_in` | `(window, sample)` | The isotopes detected in a sample, by mass. |
| `_info_text` | `(window, sample, info)` |  |
| `_factor_text` | `(factor_info)` |  |
| `_pair_table` | `(factor_info)` |  |
| `_fill_table` | `(table, window, sample, info, typed)` |  |
| `configure` | `(window)` | Open the filter's dialog: each isotope's limit, and what happens above it. |
