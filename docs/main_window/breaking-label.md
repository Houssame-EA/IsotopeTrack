# `breaking_label.py`

A text that also goes on to the next line inside a long name, such as the name of a sample.

---

## Constants

| Name | Value |
|------|-------|
| `BREAK` | `'\u200b'` |
| `LONGEST` | `12` |
| `_WORD` | `re.compile(f'(<[^>]*>\|&\\w+;\|&#\\d+;)\|[^\\s<>&]{{{LONGEST…` |
| `_AFTER` | `re.compile('(?<=[_\\-./\\\\+@])(?=[^_\\-./\\\\+@])')` |

## Classes

### `BreakingLabel` *(extends `QLabel`)*

A label with lines that also end inside long names, so that it is never wider than its place.

What is copied from it is the text as it was given.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, text='', name='', parent=None)` | Build the label. |
| `setText` | `(self, text)` | Show a text. |
| `text` | `(self)` | The text as it was given. |
| `selectedText` | `(self)` | The part that the user marked, as it was given. |
| `select_all` | `(self)` | Mark the whole text. |
| `copy` | `(self)` | Copy the marked part. |
| `keyPressEvent` | `(self, event)` | Copy with the usual keys. |
| `contextMenuEvent` | `(self, event)` | Offer to copy the marked part, or to mark everything. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `breakable` | `(text)` | Let a line end inside the long words of a text. |
