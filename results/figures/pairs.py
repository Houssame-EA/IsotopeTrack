"""How two isotopes go together, for the Correlation Matrix and the Network."""

import logging

import numpy as np
from scipy.stats import pearsonr

from results.particle_reader import isotope_values

_itk_log = logging.getLogger("IsotopeTrack.results.figures.pairs")

ZERO_MODE_BOTH, ZERO_MODE_EITHER, ZERO_MODE_ALL = "both", "either", "all"
"""Which particles a pair is correlated over. This changes the question:

- both: among particles that carry both, do their amounts go together?
- either: among particles that carry at least one, how do the two relate?
- all: do the two go together over every particle?

Once zeros are included, r measures more and more whether the two occur
together, and less whether their amounts scale together.
"""


def pair_mask(first, second, zero_mode):
    """The particles that a pair is correlated over.

    Args:
        first (numpy.ndarray): A value for each particle.
        second (numpy.ndarray): The other value for each particle.
        zero_mode (str): One of the ``ZERO_MODE_…``.

    Returns:
        numpy.ndarray: Whether each particle is used.
    """
    if zero_mode == ZERO_MODE_ALL:
        return np.ones(first.shape, dtype=bool)
    if zero_mode == ZERO_MODE_EITHER:
        return (first > 0) | (second > 0)
    return (first > 0) & (second > 0)


def correlate_columns(columns, labels, min_particles=5, zero_mode=ZERO_MODE_BOTH):
    """Pearson's r of every pair of columns.

    A pair without variation, or with too few particles, stays NaN.

    Args:
        columns (dict): For each label a value per particle, of the same
            particles in the same order.
        labels (list): The labels in the order of the axes.
        min_particles (int): How many particles a pair needs, at least 2. Those
            that are used count, see *zero_mode*.
        zero_mode (str): One of the ``ZERO_MODE_…``.

    Returns:
        tuple: The matrices with r, with p, and with the number of particles
        used for each pair; three times None with fewer than two labels.
    """
    size = len(labels)
    if size < 2:
        return None, None, None
    needed = max(2, min_particles)
    r_values = np.full((size, size), np.nan)
    p_values = np.full((size, size), np.nan)
    counts = np.zeros((size, size), dtype=np.int64)
    values = [_finite(columns[label]) for label in labels]
    both = zero_mode not in (ZERO_MODE_ALL, ZERO_MODE_EITHER)
    holders = [np.flatnonzero(column > 0) for column in values] if both else None
    for i in range(size):
        for j in range(i, size):
            if both:
                chosen = holders[j][values[i][holders[j]] > 0]
                used = len(chosen)
            else:
                chosen = pair_mask(values[i], values[j], zero_mode)
                used = int(chosen.sum())
            counts[i, j] = counts[j, i] = used
            if used < needed:
                continue
            try:
                r_values[i, j], p_values[i, j] = pearsonr(values[i][chosen], values[j][chosen])
            except ValueError:
                _itk_log.debug("No correlation of %r and %r", labels[i], labels[j])
            r_values[j, i], p_values[j, i] = r_values[i, j], p_values[i, j]
    return r_values, p_values, counts


def isotope_columns(particles, labels, field, raw=False):
    """A value per particle for each isotope, 0 for the particles without it.

    Args:
        particles (ParticleTable): The particles.
        labels (list): The isotopes.
        field (str): The field that holds the values. Negative values and NaN
            become 0, except for the counts.
        raw (bool): Read the isotopes behind the groups of a classifier.

    Returns:
        dict[str, numpy.ndarray]: The values by isotope.
    """
    values = isotope_values(particles, field, labels, raw=raw)
    columns = {label: values.column(label) for label in values.labels}
    if field != "elements":
        for column in columns.values():
            column[~(column > 0)] = 0
    return columns


def clean_value(value, field):
    """One value of a particle: negative values and NaN are 0, except for the counts."""
    return value if field == "elements" or value > 0 else 0


def _finite(values):
    """The values as floats with NaN and infinity as 0, copied only when needed."""
    values = np.asarray(values, dtype=float)
    return values if np.isfinite(values).all() else np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)
