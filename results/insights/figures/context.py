"""What the data offers a figure: its quantities, units and detection limits."""

from __future__ import annotations

from dataclasses import dataclass, field

from results.particle_reader import isotope_values
from utils.unit import units

QUANTITY_NAMES = {"counts": "counts", "mass": "mass (fg)", "d": "size (nm)"}
"""Readable names for the quantities a panel can show."""


@dataclass
class FigureContext:
    """What the data offers the figure.

    Attributes:
        quantities: Quantity prefixes present: ``counts``, ``mass``, ``d``.
        limits: ``(prefix, label)`` to ``{sample: value}``, each isotope's detection limit in every sample from the
            calibration: net LOD in counts, MDL in fg and SDL in nm.
        table: The particles that the figure will draw.
        mass_bias: The exponential-law reference set up in an Isotopic Ratio node, ``{ref_num, ref_den, certified,
            measured}``, when there is one; isotope ratios are then corrected for mass bias.
        clusters: Whether the groups are those of a Clustering node.
        names: Short names for samples and groups whose names are too long.
    """

    quantities: set = field(default_factory=lambda: {"counts"})
    limits: dict = field(default_factory=dict)
    table: object = None
    mass_bias: dict | None = None
    clusters: bool = False
    names: dict = field(default_factory=dict)


def expression_of(prefix: str, label: str) -> str:
    """Expression reading *label* in quantity *prefix*."""
    return label if prefix == "counts" else f"{prefix}:{label}"


LIMIT_NAMES = {"counts": "LOD", "mass": "MDL", "d": "SDL"}
"""What each quantity's detection limit is called in the calibration table."""

KINDS = {"mass": "mass", "d": "diameter"}
"""Unit kind of each quantity prefix that has one."""

LIMIT_SPREAD = 1.10
"""Largest ratio between samples' limits that still reads as one shared value."""


def quantity_name(prefix: str) -> str:
    """Readable name of quantity *prefix*, in the app's chosen units."""
    return units.relabel(QUANTITY_NAMES[prefix])


def limit_line(ctx: FigureContext, prefix: str, label: str) -> dict:
    """Settings that draw the detection limit of *label* in *prefix*, or nothing when it is not known.

    The mean of the samples is drawn when they share it within :data:`LIMIT_SPREAD`, otherwise the highest: above it,
    every sample shows the isotope. The line is in the units chosen in the app, as the particles of the figure are.
    """
    kind, found = KINDS.get(prefix), (ctx.limits.get((prefix, label)) or {}).values()
    values = [units.convert(value, kind) if kind and value is not None else value for value in found]
    if not values:
        return {}
    low, high = min(values), max(values)
    if high <= low * LIMIT_SPREAD:
        return {"dl_value": f"{sum(values) / len(values):.4g}", "dl_label": LIMIT_NAMES[prefix]}
    return {"dl_value": f"{high:.4g}", "dl_label": f"{LIMIT_NAMES[prefix]} (highest sample)"}


def unit_of(ctx: FigureContext) -> str:
    """The one quantity amount panels use: mass when calibrated, counts otherwise."""
    return "mass" if "mass" in ctx.quantities else "counts"


def amount_of(ctx: FigureContext, label: str) -> str:
    """Expression reading *label* in the figure's amount unit."""
    return expression_of(unit_of(ctx), label)


def amount_label(ctx: FigureContext, label: str) -> str:
    """Axis name for *label* in the figure's amount unit, e.g. ``"Pb mass (fg)"``."""
    return f"{label} {quantity_name(unit_of(ctx))}"


def context_from(particles, limits: dict | None = None, table=None, mass_bias: dict | None = None) -> FigureContext:
    """Work out what a figure can show from the particles it will draw.

    Args:
        particles: The particles of the finding's samples.
        limits: ``{label: {"counts" | "mass" | "d": {sample: value}}}``, the calibrated detection limits from
            :func:`results.insights.panel.detection_limits`.
        table: The particle table the figure will draw from (see :func:`results.insights.evidence.table_from`).
        mass_bias: The exponential-law reference from an Isotopic Ratio node, when one is set up.
    """
    keys = {"elements": "counts", "element_mass_fg": "mass", "element_diameter_nm": "d"}
    quantities = {prefix for key, prefix in keys.items() if isotope_values(particles, key, None).labels}
    flat = {(prefix, label): dict(per_sample) for label, by_prefix in (limits or {}).items()
            for prefix, per_sample in (by_prefix or {}).items() if per_sample}
    return FigureContext(quantities or {"counts"}, flat, table, mass_bias)
