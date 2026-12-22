"""Load the large scientific packages before PySide6.

Once PySide6 is loaded, it reads the source file of every module imported after
it, looking for the word "PySide6". For packages that have nothing to do with Qt
that means more than a thousand files read for nothing, which takes many seconds
when they are not in the computer's memory any more, such as after a restart.

``Run.py`` imports this module first. Only packages that the main window loads
anyway belong here, and none that import Qt themselves.
"""

import importlib
import logging

_itk_log = logging.getLogger("IsotopeTrack.utils.early_imports")

PACKAGES = (
    'numpy',
    'pandas',
    'scipy.cluster.hierarchy',
    'scipy.optimize',
    'scipy.signal',
    'scipy.stats',
    'sklearn.cluster',
    'sklearn.manifold',
    'sklearn.metrics',
    'sklearn.mixture',
    'numba',
    'matplotlib.figure',
    'mpltern',
    'h5py',
    'PIL.Image',
)


def load():
    """Import every package of :data:`PACKAGES`; one that is missing is skipped."""
    for name in PACKAGES:
        try:
            importlib.import_module(name)
        except ImportError:
            _itk_log.debug("%s could not be loaded early", name)
