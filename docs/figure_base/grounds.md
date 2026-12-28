# `grounds.py`

What lies behind the texts of a figure, and which colours can be read on it.

---

## Constants

| Name | Value |
|------|-------|
| `READABLE` | `3.0` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `ground_of` | `(config)` | The colour behind a figure. |
| `behind_text` | `(config, opacity)` | The colour of a box behind a text: that of the figure, through which the data can still be seen. |
| `ink_on` | `(config, usual)` | A colour for lines and small texts, which is the usual one unless it cannot be seen on the background. |
| `readable_on` | `(window, background)` | Draw a figure again for the time that it is saved, when its texts cannot be read on the new background. |
