# `panel/main.py`

The Insights panel beside the results canvas.

---

## Classes

### `InsightsPanel` *(extends `MenusPart, CardsPart, AddingPart, QWidget`)*

Resizable pane that searches the data and lists what it finds.

Embedded as the rightmost pane of the canvas splitter and hidden by default,
toggled by the button from :func:`~results.insights.panel.toggle.insights_button`.

The panel searches on its own: when it is shown, when the loaded samples or
their replicate groups change, and when another plot type is picked. Every
loaded sample and every element is searched, whatever is selected on the
canvas. The plot types menu chooses which kinds of plot to search for;
findings are listed under section headings, and each card builds its plot
with only the samples and elements the finding is about.

Use :func:`~results.insights.panel.toggle.add_insights_panel` to construct and attach one rather than
instantiating this directly.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, scene, parent_window, parent=None)` | Build the panel and subscribe it to theme and selection changes. |
| `_build_ui` | `(self)` | Assemble the header, scope summary, plot type menu and finding list. |
| `_apply_theme` | `(self)` | Restyle the panel from the current theme palette. |
| `_set_status` | `(self, text: str)` | Show a short progress line under the header, or hide it when empty. |
| `scan` | `(self, force: bool=False)` | Search for whatever the picked plot types still need. |
| `_refresh_clicked` | `(self)` | Search again from scratch after the refresh button is pressed. |
| `_resolve` | `(self) → AnalysisScope` | The scope for the node being searched, or every loaded sample under "All". |
| `_theme_changed` | `(self, _name)` | Follow the theme. A function in place of this method would keep the closed panel, and its canvas, for good. |
| `_on_units_changed` | `(self, *_)` | Write the findings again in the newly chosen units. |
| `refresh` | `(self)` | Search everything again from scratch. |
| `_check_scope` | `(self)` | Search again when the loaded samples or replicate groups have changed. |
| `_on_scene_selection` | `(self, *_)` | Re-check the scope soon after the canvas changes. |
| `_stop_worker` | `(self)` | Cancel any in-flight analysis and stop listening to it. |
| `_retire` | `(self, w)` | Keep a worker referenced until its thread has really ended. |
| `_reap_retired` | `(self, w=None)` | Release a kept worker once its thread has fully exited. |
| `_update_sample_strip` | `(self, scope: AnalysisScope \| None=None)` | Describe which samples are searched and how they group into replicates. |
| `_on_partial` | `(self, suggestions: list[Suggestion], detector: str, scope_key: str)` | Show one detector's findings as soon as it finishes. |
| `_on_done` | `(self, keys=frozenset(), scope_key: str='')` | Finish a search and start another if more plot types were picked meanwhile. |
| `_flash_status` | `(self, message: str, msec: int=2600)` | Show a transient message in the status line. |
| `showEvent` | `(self, event)` | Start searching as soon as the panel is shown. |
| `hideEvent` | `(self, event)` | Stop watching for data changes while hidden. |
| `closeEvent` | `(self, event)` | Release resources if the panel is ever closed directly. |
| `stop` | `(self, *_)` | Stop watching for changes, and any running analysis. |
