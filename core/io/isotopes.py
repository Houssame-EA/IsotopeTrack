"""How the isotopes are named in a project file.

The app keeps everything about an isotope by its name, ``"56Fe"``. Up to
version 1.15 it was kept by ``"Fe-55.9349"``, the detected peaks by
``("Fe", 55.934942)`` and the signals by ``55.934942``. Project files keep these
old names, so that an older version can still open them.
"""
from __future__ import annotations

import re
from collections.abc import Mapping

from core.calibration.sensitivity import SENSITIVITY
from core.model.isotope import SAME_MASS, Isotope, isotope_at, isotopes_by_name, isotopes_of
from core.model.signals import renamed

BY_ISOTOPE = ("isotope_method_preferences", "saturation_limit_overrides")
"""Entries of a project that are ``{isotope: value}``."""

BY_SAMPLE = ("sample_parameters", "element_thresholds", "element_limits", "detection_states",
             "element_parameter_hashes", "saturation_sample_limits")
"""Entries of a project that are ``{sample: {isotope: value}}``."""

PEAKS_BY_SAMPLE = ("sample_detected_peaks", "saturation_filtered_peaks")
"""Entries of a project that are ``{sample: {isotope: peaks}}``."""

SESSION_BY_ISOTOPE = ("calibration_results", "sensitivity_overrides",
                      "isotope_method_preferences", "excluded_points")
"""Entries of the sensitivity window's session that are ``{isotope: value}``."""

_OLD_NAME = re.compile(r"([A-Z][a-z]?)-(\d+(?:\.\d+)?)")


def old_name(isotope):
    """The name of an isotope in a project file.

    Args:
        isotope (Isotope): The isotope.

    Returns:
        str: Symbol and mass, such as ``"Fe-55.9349"``.
    """
    return f"{isotope.element}-{isotope.mass:.4f}"


def new_name(old):
    """The name in the app of an isotope read from a project file.

    Args:
        old (str | tuple[str, float]): Such as ``"Fe-55.9349"``, or
            ``("Fe", 55.934942)`` for the detected peaks.

    Returns:
        str: Such as ``"56Fe"``; what is no old name is given back as it is.
    """
    if isinstance(old, tuple):
        element, mass = old
        return Isotope(mass, element).name
    parts = _OLD_NAME.fullmatch(old) if isinstance(old, str) else None
    return Isotope(float(parts[2]), parts[1]).name if parts else old


def saved_name(name, selected=None):
    """The name in a file of an isotope that the app knows by name.

    Args:
        name (str): Such as ``"56Fe"``.
        selected (dict[str, Isotope] | None): The selected isotopes by name;
            their mass is used rather than the one of the periodic table.

    Returns:
        str: Such as ``"Fe-55.9349"``; what is no isotope is given back as it is.
    """
    isotope = _isotope(name, selected)
    return old_name(isotope) if isotope else name


def to_project(project, selection):
    """Give the isotopes of a project their old names, before it is saved.

    Args:
        project (dict): The entries of the project; it is not changed.
        selection (dict[str, list[float]] | None): The selected isotopes,
            masses by element symbol.

    Returns:
        dict: The entries to save. Version 1.15 and older also need
        ``_display_label_to_element`` to show the open isotope.
    """
    selected = isotopes_by_name(selection)

    def pair(name):
        isotope = _isotope(name, selected)
        return (isotope.element, isotope.mass) if isotope else name

    return {**_renamed(project, lambda name: saved_name(name, selected), pair),
            "_display_label_to_element": {
                name: (isotope.element, isotope.mass, old_name(isotope))
                for name, isotope in selected.items()}}


def from_project(project):
    """Give the isotopes of a project their name in the app, after it was read.

    Args:
        project (dict): The entries of the project; it is not changed.

    Returns:
        dict: The same entries, by the names of the app.
    """
    return _renamed(project, new_name, new_name)


def signals_to_project(signals, selection):
    """Give the signals of a sample their old names, before a project is saved.

    Args:
        signals (dict[str, np.ndarray] | None): The signal of each isotope.
        selection (dict[str, list[float]] | None): The selected isotopes,
            masses by element symbol.

    Returns:
        Mapping[float, np.ndarray]: The same signals, by the mass of the isotope.
    """
    selected = isotopes_by_name(selection)
    return renamed(signals or {}, ((name, (selected.get(name) or Isotope.named(name)).mass)
                                   for name in signals or ()))


def signals_from_project(signals, selection):
    """Give the signals of a sample their name in the app, after a project was read.

    An older version may have saved a signal under the mass that was measured,
    one signal for two isotopes of the same mass, or signals of isotopes that
    were taken out.

    Args:
        signals (dict[float, np.ndarray] | None): The signals by mass.
        selection (dict[str, list[float]] | None): The selected isotopes.

    Returns:
        tuple[Mapping[str, np.ndarray], Mapping[str, np.ndarray]]: The signals
        of the selected isotopes, and those of other ones.
    """
    signals = signals or {}
    isotopes = {}
    for isotope in isotopes_of(selection):
        mass = min(signals, key=lambda mass: abs(mass - isotope.mass), default=None)
        if mass is not None and abs(mass - isotope.mass) <= SAME_MASS:
            isotopes.setdefault(mass, []).append(isotope.name)
    return (renamed(signals, ((mass, name) for mass in signals for name in isotopes.get(mass, ()))),
            renamed(signals, ((mass, name) for mass in signals
                              if mass not in isotopes and (name := isotope_at(mass)))))


