"""What the Ternary shows, worked out from the particles.

Every particle has a place in a triangle, by the shares of three isotopes in
their sum. They always stand in the same order, that of ``ISOTOPES``.
"""

from dataclasses import astuple, dataclass

import numpy as np

from results.detected import detected
from results.figures.base.defaults import EXPORT, FONT
from results.figures.base.particles import by_sample, is_multi
from results.particle_reader import isotope_values, particle_totals, sum_per_particle

SUBPLOTS, COMBINED, OVERLAID = "Individual Subplots", "Combined Plot", "Overlaid Samples"
DISPLAY_MODES = (SUBPLOTS, COMBINED, OVERLAID)

DOTS, DENSITY = "Scatter Plot", "Density Plot (Tribin)"
PLOT_TYPES = (DOTS, DENSITY)

ISOTOPES = ("element_a", "element_b", "element_c")
"""Settings: the isotopes at the left, the right and the upper corner of the triangle."""

BASES = {
    "Counts (%)": "elements",
    "Element Mass (%)": "element_mass_fg",
    "Particle Mass (%)": "particle_mass_fg",
    "Element Moles (%)": "element_moles_fmol",
    "Particle Moles (%)": "particle_moles_fmol",
}
"""What the shares are made of, with the field of the particles that holds it."""

ANY, ALL, ONLY = "any_one", "partial", "exact"
FILTERS = {
    ANY: "Show particles with at least 1 selected element",
    ALL: "Show selected elements present (partial match)",
    ONLY: "Show selected elements only (exact match)",
}
"""Which particles are shown."""

NUMBER, OF_PARTICLE, OF_ISOTOPE = "density", "particle_quantity", "isotope_measurement"
"""What the colours stand for: the number of particles, something of the whole particle, or of one isotope in it."""

TOTALS = {
    "total_counts": "Total Counts",
    "total_element_mass_fg": "Total Isotope Mass (fg)",
    "total_element_moles_fmol": "Total Isotope Moles (fmol)",
    "total_particle_mass_fg": "Total Particle Mass (fg)",
    "total_particle_moles_fmol": "Total Particle Moles (fmol)",
}
"""The quantities of a whole particle that a colour can stand for."""

AMOUNTS = {
    "counts": "Counts",
    "element_mass_fg": "Isotope Mass (fg)",
    "element_moles_fmol": "Isotope Moles (fmol)",
    "particle_mass_fg": "Particle Mass (fg)",
    "particle_moles_fmol": "Particle Moles (fmol)",
}
"""The quantities of one isotope that a colour can stand for."""

WHOLE = (0.0, 0.0, 0.0)
"""The least share of each isotope when the whole triangle is shown."""

DEFAULT_CONFIG = {
    "custom_title": "Ternary Plot",
    **dict.fromkeys(ISOTOPES, ""),
    "color_element": "",
    "tribin_color_mode": NUMBER,
    "tribin_color_isotope": "",
    "tribin_color_data_type": "counts",
    "color_source": OF_PARTICLE,
    "color_particle_quantity": "total_counts",
    "color_isotope": "",
    "color_isotope_data_type": "counts",
    "color_log_scale": False,
    "data_type_display": "Counts (%)",
    "plot_type": DOTS,
    "marker_size": 20,
    "marker_alpha": 0.7,
    "tribin_side_pct": 5.0,
    "tribin_alpha": 0.8,
    "show_grid": True,
    "colored_axes": False,
    "axis_a_color": "#E74C3C",
    "axis_b_color": "#27AE60",
    "axis_c_color": "#2980B9",
    "colormap": "YlGn",
    "show_colorbar": True,
    "min_total": 0.0,
    "max_particles": 100_000_000,
    "show_average_point": True,
    "average_point_color": "#FF0000",
    "average_point_size": 100,
    "show_average_text": True,
    "show_composition_coverage": True,
    "element_filter_mode": ALL,
    "show_confidence_ellipse": False,
    "display_mode": SUBPLOTS,
    "sample_colors": {},
    "sample_name_mappings": {},
    "sample_mean_colors": {},
    "label_mode": "Symbol",
    "annotations": [],
    "legend_show": False,
    "legend_position": "best",
    "legend_outside": False,
    **FONT,
    "font_size": 18,
    **EXPORT,
    "figsize_h": 10.0,
}


