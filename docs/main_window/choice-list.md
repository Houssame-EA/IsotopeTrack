# `choice_list.py`

A list to choose several things from, each with its colour.

---

## Constants

| Name | Value |
|------|-------|
| `COLOR` | `Qt.ItemDataRole.UserRole` |
| `PLAIN_DIGITS` | `str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')` |

## Classes

### `_Rows` *(extends `QStyledItemDelegate`)*

Draws an entry: a checkbox, the name and its colour, and says when it is clicked.

| Method | Signature | Description |
|--------|-----------|-------------|
| `sizeHint` | `(self, option, index)` | Every row has the same height. |
| `_parts` | `(rect)` | Where the checkbox, the name and the colour are in a row. |
| `paint` | `(self, painter, option, index)` | Draw a row in the colours of the theme. |
| `editorEvent` | `(self, event, model, option, index)` | Choose an entry with a click or the space bar, or ask for another colour. |

### `ChoiceList` *(extends `QFrame`)*

A card with a list in which several entries can be chosen.

It has a search field, buttons to choose all or none of what is shown, and
says how many are chosen. A click on the colour of an entry changes it.

Attributes:
    changed (Signal): Other entries are chosen, or a colour was changed.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title, search, parent=None, colored=True)` | Build the list, still empty. |
| `fill` | `(self, entries)` | List entries instead of those that are there. |
| `showEvent` | `(self, event)` | Start with the first chosen entry in sight. |
| `_items` | `(self)` |  |
| `chosen` | `(self)` | The entries that are chosen, in their order. |
| `colors` | `(self)` | The colour of every entry, chosen or not. |
| `choose` | `(self, names)` | Choose these entries and no others. |
| `choose_shown` | `(self, on)` | Choose everything that the search leaves in the list, or nothing of it. |
| `_set` | `(self, wanted)` |  |
| `use_colors` | `(self, used)` | Show whether the colours of this list are those of the plot. |
| `_show_matches` | `(self)` | Leave only the entries in the list that contain the typed text. |
| `_tell` | `(self, *_)` |  |
| `_ask_color` | `(self, index)` | Let the user choose another colour for an entry. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `choice_qss` | `(p)` | Style of the cards, for the window that they are in. |
| `_is_chosen` | `(index)` | Whether the entry of a row is chosen. Qt gives the state as a number here. |
