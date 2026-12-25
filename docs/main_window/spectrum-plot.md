# `spectrum_plot.py`

The Spectrum view: the resolved spectrum of the open sample at the open isotope.

---

## Constants

| Name | Value |
|------|-------|
| `NO_SPECTRUM` | `'No resolved spectrum for this sample.\n\nIt needs the .r…` |

## Classes

### `SpectrumPlot` *(extends `SpectrumPlotWidget`)*

The peak of the open isotope, its integration window and what interferes with it.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the plot, still empty. |
| `refresh` | `(self)` | Show the open sample, zoomed to the open isotope. |
| `_offer_to_load` | `(self, sample)` | Say where the spectrum of a sample can be read from, with a button to do it. |
| `load` | `(self, sample)` | Read the spectrum of a sample that waits for it, and show it. |
