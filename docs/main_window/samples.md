# `samples.py`

The list of samples in the sidebar.

---

## Classes

### `SampleList` *(extends `QTableWidget`)*

The samples of the project. The one that is clicked or reached with the keys opens.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the list, still empty. |
| `apply_theme` | `(self, glass=False)` | Use the colours of the current theme. |
| `refresh` | `(self)` | List the samples again, after some were added or removed. The open one stays selected. |
| `names` | `(self)` | The samples in the list. |
| `open` | `(self, name=None)` | Open a sample, and select its row. |
| `keyPressEvent` | `(self, event)` | Open the sample above or below, or go to the settings of the isotopes. |
| `_show_menu` | `(self, position)` | Show what can be done with the sample under the mouse. |
| `show_info` | `(self, name)` | Show the method, the instrument settings and the run of a sample. |
| `remove` | `(self, name)` | Remove a sample from the project, after asking. |
| `remove_all` | `(self)` | Remove every sample from the project, after asking. |
| `_confirmed` | `(self, title, text)` | Ask before something is removed. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_type_of` | `(source)` | What a sample was read from, such as ``"Folder"`` or ``"CSV"``. |