# ── The particles ──────────────────────────────────────────────────────


@dataclass(frozen=True)
class Points:
    """The particles of a sample that stand in the triangle.

    Attributes:
        shares (numpy.ndarray): The share of each of the three isotopes, from 0
            to 1, with a row for each particle.
        totals (numpy.ndarray): The three isotopes of each particle together.
        coverage (numpy.ndarray): The part of all isotopes of the particle that
            the three are, from 0 to 1.
        amounts (numpy.ndarray): What the colour of each particle stands for;
            0 when it stands for the number of particles.
    """

    shares: np.ndarray
    totals: np.ndarray
    coverage: np.ndarray
    amounts: np.ndarray

    def __len__(self):
        return len(self.totals)

    def only(self, rows):
        """Some of the particles.

        Args:
            rows (numpy.ndarray): Their places, or whether each is kept.
        """
        return Points(*(part[rows] for part in astuple(self)))

    def within(self, least):
        """The particles in a part of the triangle.

        Args:
            least (tuple): The least share of each isotope.
        """
        return self.only((self.shares >= np.asarray(least) - 1e-9).all(axis=1))


def together(samples):
    """The particles of several samples as those of one.

    Args:
        samples (Iterable[Points]): The particles of each sample.
    """
    return Points(*(np.concatenate(parts) for parts in zip(*(astuple(points) for points in samples))))


def chosen_isotopes(config):
    """The isotopes at the corners, or an empty list as long as one of them is not chosen."""
    chosen = [config.get(key) or "" for key in ISOTOPES]
    return chosen if all(name and not name.startswith("--") for name in chosen) else []


def filter_of(config):
    """Which particles are shown: ``ANY``, ``ALL`` or ``ONLY``; old projects have another setting for it."""
    chosen = config.get("element_filter_mode")
    if chosen in FILTERS:
        return chosen
    return ALL if config.get("average_only_with_all_elements", True) else ANY


def layout_of(input_data, config):
    """How the samples are shown: ``SUBPLOTS``, ``COMBINED`` or ``OVERLAID``; a single one is ``COMBINED``."""
    chosen = config.get("display_mode")
    return COMBINED if not is_multi(input_data) else chosen if chosen in DISPLAY_MODES else SUBPLOTS


def in_cells(input_data, config):
    """Whether the particles are counted in small triangles; overlaid samples are always shown as dots."""
    return config.get("plot_type") == DENSITY and layout_of(input_data, config) != OVERLAID


def color_meaning(input_data, config):
    """What the colours stand for.

    Args:
        input_data (dict): The particles that reach the figure.
        config (dict): The settings of the figure.

    Returns:
        tuple: The kind (``NUMBER``, ``OF_PARTICLE`` or ``OF_ISOTOPE``), the
        isotope, and which quantity. The last two are empty where they do not
        count, and so is an isotope that is still to be chosen.
    """
    if in_cells(input_data, config):
        isotope = config.get("tribin_color_isotope") or ""
        if config.get("tribin_color_mode") == OF_ISOTOPE and isotope:
            return OF_ISOTOPE, isotope, config.get("tribin_color_data_type", "counts")
        return NUMBER, "", ""
    if config.get("color_source") == OF_ISOTOPE:
        return OF_ISOTOPE, config.get("color_isotope") or "", config.get("color_isotope_data_type", "counts")
    return OF_PARTICLE, "", config.get("color_particle_quantity", "total_counts")


