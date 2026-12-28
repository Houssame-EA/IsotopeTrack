"""Pause Python's search for unused objects while very many are being made."""
from __future__ import annotations

import gc
import threading
from contextlib import contextmanager

_count = threading.Lock()
_paused = 0
_was_on = True


@contextmanager
def no_garbage_collection():
    """Pause garbage collection for the duration of a block.

    Making millions of dictionaries starts that search again and again, and
    each time it goes through every particle in memory without finding
    anything to free. Blocks of several threads may overlap: collection comes
    back when the last one ends.
    """
    global _paused, _was_on
    with _count:
        if _paused == 0:
            _was_on = gc.isenabled()
            gc.disable()
        _paused += 1
    try:
        yield
    finally:
        with _count:
            _paused -= 1
            if _paused == 0 and _was_on:
                gc.enable()
