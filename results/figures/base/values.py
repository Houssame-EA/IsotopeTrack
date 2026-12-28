"""The values of the isotopes in the particles that reach a figure."""

import numpy as np
import pandas as pd

from results import classifier_view
from results.detected import detected, detected_for_role, labels_for_role
from results.figures.base.particles import by_sample
from results.figures.base.quantities import field_of
from results.particle_reader import isotope_values
from results.utils_sort import sort_element_dict_by_mass, sort_isotopes_by_mass


def _view(input_data, config):
    """How the groups of a classifier are shown, and which isotopes of a particle count for them."""
    return (classifier_view.effective_role(config, input_data, classifier_view.ARITY_PER_KEY),
            classifier_view.effective_scope(config, input_data))


def isotopes_in(input_data, config):
    """The isotopes that the particles hold, or the groups of a classifier, by mass.

    Args:
        input_data (dict | None): The particles.
        config (dict): The settings of the figure.
    """
    particles = (input_data or {}).get("particle_data")
    if not particles:
        return []
    return by_mass(input_data, labels_for_role(particles, field_of(config), *_view(input_data, config)))


def by_mass(input_data, names):
    """Isotopes, or groups of a classifier, from the lightest to the heaviest.

    Args:
        input_data (dict | None): The particles; a group is as heavy as the isotopes in it.
        names (Iterable[str]): The isotopes or groups.
    """
    return classifier_view.sort_labels_by_mass(input_data, sort_element_dict_by_mass(dict.fromkeys(names)) or [])


def not_saturated(particles, config):
    """Which particles have less of every isotope than the saturation threshold.

    The detector gets saturated by counts, whatever quantity the figure shows.

    Args:
        particles (ParticleTable): The particles.
        config (dict): The settings of the figure, with ``filter_saturated``
            and ``saturation_threshold``.

    Returns:
        numpy.ndarray: Whether each particle is kept; all of them when the user
        does not want to leave any out.
    """
    kept = np.ones(len(particles), dtype=bool)
    if config.get("filter_saturated", False):
        found = detected(particles, "elements")
        kept[found.particle[found.value >= config.get("saturation_threshold", 10000)]] = False
    return kept


def table_of_values(particles, field):
    """The values of every isotope, with a row for each particle.

    Args:
        particles (ParticleTable): The particles.
        field (str): The field that holds the values.

    Returns:
        pandas.DataFrame | None: A column for each isotope, by mass, with 0
        where a particle has no value above 0; None without any isotope.
    """
    found = isotope_values(particles, field, None) if len(particles) else None
    if found is None or not found.labels:
        return None
    names = sort_isotopes_by_mass(set(found.labels))
    values = found.matrix(names)
    values[~(values > 0)] = 0
    return pd.DataFrame(values, columns=pd.Index(names))


def values_by_sample(input_data, config, groups=None):
    """The values of each isotope in each sample.

    Args:
        input_data (dict | None): The particles.
        config (dict): The settings of the figure.
        groups (dict | None): Isotope → the group that it is added up in.

    Returns:
        dict: Name of a sample → isotope or group → its values, by mass. A
        sample without any value is left out.
    """
    field, view = field_of(config), _view(input_data, config)
    found = {}
    for sample, particles in by_sample(input_data).items():
        if groups:
            values = detected(particles, field).grouped(groups)
        else:
            values = detected_for_role(particles, field, *view).by_isotope()
        values = {name: np.asarray(mine, dtype=float) for name, mine in values.items()}
        values = {name: mine[np.isfinite(mine)] for name, mine in values.items()}
        found[sample] = {name: values[name] for name in by_mass(input_data, values) if len(values[name])}
    return {sample: values for sample, values in found.items() if values}
