"""Load the large scientific packages while the start screen is shown.

Once PySide6 is loaded, it replaces Python's own import function by one that
reads the source file of every imported module, looking for the word "PySide6".
For packages that have nothing to do with Qt that means more than a thousand
files read for nothing, which takes many seconds when they are not in the
computer's memory any more, such as after a restart. :func:`load` therefore
uses Python's own function, which is only known when this module is imported
before PySide6, as ``Run.py`` does.

Only packages that the main window loads anyway belong here, and none that
import Qt themselves, because they are loaded in a second thread.
"""

import builtins
import importlib
import logging

_itk_log = logging.getLogger("IsotopeTrack.utils.early_imports")

PYTHONS_OWN_IMPORT = builtins.__import__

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


def load(after_each=None):
    """Import every package of :data:`PACKAGES`; one that is missing is skipped.

    Args:
        after_each: Called with the name of a package when it is there.
    """
    import_of_qt, builtins.__import__ = builtins.__import__, PYTHONS_OWN_IMPORT
    try:
        for name in PACKAGES:
            try:
                importlib.import_module(name)
            except ImportError:
                _itk_log.debug("%s could not be loaded early", name)
            if after_each is not None:
                after_each(name)
    finally:
        builtins.__import__ = import_of_qt
