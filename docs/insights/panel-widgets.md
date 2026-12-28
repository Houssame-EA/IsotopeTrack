# `panel/widgets.py`

The small parts of the panel that are drawn: isotope tiles, the round arrow, the dots of the strength.

---

## Classes

### `IsotopeTile` *(extends `QWidget`)*

A small periodic-table tile: mass number above the element symbol, in the colour of its kind.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, label: str, parent=None)` | Create a tile for an isotope label such as ``"56Fe"``. |
| `paintEvent` | `(self, event)` | Draw the tile, a tint on the background of the card. |

### `_LitButton` *(extends `QAbstractButton`)*

A button that is drawn again when the mouse comes or goes.

| Method | Signature | Description |
|--------|-----------|-------------|
| `enterEvent` | `(self, event)` | Light up under the mouse. |
| `leaveEvent` | `(self, event)` | Back to the quiet colour. |

### `DetailsButton` *(extends `_LitButton`)*

The word "Details" with an arrow, which opens and folds the details of a card.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Create the button, folded. |
| `_font` | `(self)` |  |
| `sizeHint` | `(self)` | Room for the word and the arrow. |
| `paintEvent` | `(self, event)` | Draw the word in the colour of a link. |

### `SectionHeading` *(extends `_LitButton`)*

The heading of a part of the list, with the number of findings; a click folds the part.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, title: str, count: int, warns: bool, folded: bool, parent=None)` | Create the heading. |
| `sizeHint` | `(self)` | As wide as the list. |
| `paintEvent` | `(self, event)` | Draw the arrow, the title and the number. |

### `RefreshButton` *(extends `QPushButton`)*

Square button drawing its own circular arrow.

The arrow is painted rather than typed as a glyph, because the "↻"
character is missing from some system fonts and then shows as a
placeholder.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Create the button without text; the arrow is drawn in :meth:`paintEvent`. |
| `paintEvent` | `(self, event)` | Draw the frame from the style sheet, then the arrow in the theme colour. |

### `Strength` *(extends `QWidget`)*

How strong a finding is: three dots and a word.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, confidence: float, parent=None)` | Create the dots. |
| `paintEvent` | `(self, event)` | Draw the filled dots in the accent colour of the theme. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `draw_chevron` | `(painter, x: float, y: float, color: str, opened: bool, size: float=3.` | Draw a small arrow: down for what is open, to the right for what is folded. |
| `exclusive_group` | `(menu)` | The exclusive action group of *menu*, made once and reused on every refill. |
| `discard` | `(widget: QWidget)` | Take a widget off the screen now and delete it once Qt is idle. |
| `log_click` | `(description: str, context: dict \| None=None)` | Record a click in Insights in the user-action log. |
