# `main.py`

The clustering window.

---

## Classes

### `ClusteringDisplayDialog` *(extends `FigurePart, OverviewPart, EvaluationPart, StabilityPart, ClusteringPart, ProgressPart, ResultsPart, QDialog`)*

The clustering window: the toolbar, the tabs and the line at the bottom.

What each part does is in its own file of this package; the computing is
in ``fitter`` (:class:`~results.cluster.fitter.Fitter`), without a window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, node, parent_window=None)` |  |
| `_on_app_theme_changed` | `(self, _name=None)` | Re-theme the dialog and redraw figures when the app theme changes. |
| `_apply_theme` | `(self)` | Apply the active palette to the whole dialog as one stylesheet. |
| `_build_ui` | `(self)` |  |
| `_make_btn` | `(self, text, slot)` | Make a toolbar button in the style of the window. |
| `_open_settings` | `(self)` |  |
| `_sync_live_tab` | `(self)` | Push the shared config into the ④ How it works tab. |
| `_on_node_changed` | `(self)` | Prepare the data again next time: the node got other data or settings. |
| `_build_live_tab` | `(self)` | Add the interactive '② Cluster' tab (animated clustering). |
| `_on_live_tab_shown` | `(self, idx)` | Refresh the live view's data when its tab is opened. |
| `closeEvent` | `(self, event)` | Ensure a running clustering worker finishes before teardown. |
