# `panel/toggle.py`

The panel in the window of the canvas, and the button that opens it.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `add_insights_panel` | `(canvas_dialog, splitter: QSplitter) → InsightsPanel` | Append a :class:`~results.insights.panel.main.InsightsPanel` as the rightmost pane of *splitter*. |
| `insights_button` | `(canvas_dialog, splitter: QSplitter) → QPushButton` | Create the header button that shows and hides the insights panel. |
