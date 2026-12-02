"""Memory readings of the app, written to the log after canvas actions.

Each canvas action (node added, linked or deleted, figure opened, canvas
closed) schedules one reading a moment later, once the data has reached the
nodes. A reading gives the memory the system counts for the app, the
particles the main window holds, and the particles the canvas nodes hold,
split into the main window's own particles and copies made for the nodes.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import sys
import weakref

_itk_log = logging.getLogger("IsotopeTrack.tools.memory_probe")

DELAY_MS = 1500
_WATCHED_ACTIONS = ("DATA_OP", "DIALOG_OPEN", "DIALOG_CLOSE", "NEW_WINDOW", "CLICK", "SAMPLE_SELECT")

_canvas_ref = None
_timer = None
_pending = []


class _TaskVmInfo(ctypes.Structure):
    _fields_ = [
        ("virtual_size", ctypes.c_uint64),
        ("region_count", ctypes.c_int32),
        ("page_size", ctypes.c_int32),
        ("resident_size", ctypes.c_uint64),
        ("resident_size_peak", ctypes.c_uint64),
        ("device", ctypes.c_uint64),
        ("device_peak", ctypes.c_uint64),
        ("internal", ctypes.c_uint64),
        ("internal_peak", ctypes.c_uint64),
        ("external", ctypes.c_uint64),
        ("external_peak", ctypes.c_uint64),
        ("reusable", ctypes.c_uint64),
        ("reusable_peak", ctypes.c_uint64),
        ("purgeable_volatile_pmap", ctypes.c_uint64),
        ("purgeable_volatile_resident", ctypes.c_uint64),
        ("purgeable_volatile_virtual", ctypes.c_uint64),
        ("compressed", ctypes.c_uint64),
        ("compressed_peak", ctypes.c_uint64),
        ("compressed_lifetime", ctypes.c_uint64),
        ("phys_footprint", ctypes.c_uint64),
        ("_rest", ctypes.c_uint64 * 32),
    ]


def _macos_footprint():
    """App memory as Activity Monitor's Memory column shows it (``phys_footprint``)."""
    lib = ctypes.CDLL(ctypes.util.find_library("System") or "/usr/lib/libSystem.B.dylib")
    lib.mach_task_self.restype = ctypes.c_uint32
    lib.task_info.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p,
                              ctypes.POINTER(ctypes.c_uint32)]
    lib.task_info.restype = ctypes.c_int
    info = _TaskVmInfo()
    count = ctypes.c_uint32(ctypes.sizeof(info) // 4)
    task_vm_info = 22
    kr = lib.task_info(lib.mach_task_self(), task_vm_info, ctypes.byref(info), ctypes.byref(count))
    if kr != 0 or info.phys_footprint == 0:
        raise OSError(f"task_info returned {kr}")
    return info.phys_footprint


def _ps_rss():
    """Resident memory from the ``ps`` command."""
    import subprocess
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())],
                         capture_output=True, text=True, timeout=5, check=True).stdout
    return int(out.strip()) * 1024


def _linux_rss():
    """Resident memory from ``/proc/self/status``."""
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    raise OSError("VmRSS not found")


