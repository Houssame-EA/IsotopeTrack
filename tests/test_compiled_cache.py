"""The compiled detection code is kept on disk and can be loaded from there."""

import os
import subprocess
import sys
from pathlib import Path

from numba.core.dispatcher import Dispatcher

from processing import peak_detection

ROOT = Path(__file__).resolve().parent.parent

DETECT = """
import numpy as np
from processing import peak_detection as pd
signal = np.random.default_rng(1).poisson(0.5, 20000).astype(float)
signal[::100] = 90
signal[1::100] = 60
signal[5000:5400] = np.linspace(30, 40, 400)
time = np.arange(len(signal)) * 1e-4
found = pd.PeakDetection().find_particles_safe(time, signal, 0.5, 10.0)
narrow = pd.PeakDetection().find_particles_safe(time, signal, np.full(20000, 0.5), np.full(20000, 10.0))
print("RESULT", len(found), len(narrow), repr(sum(p["total_counts"] for p in found if p)))
"""


def _compiled():
    """Every compiled function of the module and of its classes."""
    holders = [peak_detection, *(v for v in vars(peak_detection).values()
                                 if isinstance(v, type) and v.__module__ == peak_detection.__name__)]
    found = {}
    for holder in holders:
        for name, value in vars(holder).items():
            value = getattr(value, "__func__", value)
            if isinstance(value, Dispatcher):
                found[name] = value
    return found


def test_every_compiled_function_is_kept():
    """One that is not kept is compiled again at the first detection of every start."""
    compiled = _compiled()
    assert len(compiled) >= 11
    assert [n for n, f in compiled.items() if type(f._cache).__name__ == "NullCache"] == []


def test_detection_works_with_code_from_the_disk(tmp_path):
    """The first run compiles, the second loads; both find the same particles.

    A compiled function that calls itself ended the second run without a
    message, so this needs two real processes.
    """
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "NUMBA_CACHE_DIR": str(tmp_path)}
    results = []
    for _ in range(2):
        run = subprocess.run([sys.executable, "-c", DETECT], cwd=ROOT, env=env,
                             capture_output=True, text=True, timeout=300)
        assert run.returncode == 0, run.stderr[-2000:]
        results.append([line for line in run.stdout.splitlines() if line.startswith("RESULT")])
        assert list(tmp_path.rglob("*.nbc"))
    assert results[0] == results[1] and len(results[0]) == 1
