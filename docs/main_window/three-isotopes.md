# `three_isotopes.py`

The window that calculates limits of the detector from a light, a middle and a heavy isotope.

---

## Constants

| Name | Value |
|------|-------|
| `FONT` | `'Times New Roman'` |
| `RANGES` | `{LIGHT: 'Light, up to 60 u', MIDDLE: 'Middle, 60 to 140 u…` |
| `ABOUT` | `'Dev new, still in development. Particles above the limit…` |

## Classes

### `_Tile` *(extends `QFrame`)*

The isotope that stands for a part of the mass range.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, part, found, changed)` |  |
| `isotope` | `(self)` | str \| None: The chosen one. |
| `_tell` | `(self)` |  |

### `ThreeIsotopesWindow` *(extends `PageWindow`)*

Three isotopes, the limits that follow from them, and the history of the detector.

Nothing is used before it is accepted.

Args:
    window (MainWindow): The window; its open sample is shown.
    history (LimitHistory | None): Another history than that of the user.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window, history=None)` |  |
| `_build_tiles` | `(self)` |  |
| `_build_limits` | `(self)` |  |
| `_build_history` | `(self)` |  |
| `_chosen` | `(self)` |  |
| `_show_limits` | `(self)` |  |
| `_draw` | `(self, found)` |  |
| `_show_history` | `(self)` |  |
| `_forget` | `(self)` |  |
| `accept` | `(self)` | Keep the limits for the filter, and add the samples of the window to the history. |
| `_like` | `(self, sample, elements)` | The isotopes of another sample: the same elements where it shows them, or else its best ones. |
| `apply_theme` | `(self, *_)` | Use the colours of the current theme. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_superscript` | `(name)` |  |
| `choices_of` | `(day)` | What a day shows for each part of the mass range, as a text. |
