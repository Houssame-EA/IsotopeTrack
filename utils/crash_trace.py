"""Write down where the app was when it crashed.

A crash inside Qt or another compiled library ends the program at once, so
nothing reaches the log. ``faulthandler`` can still write to a file that is
already open. Every session opens one next to the logs and deletes it when the
app closes normally; a file that is still there belongs to a session that did
not.
"""

import faulthandler
import logging
import os
import platform
import time

_itk_log = logging.getLogger("IsotopeTrack.crash_trace")

KEEP = 20
"""Number of crash files kept."""

_state = {"file": None}


def _memory():
    """Installed and free memory, as text."""
    try:
        from results.ai.memory import fmt_gb, system_memory
        total, free = system_memory()
        return f"{fmt_gb(total)} memory ({fmt_gb(free)} free)"
    except Exception:
        return "unknown memory"


def _header():
    """The app, its libraries and the computer, for the top of the file."""
    from PySide6 import __version__ as pyside_version

    from utils.app_version import __version__
    return (f"IsotopeTrack {__version__}, PySide6 {pyside_version}, "
            f"Python {platform.python_version()}\n"
            f"{platform.platform()}, {os.cpu_count()} cores, "
            f"{_memory()}\n"
            f"Started {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            "Nothing below this line: the app was ended from outside, for example "
            "because the computer ran out of memory.\n\n")


def start(folder):
    """Record crashes of this session in a new file.

    Args:
        folder (pathlib.Path): Folder of the log files.

    Returns:
        pathlib.Path | None: The file, or None when it could not be made.
    """
    try:
        old = sorted(folder.glob("isotope_track_crash_*.txt"), key=os.path.getmtime)
        for path in old[:-KEEP]:
            path.unlink(missing_ok=True)
        path = folder / f"isotope_track_crash_{time.strftime('%Y-%m-%d_%H-%M-%S')}_{os.getpid()}.txt"
        file = open(path, "w", encoding="utf-8")
        file.write(_header())
        file.flush()
        faulthandler.enable(file=file, all_threads=True)
    except Exception:
        _itk_log.warning("Crashes cannot be recorded", exc_info=True)
        return None
    _state["file"] = file
    return path


def stop():
    """Delete the file of this session: the app closes normally."""
    file, _state["file"] = _state["file"], None
    if file is None:
        return
    faulthandler.disable()
    file.close()
    try:
        os.unlink(file.name)
    except OSError:
        _itk_log.debug("Could not delete %s", file.name)
