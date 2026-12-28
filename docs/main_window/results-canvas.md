# `results_canvas.py`

The results canvas of a main window, and how it is kept up to date.

---

## Constants

| Name | Value |
|------|-------|
| `EVERY_MS` | `60` |

## Classes

### `ResultsCanvas`

Opens the canvas, and keeps it up to date.

The canvas is kept once it was opened. After everything that changes the
results it reads them again by itself, and only for the samples that
changed, so that nothing is left to do when the user opens it. A Batch
Windows node on it also follows the results of the other windows.

Attributes:
    dialog (CanvasResultsDialog | None): The canvas, None until it is opened.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Start without a canvas. |
| `is_outdated` | `(self)` | bool: Results changed since the canvas read them, here or in a window of its Batch Windows nodes. |
| `mark` | `(self, samples=None)` | Remember that results changed. An open canvas follows as soon as the app is free. |
| `batched_windows` | `(self)` | list[MainWindow]: The other open windows whose samples the Batch Windows nodes of the canvas take. |
| `_when_free` | `(self)` | Bring the canvas up to date, after what the app is doing now. |
| `_follow` | `(self)` |  |
| `take_changed` | `(self)` | What the canvas has to read again. It is up to date after that. |
| `work_out` | `(self, progress=lambda percent: None)` | Work out the amounts and the mean signals of all samples, as a canvas shows them. |
| `update` | `(self, progress=lambda percent: None)` | Work out what the canvas shows, and let it read what changed. |
| `show` | `(self)` | Open the canvas with the results as they are now. |
| `close` | `(self)` | Close the canvas for good, with its window. |
