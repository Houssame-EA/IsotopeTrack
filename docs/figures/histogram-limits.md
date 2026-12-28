# `histogram/limits.py`

The detection limits that the Histogram figure shows, and the range of its x axis.

The limits are the ones that the app stores and reports for each sample and
isotope (see ``results.figure_builder.core.limits``): the net counts limit
``LOD_MDL`` from peak detection, the MDL in mass from the ionic calibration and
the SDL in size. Moles are the MDL divided by the element's atomic mass, as the
particle moles are. Values are in the units that the figure shows.

When several samples share one plot, the highest limit is used.

---

## Constants

| Name | Value |
|------|-------|
| `LIMITS` | `{'Counts': 'counts', 'Element Mass (fg)': 'mass', 'Elemen…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `has_limits` | `(kind)` | Whether isotopes have a detection limit for this kind of data. |
| `member_samples` | `(input_data)` | The measured samples behind each sample of a figure. |
| `_limits_by_isotope` | `(window, samples, isotopes, kind)` | The stored limits of a kind in the unit of the figure: isotope → sample → limit. |
| `_moles` | `(window, found, isotopes)` | The limits in moles, from those in mass and the atomic mass of the element. |
| `detection_limits` | `(input_data, kind)` | The detection limits of the isotopes in each sample of a figure. |
| `highest_limits` | `(limits)` | The highest limit of each isotope in any sample. |
| `typed_limits` | `(config)` | The limits that the user typed for the kind of data that a figure shows, in its unit. |
| `unit_of` | `(kind)` | The unit behind a limit, such as ``"fg"``, or ``"cts"`` for counts. |
| `x_range` | `(values, limits, log)` | From where to where the x axis goes: over all values and limits, with a small margin. |