def session_to_file(session, selection):
    """Give the isotopes of a sensitivity session their old names.

    Args:
        session (dict): The state of the sensitivity window; it is not changed.
        selection (dict[str, list[float]] | None): The selected isotopes.

    Returns:
        dict: The session to save.
    """
    selected = isotopes_by_name(selection)
    return _renamed_session(session, lambda name: saved_name(name, selected))


def session_from_file(session):
    """Give the isotopes of a saved sensitivity session their name in the app.

    Args:
        session (dict): The session as it was saved; it is not changed.

    Returns:
        dict: The state of the sensitivity window.
    """
    return _renamed_session(session, new_name)


def standard_ranges_to_project(ranges, selected=()):
    """Give the time ranges that are left out of the ionic standards their form in a project.

    They belong to the mass method of the Transport Rate window. Version 1.15
    finds those of an isotope under its symbol and its whole mass.

    Args:
        ranges (dict[str, list[dict]]): The ranges of each standard, by its
            path, see :mod:`core.detection.exclusions`.
        selected (Iterable[Isotope]): The chosen isotope; its mass is used
            rather than the one of the periodic table.

    Returns:
        tuple[dict, dict]: As :func:`ranges_by_scope`, with keys such as
        ``(path, "Fe-55.93494")``.
    """
    chosen = {isotope.name: isotope for isotope in selected}
    of_isotope, of_all = ranges_by_scope(ranges)
    return {(path, f"{(isotope := _isotope(name, chosen)).element}-{isotope.mass}"): found
            for (path, name), found in of_isotope.items()}, of_all


def ranges_by_scope(ranges):
    """The time ranges of ionic standards, those of one isotope and those of all.

    Args:
        ranges (dict[str, list[dict]]): The ranges of each standard, by its
            path, see :mod:`core.detection.exclusions`.

    Returns:
        tuple[dict, dict]: The ranges of one isotope, such as
        ``{(path, "56Fe"): [(0.5, 1.0)]}``, and those of all isotopes, such as
        ``{path: [(0.5, 1.0)]}``.
    """
    of_isotope, of_all = {}, {}
    for path, regions in ranges.items():
        for region in regions:
            found = (of_isotope.setdefault((path, region["element_key"]), []) if region["scope"] == "element"
                     else of_all.setdefault(path, []))
            found.append(tuple(region["bounds"]))
    return of_isotope, of_all


def standard_ranges_from_project(of_isotope, of_all):
    """Read what :func:`standard_ranges_to_project` or :func:`ranges_by_scope` made, also in version 1.15.

    Args:
        of_isotope (dict | None): The ranges of one isotope.
        of_all (dict | None): The ranges of all isotopes.

    Returns:
        dict[str, list[dict]]: The ranges of each standard, by its path.
    """
    ranges = {}
    for (path, old), found in (of_isotope or {}).items():
        ranges.setdefault(path, []).extend(
            {"bounds": tuple(bounds), "scope": "element", "element_key": new_name(old)} for bounds in found)
    for path, found in (of_all or {}).items():
        ranges.setdefault(path, []).extend(
            {"bounds": tuple(bounds), "scope": "sample", "element_key": None} for bounds in found)
    return ranges


def _isotope(name, selected=None):
    """The isotope with a name, the selected ones first; None for what is no isotope."""
    try:
        return (selected or {}).get(name) or Isotope.named(name)
    except (TypeError, ValueError):
        return None


def _with_names(values, rename):
    """*values* with each of its keys renamed; what is no dictionary stays as it is."""
    if not isinstance(values, Mapping):
        return values
    return {rename(name): value for name, value in values.items()}


def _renamed(project, text, pair):
    """The entries of a project with their isotopes renamed.

    Args:
        project (dict): The entries.
        text (callable): Gives the new name of an isotope.
        pair (callable): The same, for the detected peaks.

    Returns:
        dict: A new dictionary; the values under each isotope are the same objects.
    """
    renamed = dict(project)
    for entry in BY_ISOTOPE:
        if entry in project:
            renamed[entry] = _with_names(project[entry], text)
    for entries, rename in ((BY_SAMPLE, text), (PEAKS_BY_SAMPLE, pair)):
        for entry in entries:
            if entry in project:
                renamed[entry] = {sample: _with_names(values, rename)
                                  for sample, values in (project[entry] or {}).items()}
    calibration = project.get("calibration_results")
    if calibration:
        renamed["calibration_results"] = {
            method: _with_names(found, text) if method == SENSITIVITY else found
            for method, found in calibration.items()}
    if project.get("_exclusion_regions_by_sample"):
        renamed["_exclusion_regions_by_sample"] = {
            sample: [{**region, "element_key": text(region["element_key"])}
                     if region.get("element_key") else region for region in regions]
            for sample, regions in project["_exclusion_regions_by_sample"].items()}
    if project.get("ionic_session"):
        renamed["ionic_session"] = _renamed_session(project["ionic_session"], text)
    return renamed


def _renamed_session(session, text):
    """The state of the sensitivity window with its isotopes renamed.

    Args:
        session (dict): The state.
        text (callable): Gives the new name of an isotope.

    Returns:
        dict: A new dictionary; the values under each isotope are the same objects.
    """
    renamed = dict(session)
    for entry in SESSION_BY_ISOTOPE:
        if entry in session:
            renamed[entry] = _with_names(session[entry], text)
    if session.get("time_exclusions_element"):
        renamed["time_exclusions_element"] = {
            (folder, text(name)): regions
            for (folder, name), regions in session["time_exclusions_element"].items()}
    table = session.get("table_data")
    if table and table.get("header_internal_data"):
        renamed["table_data"] = {**table, "header_internal_data": {
            column: text(name) for column, name in table["header_internal_data"].items()}}
    return renamed
