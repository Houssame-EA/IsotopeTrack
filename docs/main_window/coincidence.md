# `coincidence.py`

The choice of how peaks become particles, above the detection settings.

It is one choice for the project, like the sigma beside it. A change makes the
particles of all samples again from their peaks, see :mod:`app.coincidence`;
nothing is detected again.

---

## Constants

| Name | Value |
|------|-------|
| `WAIT_MS` | `700` |
| `METHOD_TIP` | `'Which peaks of different isotopes belong to one particle…` |
| `PERCENTAGE_TIP` | `'Two peaks are one particle when they share at least this…` |
| `NOTHING_TIP` | `'No two elements come together more often than by chance,…` |

## Classes

### `CoincidenceChoice` *(extends `QWidget`)*

Label, method, its percentage or what it learned, and the explanation.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the choice. |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
| `refresh` | `(self)` | Show the method of the project, and what it learned for the open sample. |
| `_what_was_learned` | `(window)` | The allowed distance for the open sample, and how it was found. |
| `_explain` | `(self)` |  |
| `_use` | `(self)` | Use what is chosen, and make the particles of all samples again. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_together` | `(names)` | Isotope names as one text. |
