"""Pause Python's search for unused objects, and give memory that is free again back to the system."""
from __future__ import annotations

import ctypes
import gc
import logging
import sys
import threading
from contextlib import contextmanager

_itk_log = logging.getLogger("IsotopeTrack.utils.garbage")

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


def give_back_memory():
    """Give the system the memory that the app does not use any more.

    Opening or saving a large project needs large blocks for a moment. After
    that macOS and Linux keep them for the app, and count them as its memory,
    until they are asked for them. It takes a moment, so a worker thread is the
    right place. Nothing is done on Windows.
    """
    try:
        if sys.platform == "darwin":
            relief = ctypes.CDLL(None).malloc_zone_pressure_relief
            relief.argtypes, relief.restype = (ctypes.c_void_p, ctypes.c_size_t), ctypes.c_size_t
            relief(None, 0)
        elif sys.platform.startswith("linux"):
            ctypes.CDLL(None).malloc_trim(0)
    except (AttributeError, OSError):
        _itk_log.debug("Free memory could not be given back", exc_info=True)
