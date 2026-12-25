# `results_canvas.py`

The results canvas of a main window, and what changed since it read the results.

---

## Classes

### `ResultsCanvas`

Opens the canvas, and keeps it up to date.

The canvas is kept once it was opened. It only reads the results again when
the user opens it after they changed, and then only for the samples that
changed. The Results button stands out until then.

Attributes:
    dialog (CanvasResultsDialog | None): The canvas, None until it is opened.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Start without a canvas. |
| `is_outdated` | `(self)` | bool: Results changed since the canvas read them. |
| `mark` | `(self, samples=None)` | Remember that results changed, and let the Results button stand out. |
| `take_changed` | `(self)` | What the canvas has to read again. It is up to date after that. |
| `show` | `(self)` | Open the canvas with the results as they are now. |
| `close` | `(self)` | Close the canvas for good, with its window. |
