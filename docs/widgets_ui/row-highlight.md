# `row_highlight.py`

Highlighting sample rows like files in the Finder, and acting on all of them at once.

---

## Classes

### `RowHighlight`

Finder-style highlighting of sample rows, shared by every list of samples.

Click highlights a row, Shift-click a range, Cmd/Ctrl-click adds or
removes one, Cmd/Ctrl+A highlights every shown row and Esc clears. The
dialog then acts on the highlighted rows from its action bar or the
right-click menu. A dialog using it provides ``_visible_samples()``,
``self._hl_row`` (``{sample: row widget}``) and ``_hl_actions()``.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_hl_init` | `(self)` | Start with nothing highlighted. |
| `_hl_track` | `(self, sample, row_w, *parts)` | Make clicks on a row (outside its checkbox and fields) highlight it. |
| `_hl_track_field` | `(self, sample, field)` | Make clicks in a text field of a row highlight that row too. |
| `eventFilter` | `(self, obj, event)` | Highlight on a left click on a tracked row. |
| `_hl_click` | `(self, sample, modifiers)` | Apply one click with its modifier keys. |
| `_hl_set` | `(self, samples)` | Highlight exactly *samples*. |
| `_hl_ordered` | `(self)` | Highlighted samples in list order. |
| `_hl_refresh` | `(self)` | Repaint the rows and update the action bar. |
| `_hl_changed` | `(self)` | Hook for dialogs that update other text when the highlight changes. |
| `_hl_widgets` | `(self)` | Widgets shown in the action bar before its buttons. |
| `_hl_build_bar` | `(self)` | The action bar shown under the list while rows are highlighted. |
| `_hl_menu` | `(self, sample, global_pos)` | Right-click menu with the same actions; a click outside the highlight highlights that row. |
| `_hl_menu_top` | `(self, menu, sample)` | Hook for entries shown first in the right-click menu of *sample*. |
| `keyPressEvent` | `(self, event)` | Cmd/Ctrl+A highlights every shown row; Esc clears the highlight before closing. |

### `SampleName` *(extends `QLabel`)*

A sample's name, shortened in the middle when there is no room for all of it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, name)` | Show a name; the whole of it is in the tooltip. |
| `minimumSizeHint` | `(self)` | Allow the name to get narrow, so what is beside it stays visible. |
| `paintEvent` | `(self, _event)` | Draw as much of the start and the end of the name as fits. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `checkbox_style` | `(p)` | Checkbox look shared by both sample lists. |
| `style_sample_scroll` | `(scroll, container)` | Let the sample list paint the themed background set in the dialog style. |
