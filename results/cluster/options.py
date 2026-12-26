"""What the user can choose from, and how the chosen settings are read."""

from __future__ import annotations

from results.cluster.params import METRIC_ALIASES, METRIC_OPTIONS
from utils.optional_packages import is_installed

ALGORITHMS = [
    'K-Means', 'Hierarchical', 'DBSCAN', 'HDBSCAN', 'Spectral', 'SOM',
    'MiniBatch K-Means', 'Mean Shift', 'Birch', 'OPTICS', 'Gaussian Mixture',
]


DENSITY_BASED_ALGOS = {'DBSCAN', 'HDBSCAN', 'OPTICS', 'Mean Shift'}


def normalize_metric(name, default='euclidean'):
    """Resolve a stored metric name to one :data:`METRIC_OPTIONS` still offers.

    ``l1`` and ``l2`` were dropped from the pickers as exact duplicates of
    ``manhattan`` and ``euclidean``; a project saved with either must keep
    clustering the way it always did rather than silently reverting to the
    first entry in the list.

    Args:
        name: Metric name from a saved configuration.
        default (str): Fallback for an unknown name.

    Returns:
        str: A metric present in :data:`METRIC_OPTIONS`.
    """
    text = str(name or '').strip().lower()
    text = METRIC_ALIASES.get(text, text)
    return text if text in METRIC_OPTIONS else default


def effective_metric(name, params):
    """Return the distance metric a configuration will really be fitted with.

    The metric a user picks is not always the metric that runs: Ward linkage is
    defined only for the Euclidean case, so scikit-learn ignores any other
    choice there. Reporting the effective metric keeps callers honest about
    what is actually about to be computed.

    Args:
        name (str): Algorithm display name.
        params (dict): Parameter values for one fit, keyed the way the
            algorithm names them.

    Returns:
        str: Lower-case metric name, or ``''`` when the algorithm takes none.
    """
    metric = str(params.get('metric', '') or '').lower()
    if name == 'Hierarchical' and params.get('linkage', 'ward') == 'ward':
        return 'euclidean'
    return metric


def as_flag(value, default):
    """Resolve a boolean estimator flag from a configuration value.

    The Settings panel stores real booleans while the sweep grid carries the
    strings in :data:`ON_OFF`, and applying a swept pipeline writes the latter
    straight into ``node.config``. Both forms therefore reach the estimators
    and both must mean the same thing.

    Args:
        value: ``'on'`` / ``'off'``, a boolean, or None.
        default (bool): Result when ``value`` is None or unrecognised.

    Returns:
        bool: The resolved flag.
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ('on', 'true', '1', 'yes'):
        return True
    if text in ('off', 'false', '0', 'no'):
        return False
    return default


SCALING_OPTIONS = ['CLR', 'ILR', 'Robust Z-score', 'None']


UMAP_OK = is_installed('umap')


DIM_REDUCTION_OPTIONS = ['None', 'PCA', 't-SNE'] + (['UMAP'] if UMAP_OK else [])


DATA_TYPE_OPTIONS = [
    'Counts', 'Element Mass (fg)', 'Particle Mass (fg)',
    'Element Moles (fmol)', 'Particle Moles (fmol)',
    'Element Diameter (nm)', 'Particle Diameter (nm)',
    'Element Mass %', 'Particle Mass %',
    'Element Mole %', 'Particle Mole %',
]


DATA_KEY_MAP = {
    'Counts': 'elements',
    'Element Mass (fg)': 'element_mass_fg',
    'Particle Mass (fg)': 'particle_mass_fg',
    'Element Moles (fmol)': 'element_moles_fmol',
    'Particle Moles (fmol)': 'particle_moles_fmol',
    'Element Diameter (nm)': 'element_diameter_nm',
    'Particle Diameter (nm)': 'particle_diameter_nm',
    'Element Mass %': 'element_mass_fg',
    'Particle Mass %': 'particle_mass_fg',
    'Element Mole %': 'element_moles_fmol',
    'Particle Mole %': 'particle_moles_fmol',
}
