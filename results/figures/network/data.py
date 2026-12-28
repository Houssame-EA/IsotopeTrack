"""What the Network shows, worked out from the particles."""

import math

import numpy as np

from results.figures.base.defaults import EXPORT, FONT
from results.figures.base.particles import by_sample, is_multi, isotopes
from results.figures.base.quantities import field_of
from results.figures.pairs import correlate_columns, isotope_columns
from results.particle_reader import isotope_values

AMOUNTS = ("Sum", "Mean")
"""What the size of a node can stand for: all that the particles hold, or the mean particle."""

GROWTH_LIMITS = (1.5, 5.0)
"""Lowest and highest limit for how much larger than the smallest node a node can get."""

DEFAULT_CONFIG = {
    "data_type_display": "Counts",
    "r_threshold": 0.3,
    "min_particles": 5,
    "positive_color": "#EF4444",
    "negative_color": "#3B82F6",
    "node_color": "#14B8A6",
    "edge_alpha": 0.6,
    "edge_width_factor": 3.0,
    "node_radius": 0.06,
    "scale_node_size_by_amount": False,
    "node_size_max_scale": 3.0,
    "show_labels": True,
    "show_edge_count": True,
    "show_sample_count": True,
    "show_mean_abs_r": True,
    "layout_radius_factor": 0.38,
    "label_mode": "Symbol",
    **FONT,
    "sample_name_mappings": {},
    **EXPORT,
}


def networks(input_data, config):
    """The isotopes of each sample and which of them go together.

    Args:
        input_data (dict | None): The particles of one or several samples.
        config (dict): The settings of the figure.

    Returns:
        dict | None: What :func:`network` gives, for several samples by their
        name. None with fewer than two isotopes, or without particles.
    """
    samples = by_sample(input_data)
    elements = isotopes(input_data) if samples else []
    if len(elements) < 2:
        return None
    found = {name: network(name, particles, elements, config) for name, particles in samples.items()
             if not is_multi(input_data) or len(particles) >= config.get("min_particles", 5)}
    return (found if is_multi(input_data) else next(iter(found.values()))) or None


def network(name, particles, elements, config):
    """The isotopes of one sample and which of them go together.

    Args:
        name (str): The sample.
        particles (ParticleTable): Its particles.
        elements (list): The isotopes, in their order on the circle.
        config (dict): The settings of the figure.

    Returns:
        dict: The ``elements``, the ``edges`` from :func:`links`, the
        ``n_particles``, the ``node_amounts`` from :func:`amounts` and the
        ``sample_name``.
    """
    field = field_of(config)
    return {
        "elements": elements,
        "edges": links(particles, elements, field, config.get("r_threshold", 0.3), config.get("min_particles", 5)),
        "n_particles": len(particles),
        "node_amounts": amounts(particles, elements, field, amount_kind(config)),
        "sample_name": name,
    }


def links(particles, elements, field, threshold, needed):
    """The pairs of isotopes that go together.

    Args:
        particles (ParticleTable): The particles of a sample.
        elements (list): The isotopes.
        field (str): The field that holds the values.
        threshold (float): The smallest |r| of a pair.
        needed (int): How many particles must hold both isotopes.

    Returns:
        list[tuple]: ``(i, j, r)`` of each pair, by the places in *elements*.
    """
    r_values = correlate_columns(isotope_columns(particles, elements, field), elements, needed)[0]
    return [(i, j, r_values[i, j]) for i in range(len(elements)) for j in range(i + 1, len(elements))
            if abs(r_values[i, j]) >= threshold]


def amounts(particles, elements, field, kind="Sum"):
    """How much there is of each isotope.

    Args:
        particles (ParticleTable): The particles of a sample.
        elements (list): The isotopes.
        field (str): The field that holds the values.
        kind (str): One of :data:`AMOUNTS`.

    Returns:
        dict: Isotope → the sum of its values, or the mean of those above 0. It
        is 0 for an isotope that no particle holds.
    """
    read, found = isotope_values(particles, field, elements), {}
    for element in elements:
        values = read.held(element)
        values = values[np.isfinite(values)]
        if kind == "Mean":
            values = values[values > 0]
        total = float(np.cumsum(values)[-1]) if len(values) else 0.0
        found[element] = total / len(values) if kind == "Mean" and len(values) else total
    return found


def amount_kind(config):
    """What the size of a node stands for, one of :data:`AMOUNTS`."""
    chosen = str(config.get("node_size_aggregation") or "").strip().title()
    return chosen if chosen in AMOUNTS else AMOUNTS[0]


def growth_limit(config):
    """How much larger than the smallest node a node can get."""
    try:
        chosen = float(config.get("node_size_max_scale", DEFAULT_CONFIG["node_size_max_scale"]))
    except (TypeError, ValueError):
        chosen = DEFAULT_CONFIG["node_size_max_scale"]
    low, high = GROWTH_LIMITS
    return min(high, max(low, chosen))


def smallest_amount(network):
    """The smallest amount above 0 among the isotopes of a sample, or None."""
    return min((value for value in network["node_amounts"].values() if value > 0), default=None)


def radii(network, config):
    """How large the nodes are.

    All have the chosen radius, or it follows the amount of the isotope: ten
    times the smallest amount adds the radius of the smallest node once more,
    up to :func:`growth_limit`. Nodes that would touch are made smaller, all
    alike, so that their sizes can still be compared.

    Args:
        network (dict): What :func:`network` gives.
        config (dict): The settings of the figure.

    Returns:
        tuple: The radius for each isotope, and that of the smallest amount.
    """
    base, smallest = config.get("node_radius", 0.06), smallest_amount(network)
    found = dict.fromkeys(network["elements"], base)
    if config.get("scale_node_size_by_amount", False) and smallest is not None:
        for element, amount in network["node_amounts"].items():
            if amount > 0:
                found[element] = base * min(growth_limit(config), 1 + math.log10(amount / smallest))
    sizes = list(found.values())
    apart = 2 * config.get("layout_radius_factor", 0.38) * math.sin(math.pi / len(sizes))
    closest = max(one + other for one, other in zip(sizes, sizes[1:] + sizes[:1]))
    shrink = min(1, 0.92 * apart / closest)
    return {element: radius * shrink for element, radius in found.items()}, base * shrink
