"""Pause Python's search for unused objects while very many are being made."""
from __future__ import annotations

import gc
from contextlib import contextmanager


@contextmanager
def no_garbage_collection():
    """Pause garbage collection for the duration of a block.

    Making millions of dictionaries starts that search again and again, and
    each time it goes through every particle in memory without finding
    anything to free.
    """
    was_on = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_on:
            gc.enable()
