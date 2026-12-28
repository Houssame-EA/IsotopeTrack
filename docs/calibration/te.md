# `TE.py`

---

## Constants

| Name | Value |
|------|-------|
| `_METHOD_SIGNAL_MAP` | `calibration_registry.label_to_signal_map()` |

## Classes

### `TransportRateCalibrationWindow` *(extends `QDialog`)*

Top-level dialog housing the three calibration method widgets.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, selected_methods, parent=None)` | Initialise the Transport Rate Calibration dialog. |
| `closeEvent` | `(self, event)` | Hide the window instead of destroying it on close. |
| `apply_theme` | `(self, *_)` | Re-apply all stylesheets from the current theme palette. |
| `_build_ui` | `(self)` | Construct the header, method selector, content area, and scroll wrapper. |
| `_watch_methods` | `(self, scroll)` | Warn about problems in the signals and the lines of the method that is shown. |
| `_changed` | `(self, method, then)` | Tell the warnings that a method changed, when it is the one that is shown. |
| `flow_rate_ul_s` | `(self)` | Sample flow rate entered in the top bar, in µL/s, or None when empty. |
| `_load_flow_rate` | `(self)` | Fill the top bar from the flow rate stored in the main window (project). |
| `_on_flow_rate_unit_changed` | `(self, unit)` | Keep the same flow when only the unit changes, by converting the number shown. |
| `_on_flow_rate_changed` | `(self)` | Store the flow rate in the main window and show the new efficiency. |
| `_refresh_efficiency` | `(self)` | Show the efficiency of the main window's average transport rate. |
| `_show_selected_method` | `(self, index)` | Swap the visible calibration widget to match the combo-box selection. |
| `_on_calibration_completed` | `(self, method, transport_rate)` | Re-emit the calibration result with a standardised method name. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_ual` | `()` | Return the UserActionLogger, or None if logging isn't ready. |