def _windows_private():
    """Private bytes, as Task Manager's Memory column shows them."""
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t)]

    c = Counters()
    c.cb = ctypes.sizeof(c)
    proc = ctypes.windll.kernel32.GetCurrentProcess()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(proc, ctypes.byref(c), c.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return c.PrivateUsage


def process_memory_mb():
    """Memory the system counts for this app, in MB.

    Returns:
        float | None: Megabytes, or None when it cannot be read.
    """
    try:
        if sys.platform == "darwin":
            try:
                return _macos_footprint() / 1e6
            except Exception:
                _itk_log.debug("phys_footprint unavailable, using ps", exc_info=True)
                return _ps_rss() / 1e6
        if sys.platform.startswith("linux"):
            return _linux_rss() / 1e6
        if os.name == "nt":
            return _windows_private() / 1e6
    except Exception:
        _itk_log.debug("Could not read the app memory", exc_info=True)
    return None


def _node_particles(node):
    """Particle lists a canvas node holds: what reached it and its batch data."""
    out = []
    data = getattr(node, "input_data", None)
    if isinstance(data, dict) and isinstance(data.get("particle_data"), list):
        out.append(data["particle_data"])
    batch = getattr(node, "batch_particle_data", None)
    if isinstance(batch, list):
        out.append(batch)
    return out


def _node_figures(node):
    """Figure windows a node keeps alive."""
    n = 1 if getattr(node, "_figure_dialog", None) is not None else 0
    return n + sum(1 for v in (getattr(node, "_figures", None) or [])
                   if getattr(v, "dialog", None) is not None)


def canvas_snapshot(main_window, canvas_dialog=None):
    """Counts of the particles held by the main window and by the canvas.

    Args:
        main_window: Main window with ``sample_particle_data``.
        canvas_dialog: The open canvas dialog, if any.

    Returns:
        dict: ``main`` particles, how many carry derived mass fields, and for
        the canvas the node count, particles held, how many of those are
        copies (not the main window's own objects), and live figure windows.
    """
    spd = getattr(main_window, "sample_particle_data", None) or {}
    own = set()
    main = derived = 0
    for plist in spd.values():
        for p in plist or ():
            own.add(id(p))
            main += 1
            if "element_mass_fg" in p:
                derived += 1
    snap = {"main": main, "derived": derived, "nodes": 0, "held": 0, "copies": 0, "figures": 0}
    scene = getattr(getattr(canvas_dialog, "canvas", None), "scene", None)
    seen_lists = set()
    for node in getattr(scene, "workflow_nodes", None) or ():
        snap["nodes"] += 1
        snap["figures"] += _node_figures(node)
        for plist in _node_particles(node):
            if id(plist) in seen_lists:
                continue
            seen_lists.add(id(plist))
            snap["held"] += len(plist)
            snap["copies"] += sum(1 for p in plist if id(p) not in own)
    return snap


def report(reason=""):
    """Write one memory reading to the log.

    Args:
        reason (str): What triggered the reading.

    Returns:
        str: The line written.
    """
    canvas = _canvas_ref() if _canvas_ref else None
    mw = getattr(canvas, "parent", None) if canvas is not None else None
    mem = process_memory_mb()
    mem_txt = f"{mem:,.0f} MB" if mem is not None else "unknown"
    if mw is None:
        line = f"Memory: app {mem_txt} [{reason}]"
    else:
        s = canvas_snapshot(mw, canvas)
        line = (f"Memory: app {mem_txt} | main window {s['main']:,} particles "
                f"({s['derived']:,} with mass fields) | canvas {s['nodes']} nodes hold "
                f"{s['held']:,} particles ({s['copies']:,} copies), {s['figures']} figure windows "
                f"[{reason}]")
    _itk_log.info(line)
    return line


def _flush():
    reasons = list(dict.fromkeys(_pending))
    _pending.clear()
    report("; ".join(reasons[-3:]))


def schedule(reason):
    """Take a reading a moment from now; actions in quick succession share one.

    Args:
        reason (str): What triggered the reading.
    """
    global _timer
    _pending.append(reason)
    try:
        from PySide6.QtCore import QTimer
        if _timer is None:
            _timer = QTimer()
            _timer.setSingleShot(True)
            _timer.timeout.connect(_flush)
        _timer.start(DELAY_MS)
    except Exception:
        _itk_log.debug("Could not schedule a memory reading", exc_info=True)


def on_action(action_type, description):
    """User-action listener: schedule a reading after canvas actions.

    Args:
        action_type (str): Action category.
        description (str): Action text.
    """
    if _canvas_ref is None or action_type not in _WATCHED_ACTIONS:
        return
    schedule(f"{action_type}: {description}"[:80])


def watch_canvas(canvas_dialog):
    """Follow a canvas dialog: readings after its actions, and one right away.

    Args:
        canvas_dialog: The canvas dialog; held weakly.
    """
    global _canvas_ref
    _canvas_ref = weakref.ref(canvas_dialog)
    try:
        from tools.logging_utils import logging_manager
        ual = logging_manager.get_user_action_logger()
        if ual is not None:
            ual.add_listener(on_action)
    except Exception:
        _itk_log.debug("Could not follow canvas actions", exc_info=True)
    schedule("canvas opened")