def points_of(particles, config, meaning):
    """The places of particles in the triangle.

    Args:
        particles (ParticleTable): The particles of a sample.
        config (dict): The settings of the figure.
        meaning (tuple): What :func:`color_meaning` gives.
    """
    isotopes, rule = chosen_isotopes(config), filter_of(config)
    field = BASES.get(config.get("data_type_display"), "elements")
    values = isotope_values(particles, field, isotopes)
    values = np.column_stack([values.column(isotope) for isotope in isotopes])
    totals = values.sum(axis=1)
    kept = (values >= 0).all(axis=1) & (totals > 0) & (totals >= config.get("min_total", 0.0))
    if rule != ANY:
        kept &= (values > 0).all(axis=1)
    everything = detected(particles, field)
    if rule == ONLY:
        other = np.array([label not in isotopes for label in everything.labels], dtype=bool)
        kept[everything.particle[other[everything.isotope]]] = False
    rows = np.flatnonzero(kept)[:config.get("max_particles", DEFAULT_CONFIG["max_particles"])]
    with np.errstate(invalid="ignore"):
        coverage = totals[rows] / everything.per_particle()[rows]
    return Points(values[rows] / totals[rows, None], totals[rows], coverage, _amounts(particles, *meaning)[rows])


def _amounts(particles, kind, isotope, quantity):
    """What the colour of each particle stands for, see :func:`color_meaning`."""
    if kind == OF_PARTICLE:
        return (sum_per_particle(particles, "elements") if quantity == "total_counts" else
                particle_totals(particles, quantity))
    if kind == OF_ISOTOPE and isotope:
        return isotope_values(particles, "elements" if quantity == "counts" else quantity, [isotope]).column(isotope)
    return np.zeros(len(particles))


def points_by_sample(input_data, config):
    """The places of the particles of every sample in the triangle.

    Args:
        input_data (dict | None): The particles that reach the figure.
        config (dict): The settings of the figure.

    Returns:
        dict: Name of a sample → its :class:`Points`. A sample without any is
        left out.
    """
    if not chosen_isotopes(config):
        return {}
    meaning = color_meaning(input_data, config)
    found = {name: points_of(particles, config, meaning)
             for name, particles in by_sample(input_data).items() if len(particles)}
    return {name: points for name, points in found.items() if len(points)}


# ── Triangles that count the particles ─────────────────────────────────


@dataclass(frozen=True)
class Cells:
    """Small triangles with the particles in them.

    Attributes:
        corners (numpy.ndarray): The shares at the three corners of each.
        values (numpy.ndarray): How many particles are in each, or the mean of
            what their colours stand for.
    """

    corners: np.ndarray
    values: np.ndarray


def cells(points, side, least=WHOLE, mean=False):
    """Sort the particles into small triangles.

    Args:
        points (Points): The particles.
        side (float): The side of a small triangle, as a part of the side of
            the triangle that is shown.
        least (tuple): The least share of each isotope that is shown.
        mean (bool): Whether the value of a small triangle is the mean of what
            the colours of its particles stand for, not their number.
    """
    room = 1 - sum(least)
    places = (points.shares[:, :2] - least[:2]) / room / side
    first = np.floor(np.maximum(places, 0))
    turned = (places - first).sum(axis=1) >= 1
    found, which, counts = np.unique(np.column_stack([first, turned]), axis=0, return_inverse=True, return_counts=True)
    values = np.bincount(which.ravel(), points.amounts) / counts if mean else counts.astype(float)
    upright, upside_down = np.array([[0, 0], [1, 0], [0, 1]]), np.array([[1, 0], [0, 1], [1, 1]])
    corners = (found[:, None, :2] + np.where(found[:, 2, None, None] == 1, upside_down, upright)) * side * room
    corners += np.asarray(least[:2])
    return Cells(np.concatenate([corners, 1 - corners.sum(axis=2, keepdims=True)], axis=2), values)
