"""Opening the app loads the large packages early and leaves UMAP for later."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from utils.optional_packages import is_installed

ROOT = Path(__file__).resolve().parent.parent


def _python(code):
    """Run *code* in a new interpreter and return what it prints."""
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stderr
    return result.stdout.split()


def test_early_packages_do_not_bring_qt():
    """Loading them must not load PySide6, or they would come too late to help."""
    loaded = _python("import sys; from utils import early_imports; early_imports.load();"
                     "print('PySide6' in sys.modules, 'pandas' in sys.modules)")
    assert loaded == ["False", "True"]


def test_start_loads_early_packages_first_and_no_umap():
    """At the first import of PySide6 the large packages are there; UMAP is never loaded."""
    code = """
import builtins, sys
seen = []
original = builtins.__import__
def watch(name, *args, **kwargs):
    if name.startswith('PySide6') and not seen:
        seen.append(all(p in sys.modules for p in ('pandas', 'numba', 'sklearn.cluster')))
    return original(name, *args, **kwargs)
builtins.__import__ = watch
import Run
print(seen[0], 'umap' in sys.modules, 'ui.main_window' in sys.modules)
"""
    assert _python(code)[-3:] == ["True", "False", "True"]


def test_is_installed(monkeypatch):
    """Installed packages are found without loading them; missing ones are not."""
    assert is_installed("numpy")
    assert not is_installed("no_such_package_here")
    monkeypatch.setitem(sys.modules, "blocked_package", None)
    assert not is_installed("blocked_package")


def test_umap_is_still_offered():
    """The clustering menus list UMAP whenever it is installed."""
    from results.cluster import dialog, live, tools
    offered = is_installed("umap")
    assert ("UMAP" in dialog.DIM_REDUCTION_OPTIONS) is offered
    assert ("UMAP" in tools.DIM_REDUCTIONS) is offered
    options = {o["name"]: o["available"] for o in live._projection_options()}
    assert options == {"None": True, "PCA": True, "t-SNE": True, "UMAP": offered}


@pytest.mark.skipif(not is_installed("umap"), reason="UMAP not installed")
def test_umap_loads_when_it_is_used():
    """The first UMAP reduction loads the package and changes the data."""
    import numpy as np
    from results.cluster.prep import apply_reduction
    data = np.random.default_rng(0).random((60, 5))
    out = apply_reduction("UMAP", data)
    assert "umap" in sys.modules
    assert out is not data and len(out) == 60
    assert not np.allclose(out[:, 0], data[:, 0])
