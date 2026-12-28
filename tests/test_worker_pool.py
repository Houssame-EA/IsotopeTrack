"""Closing the app starts no process, and stops the ones that were started."""

import subprocess
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)

UNUSED = """
from utils.worker_pool import stop_worker_pool
import joblib
assert stop_worker_pool() is False
from joblib.externals.loky.backend import resource_tracker
assert resource_tracker._resource_tracker._pid is None
"""

USED = """
from joblib.externals.loky import get_reusable_executor
from utils.worker_pool import stop_worker_pool
if __name__ == "__main__":
    pool = get_reusable_executor(max_workers=1)
    assert pool.submit(abs, -3).result() == 3
    assert stop_worker_pool() is True
    try:
        pool.submit(abs, -3)
    except RuntimeError:
        print("stopped")
"""


def _run(code):
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                          text=True, timeout=120)


def test_an_unused_pool_is_not_started():
    done = _run(UNUSED)
    assert done.returncode == 0, done.stderr


def test_a_used_pool_is_stopped():
    done = _run(USED)
    assert done.returncode == 0, done.stderr
    assert "stopped" in done.stdout


def test_the_app_does_not_ask_loky_for_a_pool_when_it_closes():
    source = Path(ROOT, "Run.py").read_text(encoding="utf-8")
    assert "get_reusable_executor" not in source
    assert "stop_worker_pool()" in source
