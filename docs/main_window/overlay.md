# `overlay.py`

Signals of several isotopes and samples on one plot.

---

## Constants

| Name | Value |
|------|-------|
| `TONES` | `{False: (0.28, 0.68), True: (0.42, 0.82)}` |
| `FEW` | `5` |

## Classes

### `Overlay`

A signal among others on a plot.

Attributes:
    sample (str): Name of the sample.
    isotope (Isotope): The isotope.
    color (str): Colour of the line, such as ``"#1f77b4"``.
    name (str): Its name in the legend.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `tone` | `(color, number, total)` | A darker or lighter tone of a colour. |
| `overlays` | `(samples, isotopes)` | Name and colour the signals of some isotopes in some samples. |
| `draw_overlays` | `(plot, window, signals)` | Draw signals on top of each other, with the points of their peaks. |
| `_arrange_legend` | `(plot, signals, drawn)` | Give the legend a line for each sample with its isotopes, or as many columns as it needs. |
