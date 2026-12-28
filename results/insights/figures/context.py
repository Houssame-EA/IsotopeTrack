"""What the data offers a figure: its quantities, units and detection limits."""

from __future__ import annotations

from dataclasses import dataclass, field

from results.detected import detected
from results.insights import evidence as ev
from results.particle_reader import isotope_values

QUANTITY_NAMES = {"counts": "counts", "mass": "mass (fg)", "d": "size (nm)"}
"""Readable names for the quantities a panel can show."""

DENSE_PARTICLES = 1500
"""Particles per group from which a density map of counts per cell is worth drawing."""


@dataclass
class FigureContext:
    """What the data offers the figure.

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
    """

    quantities: set = field(default_factory=lambda: {"counts"})
    limits: dict = field(default_factory=dict)
    smallest: dict = field(default_factory=dict)
    multi_sample: bool = False
    groups: int = 1
    used: set = field(default_factory=set)
    main: str = ""
    present: set = field(default_factory=set)
    table: object = None
    mass_bias: dict | None = None
    checks: ev.Checks = field(default_factory=ev.Checks)
    clusters: bool = False
    by_sample: bool = False
    focus: list = field(default_factory=list)
    focus_all: list = field(default_factory=list)
    names: dict = field(default_factory=dict)


def expression_of(prefix: str, label: str) -> str:
    """Expression reading *label* in quantity *prefix*."""
    return label if prefix == "counts" else f"{prefix}:{label}"


LIMIT_NAMES = {"counts": "LOD", "mass": "MDL", "d": "SDL"}
"""What each quantity's detection limit is called in the calibration table."""

LIMIT_UNITS = {"counts": "net counts", "mass": "fg", "d": "nm"}

KINDS = {"mass": "mass", "d": "diameter"}
"""Unit kind of each quantity prefix that has one."""


def quantity_name(prefix: str) -> str:
    """Readable name of quantity *prefix*, in the app's chosen units."""
    from utils.unit import units
    return units.relabel(QUANTITY_NAMES[prefix])


def _shown(prefix: str, value):
    """*value* of quantity *prefix*, measured in the base unit, in the app's chosen unit.

    Figures made from a card draw the canvas's particles, which arrive in the
    chosen units, so their limit lines must be in those units too.
    """
    from utils.unit import units
    kind = KINDS.get(prefix)
    return units.convert(value, kind) if kind and value is not None else value


LIMIT_SPREAD = 1.10
"""Largest ratio between samples' limits that still reads as one shared value."""


def limit_line(ctx: FigureContext, prefix: str, label: str) -> dict:
    """Detection-limit line settings for a panel showing *label* in *prefix*.

    The line sits at the element's calibrated limit. When the samples in the
    figure share it within :data:`LIMIT_SPREAD` the mean is drawn; otherwise
    the highest, the level above which every sample detects the element.
    Without a calibrated limit, mass and size axes fall back to the
    smallest particle detected.
    """
    values = [_shown(prefix, v) for v in (ctx.limits.get((prefix, label)) or {}).values()]
    if values:
        ctx.used.add((prefix, label))
        lo, hi = min(values), max(values)
        name = LIMIT_NAMES.get(prefix, "Detection limit")
        if hi <= lo * LIMIT_SPREAD:
            return {"dl_value": f"{sum(values) / len(values):.4g}", "dl_label": name}
        return {"dl_value": f"{hi:.4g}", "dl_label": f"{name} (highest sample)"}
    value = _shown(prefix, ctx.smallest.get((prefix, label)))
    if value:
        ctx.used.add((prefix, label))
        return {"dl_value": f"{value:.4g}", "dl_label": "Smallest detected"}
    return {}


