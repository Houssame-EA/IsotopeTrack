"""Find out whether an optional package is there without loading it.

Loading a large package such as UMAP takes seconds, which is wasted at startup
when the answer is only needed to offer an option in a menu.
"""

import importlib.util
import sys


def is_installed(name):
    """Tell whether a top-level package can be imported.

    Args:
        name (str): Package name, such as ``'umap'``.

    Returns:
        bool: True when it is loaded already or can be found.
    """
    if name in sys.modules:
        return sys.modules[name] is not None
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False
