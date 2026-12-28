# `settings_dialog.py`

Settings window of IsotopeTrack.

One window holds every app-wide preference: the theme, the units and number
format, automatic saving, update checks and crash reports. Every change is
applied at once and saved, so the window has no OK or Cancel button.

Open it with :func:`open_settings`; only one Settings window exists at a time.

---

## Constants

| Name | Value |
|------|-------|
| `PAGE_APPEARANCE` | `'appearance'` |
| `PAGE_UNITS` | `'units'` |
| `PAGE_AUTOSAVE` | `'autosave'` |
| `PAGE_UPDATES` | `'updates'` |
| `_PAGES` | `((PAGE_APPEARANCE, 'Appearance', 'fa6s.palette'), (PAGE_U…` |
| `_SETTINGS_ORG` | `'IsotopeTrack'` |
| `_MIN_AUTOSAVE_MS` | `30000` |

## Classes

### `ThemeCard` *(extends `QAbstractButton`)*

A clickable miniature of the app window for one theme choice.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, mode: str, parent=None)` |  |
| `_draw_window` | `(self, painter: QPainter, rect: QRectF, dark: bool) → None` |  |
| `paintEvent` | `(self, _event) → None` |  |
| `enterEvent` | `(self, event) → None` |  |
| `leaveEvent` | `(self, event) → None` |  |

### `_Card` *(extends `QFrame`)*

A rounded group of setting rows separated by thin lines.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `add_widget` | `(self, widget: QWidget) → QWidget` |  |
| `add_row` | `(self, title: str, hint: str \| None, *controls: QWidget) → QWidget` |  |

### `_Page` *(extends `QWidget`)*

A scrollable settings page with a title, a subtitle and sections.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title: str, subtitle: str, parent=None)` |  |
| `section` | `(self, title: str \| None=None) → _Card` |  |
| `finish` | `(self) → None` |  |

### `SettingsWindow` *(extends `QDialog`)*

The Settings window: sidebar of pages on the left, page on the right.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` |  |
| `_build_sidebar` | `(self) → QFrame` |  |
| `show_page` | `(self, key: str) → None` | Show the page named *key* (one of the ``PAGE_*`` constants). |
| `_build_appearance` | `(self) → _Page` |  |
| `_choose_theme` | `(self, mode: str) → None` |  |
| `_sync_theme_cards` | `(self) → None` |  |
| `_build_units` | `(self) → _Page` |  |
| `_chosen_units` | `(self) → ExportUnits` |  |
| `_decimals_field` | `(self, kind)` | The field for the decimals of a kind of number. Its lowest value leaves them to the app. |
| `_load_units` | `(self, u: ExportUnits, commit: bool=False) → None` |  |
| `_schedule_units` | `(self, *_)` |  |
| `_update_preview` | `(self) → None` |  |
| `_commit_units` | `(self) → None` |  |
| `_build_autosave` | `(self) → _Page` |  |
| `_on_autosave_toggled` | `(self, enabled: bool) → None` |  |
| `_commit_autosave` | `(self) → None` |  |
| `_build_updates` | `(self) → _Page` |  |
| `_check_updates_now` | `(self) → None` |  |
| `refresh` | `(self) → None` | Reload every control from the saved settings. |
| `_apply_theme` | `(self) → None` |  |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings_qss` | `(p: Palette) → str` | Style sheet of the Settings window for palette *p*. |
| `_label` | `(text: str, name: str, wrap: bool=False) → QLabel` |  |
| `_main_windows` | `()` |  |
| `open_settings` | `(parent=None, page: str \| None=None) → SettingsWindow` | Show the Settings window, creating it if needed, and bring it to front. |
