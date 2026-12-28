# `histograms.py`

Histograms of the pyqtgraph figures: bars, their numbers and a curve over them.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `add_bars` | `(plot, values, edges, config, color, key=None, factor=1.0, gap=0.0, bo` | Draw how many values there are in each bin. |
| `on_count_axis` | `(heights, config)` | Where numbers of particles stand on the y axis, which can be logarithmic. |
| `can_have_curve` | `(values)` | Why some values cannot have a curve, or an empty text when they can. |
| `add_curve` | `(plot, values, edges, config, factor=1.0, points=300, color=None)` | Draw a curve over a histogram, as high as the histogram is. |
