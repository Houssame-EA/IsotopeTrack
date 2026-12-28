"""The detection limits that the Histogram figure shows, and the range of its x axis.

The limits are the ones that the app stores and reports for each sample and
isotope (see ``results.figure_builder.core.limits``): the net counts limit
``LOD_MDL`` from peak detection, the MDL in mass from the ionic calibration and
the SDL in size. Moles are the MDL divided by the element's atomic mass, as the
particle moles are. Values are in the units that the figure shows.

When several samples share one plot, the highest limit is used.
"""

import numpy as np

from results.figure_builder.core.limits import detection_limits as stored_limits
from results.figure_builder.core.limits import isotopes_named
from results.particle_reader import isotope_labels
from utils.unit import units

LIMITS = {
    "Counts": "counts",
    "Element Mass (fg)": "mass",
    "Element Moles (fmol)": "moles",
    "Element Diameter (nm)": "d",
}
"""The kinds of data that have a detection limit, and the names of the stored limits."""

BELOW, ABOVE = 0.8, 1.25
"""How much further than the values a logarithmic axis goes."""


def has_limits(kind):
    """Whether isotopes have a detection limit for this kind of data."""
    return kind in LIMITS


def member_samples(input_data):
    """The measured samples behind each sample of a figure.

    Args:
        input_data (dict | None): The particles that reach the figure.

    Returns:
        dict: Name of a sample → the names of the measured ones. Replicates
        that are added up are one sample of several measured ones.
    """
    input_data = input_data or {}
    if input_data.get("type") == "multiple_sample_data":
        return {name: [name] for name in input_data.get("sample_names") or []}
    name = input_data.get("sample_name")
    if not name:
        return {}
    replicates = input_data.get("replicate_samples") if input_data.get("sum_replicates") else None
    return {name: list(replicates or [name])}


def _limits_by_isotope(window, samples, isotopes, kind):
    """The stored limits of a kind in the unit of the figure: isotope → sample → limit."""
    found = stored_limits(window, samples, isotopes)
    if kind == "moles":
        return _moles(window, found, isotopes)
    convert = {"mass": "mass", "d": "diameter"}.get(kind)
    limits = {isotope: mine[kind] for isotope, mine in found.items() if mine.get(kind)}
    if convert is None:
        return limits
    return {isotope: {sample: units.convert(limit, convert) for sample, limit in mine.items()}
            for isotope, mine in limits.items()}


def _moles(window, found, isotopes):
    """The limits in moles, from those in mass and the atomic mass of the element."""
    known, table = isotopes_named(window, isotopes), getattr(window, "periodic_table_info", None)
    limits = {}
    for name, mine in found.items():
        isotope = known.get(name)
        if isotope is None or "mass" not in mine:
            continue
        atomic = table.get_mass_by_element(isotope.element) if table is not None else None
        limits[name] = {sample: units.convert(limit / (atomic or isotope.mass), "moles")
                        for sample, limit in mine["mass"].items()}
    return limits


def detection_limits(input_data, kind):
    """The detection limits of the isotopes in each sample of a figure.

    Args:
        input_data (dict | None): The particles that reach the figure.
        kind (str): The kind of data that it shows.

    Returns:
        dict: Name of a sample → isotope → its limit; the highest one when the
        sample is several measured ones.
    """
    window = (input_data or {}).get("parent_window")
    if window is None or not has_limits(kind):
        return {}
    members = member_samples(input_data)
    samples = sorted({measured for mine in members.values() for measured in mine})
    isotopes = sorted(isotope_labels(input_data.get("particle_data") or ()))
    if not samples or not isotopes:
        return {}
    known = _limits_by_isotope(window, samples, isotopes, LIMITS[kind])
    found = {}
    for sample, measured in members.items():
        for isotope, mine in known.items():
            values = [mine[name] for name in measured if mine.get(name) and np.isfinite(mine[name]) and mine[name] > 0]
            if values:
                found.setdefault(sample, {})[isotope] = float(max(values))
    return found


def highest_limits(limits):
    """The highest limit of each isotope in any sample.

    Args:
        limits (dict): Name of a sample → isotope → its limit.
    """
    found = {}
    for mine in limits.values():
        for isotope, limit in mine.items():
            found[isotope] = max(limit, found.get(isotope, 0.0))
    return found


def typed_limits(config):
    """The limits that the user typed for the kind of data that a figure shows, in its unit.

    Args:
        config (dict): The settings of the figure.

    Returns:
        dict: Isotope → its limit.
    """
    kind = config.get("data_type_display", "Counts")
    typed = (config.get("det_limit_overrides") or {}).get(kind) or {}
    return {isotope: float(units.setting_for(float(limit), kind))
            for isotope, limit in typed.items() if limit and float(limit) > 0}


def unit_of(kind):
    """The unit behind a limit, such as ``"fg"``, or ``"cts"`` for counts."""
    if kind == "Counts":
        return "cts"
    text = units.relabel(kind)
    return text[text.rindex("(") + 1:-1] if "(" in text and text.endswith(")") else ""


def x_range(values, limits, log):
    """From where to where the x axis goes: over all values and limits, with a small margin.

    Args:
        values (numpy.ndarray): The values above 0.
        limits (Iterable[float]): The detection limits that are shown.
        log (bool): Whether the axis is logarithmic; else it begins at 0.

    Returns:
        tuple[float, float] | None: Its ends, or None without any value.
    """
    values = values[np.isfinite(values) & (values > 0)]
    if not len(values):
        return None
    shown = [limit for limit in limits if np.isfinite(limit) and limit > 0]
    low, high = min([values.min(), *shown]), max([values.max(), *shown])
    return (float(low * BELOW), float(high * ABOVE)) if log else (0.0, float(high * 1.05))