def limits_sentence(ctx: FigureContext) -> str:
    """Legend sentence quoting the detection limits drawn in the figure.

    Each element's limits are listed per quantity, as one value when the
    samples share it and as a range across samples otherwise.
    """
    by_label: dict[str, list[str]] = {}
    fallback = False
    for prefix in ("counts", "mass", "d"):
        for p, label in sorted(ctx.used):
            if p != prefix:
                continue
            values = [_shown(prefix, v) for v in (ctx.limits.get((prefix, label)) or {}).values()]
            if not values:
                fallback = True
                continue
            lo, hi = min(values), max(values)
            from utils.unit import units
            unit = units.relabel(LIMIT_UNITS[prefix])
            amount = (f"{_fmt(sum(values) / len(values))} {unit}" if hi <= lo * LIMIT_SPREAD
                      else f"{_fmt(lo)}–{_fmt(hi)} {unit} across samples, line at the highest")
            by_label.setdefault(label, []).append(f"{LIMIT_NAMES[prefix]} {amount}")
    parts = []
    if by_label:
        listed = "; ".join(f"{label}: {'; '.join(items)}" for label, items in by_label.items())
        parts.append("Dashed lines mark each element's detection limit from the calibration "
                     f"({listed}). LOD is the net-count limit from peak detection, MDL that "
                     "limit converted to mass with the calibration sensitivity and transport "
                     "rate, and SDL the matching diameter of a sphere of the pure element.")
    if fallback:
        parts.append("Where no calibrated limit was available, the dashed line marks the "
                     "smallest particle detected instead.")
    return " ".join(parts)


def _fmt(value: float) -> str:
    """Short number for a legend."""
    return f"{value:.3g}"


def unit_of(ctx: FigureContext) -> str:
    """The one quantity amount panels use: mass when calibrated, counts otherwise."""
    return "mass" if "mass" in ctx.quantities else "counts"


def amount_of(ctx: FigureContext, label: str) -> str:
    """Expression reading *label* in the figure's amount unit."""
    return expression_of(unit_of(ctx), label)


def amount_label(ctx: FigureContext, label: str) -> str:
    """Axis name for *label* in the figure's amount unit, e.g. ``"Pb mass (fg)"``."""
    return f"{label} {quantity_name(unit_of(ctx))}"


def limit_value(ctx: FigureContext, prefix: str, label: str) -> float | None:
    """The detection-limit value a panel draws for *label*, or ``None``."""
    found = limit_line(FigureContext(limits=ctx.limits, smallest=ctx.smallest), prefix, label)
    try:
        return float(found["dl_value"]) if found else None
    except (KeyError, ValueError):
        return None


def count_text(value: float) -> str:
    """A number of particles as it is read: ``1,440`` or ``28.7``, never ``1.44e+03``."""
    return f"{value:,.0f}" if value >= 100 else f"{value:.3g}"


def context_from(particles, labels, limits: dict | None = None,
                 multi_sample: bool = False, groups: int | None = None, table=None,
                 mass_bias: dict | None = None) -> FigureContext:
    """Work out what a figure can show from the particles it will draw.

    Args:
        particles: The particles of the finding's samples.
        labels: The isotopes the finding is about.
        limits: ``{label: {"counts" | "mass" | "d": {sample: value}}}``, the
            calibrated detection limits from
            :func:`results.insights.panel.detection_limits`.
        multi_sample: Whether more than one sample is involved.
        groups: How many samples or replicate groups are compared; defaults
            to two when *multi_sample* is set and one otherwise.
        table: The particle table the figure will draw from (see
            :func:`results.insights.evidence.table_from`); the legend's
            measured numbers and checks are left out without it.
        mass_bias: The exponential-law reference from an Isotopic Ratio node,
            when one is set up.

    Returns:
        The :class:`FigureContext`.
    """
    keys = {"elements": "counts", "element_mass_fg": "mass", "element_diameter_nm": "d",
            "element_moles_fmol": "moles"}
    quantities = set()
    smallest: dict = {}
    wanted = set(labels or ())
    for key, prefix in keys.items():
        values = isotope_values(particles, key, None)
        if values.labels:
            quantities.add(prefix)
        for label in wanted.intersection(values.labels):
            found = values.held(label)
            found = found[found > 0]
            if len(found):
                smallest[(prefix, label)] = float(found.min())
    seen_count = detected(particles, "elements").particles_per_isotope()
    main = max(seen_count, key=seen_count.get) if seen_count else ""
    present = {label for label, n in seen_count.items() if n >= 10}
    flat = {(prefix, label): dict(per_sample)
            for label, by_prefix in (limits or {}).items()
            for prefix, per_sample in (by_prefix or {}).items() if per_sample}
    if groups is None:
        groups = 2 if multi_sample else 1
    return FigureContext(quantities or {"counts"}, flat, smallest, multi_sample, groups, main=main,
                         present=present, table=table, mass_bias=mass_bias)
