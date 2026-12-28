# `undo_manager.py`

In-session undo/redo for IsotopeTrack's editable analysis state.

Captures the user-editable inputs — isotope selection, per-element detection
parameters (including parameters-table edits), time ranges that are left out,
calibration values, dilution, mass-fraction and density settings — as small
pickled snapshots, so Ctrl/Cmd+Z steps back through setting changes and
Ctrl/Cmd+Shift+Z steps forward again.

The loaded raw signal and everything that a detection finds, with its
thresholds, are deliberately not captured: a threshold always belongs to the
peaks that were found with it. So snapshots stay in the kilobyte range and undo
is fast even with a multi-gigabyte dataset open. After an undo the inputs
revert and the UI refreshes; the isotopes that have other settings than in
their last detection wait for the next one. Only the linear-range filter and
the coincidence method are applied at once.

Changes are detected by polling rather than by instrumenting every mutation
site, so no other code needs to know undo exists. What the app sets by itself,
such as an alpha or the settings of a sample that is opened, is no step. The
history resets when the loaded sample set changes, matching the rule that
whole-sample changes are not undoable.

---

## Constants

| Name | Value |
|------|-------|
| `_LINEAR_RANGE_FIELDS` | `('saturation_filter_enabled', 'saturation_remove', 'satur…` |
| `_COINCIDENCE_FIELDS` | `('coincidence_method', 'overlap_threshold_percentage')` |
| `_MASS_FRACTION_SERVICE_FIELDS` | `('element_mass_fractions', 'element_densities', 'element_…` |
| `_CALIBRATION_FIELDS` | `('isotope_method_preferences', 'calibration_results', 'av…` |
| `_NAMES` | `{'isotopes': ('selected_isotopes',), 'detection settings'…` |
| `_FIELDS` | `tuple((field for fields in _NAMES.values() for field in f…` |
| `_FOR_AMOUNTS` | `{'dilution', 'mass fractions', 'calibration'}` |
| `MAX_DEPTH` | `40` |
| `POLL_MS` | `1200` |
| `SOON_MS` | `250` |

## Classes

### `UndoManager` *(extends `QObject`)*

Polling, snapshot-based undo/redo for one ``MainWindow``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, main_window: MainWindow)` | Create the manager and its change-detection timer. |
| `start` | `(self)` | Begin watching for input changes. |
| `stop` | `(self)` | Stop watching for input changes. |
| `look_soon` | `(self)` | Look for a new step a moment after the last change. |
| `look_now` | `(self)` | Look for a new step, such as before the Edit menu opens. |
| `forget` | `(self)` | Forget all steps, as after a new import. |
| `_holder` | `(self, field)` | What has a field: the main window, or its mass fraction service. |
| `_snapshot` | `(self)` | Return the current editable inputs pickled, or None on failure. |
| `_has_data` | `(self)` | True when at least one sample is loaded. |
| `_current_sample_sig` | `(self)` | Signature of the loaded sample set. |
| `_maybe_record` | `(self)` | Push a new undo step when the inputs changed since the last one. |
| `can_undo` | `(self)` | True when there is an earlier state to return to. |
| `can_redo` | `(self)` | True when there is a later state to move forward to. |
| `undo` | `(self)` | Step back to the previous editable-input state. |
| `redo` | `(self)` | Step forward again after an undo. |
| `_go_to` | `(self, index, done)` | Restore a step, and say what it changed. |
| `_apply` | `(self, before, state)` | Restore a snapshot's inputs and refresh the UI to match. |
| `_refresh_ui` | `(self)` | Rebuild the input-facing UI from restored state without side effects. |
| `_notify` | `(self, msg)` | Show a brief toast for the undo/redo outcome if supported. |
| `_update_actions` | `(self)` | Keep the Edit-menu Undo/Redo actions' enabled state in sync. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_own_settings` | `(state)` | The detection settings that the user chose, without those that the app set by itself. |
| `_differs` | `(one, other)` | Whether two values are different; a number that is missing (NaN) is the same as another one. |
| `_what_changed` | `(before, after)` | What is different in two snapshots. |
| `_in_words` | `(before, after)` | The change between two snapshots as a short text, such as ``"detection settings of ⁵⁶Fe"``. |
