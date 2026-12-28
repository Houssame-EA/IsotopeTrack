# `setup.py`

The page of the sweep window with what to try.

---

## Classes

### `SetupPart`

The setup page: the samples, the settings to go through and the time it takes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_build_setup_tab` | `(self)` | Build the scrollable setup tab with pinned run controls. |
| `_axis_box` | `(self, title, options, defaults, attr)` | Build a titled checkbox column and store its boxes on ``attr``. |
| `_is_unknown` | `(self)` | Return True when no ground truth is provided (default mode). |
| `_on_mode_changed` | `(self, advanced)` | Show/hide the ground-truth controls when the mode toggles. |
| `_refresh_components_note` | `(self, *_)` | Report what the components field parsed to, and what was dropped. |
| `_on_kfilter_toggled` | `(self, checked)` | Enable the cluster-count bounds only when filtering is on. |
| `_gather_kwargs` | `(self)` | Collect the current setup into :func:`run_sweep` keyword args. |
| `_update_estimate` | `(self)` | Show the estimated number of fits for the current setup. |
| `_collect_state` | `(self)` | Return a serialisable snapshot of setup and results. |
| `_save_state` | `(self)` | Persist the current snapshot on the node for later openings. |
| `_restore_state` | `(self)` | Restore setup and results from the node, if any were saved. |
| `_set_axis` | `(self, boxes, values)` | Check exactly the boxes whose option appears in ``values``. |
