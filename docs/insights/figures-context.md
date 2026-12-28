# `figures/context.py`

What the data offers a figure: its quantities, units and detection limits.

---

## Constants

| Name | Value |
|------|-------|
| `QUANTITY_NAMES` | `{'counts': 'counts', 'mass': 'mass (fg)', 'd': 'size (nm)'}` |
| `DENSE_PARTICLES` | `1500` |
| `LIMIT_NAMES` | `{'counts': 'LOD', 'mass': 'MDL', 'd': 'SDL'}` |
| `LIMIT_UNITS` | `{'counts': 'net counts', 'mass': 'fg', 'd': 'nm'}` |
| `KINDS` | `{'mass': 'mass', 'd': 'diameter'}` |
| `LIMIT_SPREAD` | `1.1` |

## Classes

### `FigureContext`

What the data offers the figure.

Attributes:
    quantities: Quantity prefixes present: ``counts``, ``mass``, ``d``.
    limits: ``(prefix, label)`` to ``{sample: value}``, each element's
        detection limit per sample from the calibration: net LOD in
        counts, MDL in fg and SDL in nm.
    smallest: ``(prefix, label)`` to the smallest detected value, used
        only where no calibrated limit is available.
    multi_sample: Whether the figure covers more than one sample.
    groups: How many samples or replicate groups the figure compares.
    used: ``(prefix, label)`` pairs whose limit a panel drew, filled while
        the story is built so the legend can quote their values.
    main: The element detected in most of the figure's particles.
    present: Isotopes detected in enough particles to plot.
    table: The particle table the figure will draw from, when known;
        the legend's measured numbers and checks need it.
    mass_bias: The exponential-law reference set up in an Isotopic Ratio
        node, ``{ref_num, ref_den, certified, measured}``, when there is
        one; isotope ratios are then corrected for mass bias.
    checks: The checks run while the story is built, closing the legend.
    clusters: Whether the groups are the clusters of a Clustering node.
    by_sample: For clusters, whether each is split by the sample it came from.
    focus: For clusters, the clusters where the finding holds.
    names: Short names for samples and groups whose names are too long.
    focus_all: For clusters, every cluster compared, filled while the
        figure is laid out.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `expression_of` | `(prefix: str, label: str) → str` | Expression reading *label* in quantity *prefix*. |
| `quantity_name` | `(prefix: str) → str` | Readable name of quantity *prefix*, in the app's chosen units. |
| `_shown` | `(prefix: str, value)` | *value* of quantity *prefix*, measured in the base unit, in the app's chosen unit. |
| `limit_line` | `(ctx: FigureContext, prefix: str, label: str) → dict` | Detection-limit line settings for a panel showing *label* in *prefix*. |
| `limits_sentence` | `(ctx: FigureContext) → str` | Legend sentence quoting the detection limits drawn in the figure. |
| `_fmt` | `(value: float) → str` | Short number for a legend. |
| `unit_of` | `(ctx: FigureContext) → str` | The one quantity amount panels use: mass when calibrated, counts otherwise. |
| `amount_of` | `(ctx: FigureContext, label: str) → str` | Expression reading *label* in the figure's amount unit. |
| `amount_label` | `(ctx: FigureContext, label: str) → str` | Axis name for *label* in the figure's amount unit, e.g. ``"Pb mass (fg)"``. |
| `limit_value` | `(ctx: FigureContext, prefix: str, label: str) → float \| None` | The detection-limit value a panel draws for *label*, or ``None``. |
| `count_text` | `(value: float) → str` | A number of particles as it is read: ``1,440`` or ``28.7``, never ``1.44e+03``. |
| `context_from` | `(particles, labels, limits: dict \| None=None, multi_sample: bool=False` | Work out what a figure can show from the particles it will draw. |
