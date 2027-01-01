"""Opening the app shows the start screen first, loads the large packages behind it, and leaves UMAP for later."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from results.cluster.options import DIM_REDUCTION_OPTIONS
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


def test_the_helper_process_of_the_clustering_reads_a_small_file():
    """It imports Run.py again, and must not load the whole app with it."""
    assert _python("import sys, Run; print(*(p in sys.modules for p in ('numpy', 'PySide6', 'ui.main_window')))"
                   ) == ["False"] * 3


def test_the_start_screen_comes_before_the_libraries_and_umap_never():
    code = """
import builtins, sys
import Run
app, splash = Run.show_start_screen()
drawn = []
splash._paint_glow = lambda painter: drawn.append('ui.main_window' in sys.modules)
there = lambda: [p in sys.modules for p in ('numpy', 'pandas', 'numba', 'pyqtgraph')]
before, import_of_qt = there(), builtins.__import__
window_class = Run.load_app(app, splash)
print(splash.isVisible(), any(before), all(there()), 'umap' in sys.modules)
print(window_class.__name__, builtins.__import__ is import_of_qt, drawn.count(False) > 5)
"""
    assert _python(code)[-7:] == ["True", "False", "True", "False", "MainWindow", "True", "True"]


def test_qt_does_not_read_the_source_files_of_the_libraries():
    """PySide6 looks for its own name in every module that is imported through it."""
    code = """
import inspect, sys
from utils import early_imports
import PySide6.QtWidgets
read, whole = [], inspect.getsource
inspect.getsource = lambda module: read.append(module.__name__) or whole(module)
import json.tool
early_imports.load()
print('json.tool' in read or 'json' in read, any(name.startswith(('pandas', 'sklearn', 'scipy')) for name in read))
"""
    assert _python(code) == ["True", "False"]


def test_is_installed(monkeypatch):
    """Installed packages are found without loading them; missing ones are not."""
    assert is_installed("numpy")
    assert not is_installed("no_such_package_here")
    monkeypatch.setitem(sys.modules, "blocked_package", None)
    assert not is_installed("blocked_package")


def test_umap_is_still_offered():
    """The clustering menus list UMAP whenever it is installed."""
    from results.cluster import live
    offered = is_installed("umap")
    assert ("UMAP" in DIM_REDUCTION_OPTIONS) is offered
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
