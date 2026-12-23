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

from core.model import ParticleTable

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
    """Particles a canvas node holds: what reached it and its batch data."""
    data = getattr(node, "input_data", None)
    held = [data.get("particle_data") if isinstance(data, dict) else None,
            getattr(node, "batch_particle_data", None)]
    return [particles for particles in held if isinstance(particles, (list, ParticleTable))]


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
    for particles in spd.values():
        main += len(particles or ())
        if isinstance(particles, ParticleTable):
            own.add(id(particles))
            if "element_mass_fg" in particles.fields:
                derived += int(particles.rows_having("element_mass_fg").sum())
            continue
        for p in particles or ():
            own.add(id(p))
            derived += "element_mass_fg" in p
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
            if isinstance(plist, ParticleTable):
                snap["copies"] += 0 if id(plist) in own else len(plist)
            else:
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


SAMPLE_CATEGORIES = ("signals", "unselected isotopes", "spectrum", "peaks", "particles", "other")
"""Categories of a sample's memory, in the order they are reported."""

_FIELD_CATEGORY = {
    ("signals", "time"): "signals",
    ("signals", "channels"): "signals",
    ("signals", "session_reserve"): "unselected isotopes",
    ("signals", "reserve_masses"): "unselected isotopes",
    ("signals", "raw_spectrum"): "spectrum",
    ("signals", "isobaric_backup"): "signals",
    ("detection", "peaks"): "peaks",
    ("detection", "saturation_filtered_peaks"): "peaks",
    ("detection", "saturation_filtered_multi"): "peaks",
    ("particles", "particles"): "particles",
    ("particles", "results"): "particles",
}

SAMPLE_LIMIT = 200
"""Items measured in a large dict; the rest are estimated from them."""

LIST_LIMIT = 25
"""Items measured in a large list, spread over its length. The long lists are
particles and peaks, whose items resemble each other."""


def estimate_size(obj, seen=None, sample_limit=SAMPLE_LIMIT):
    """Approximate bytes held by *obj* and what it contains.

    Arrays count their data exactly: a view (an array loaded from a project
    is one) counts its header plus, once, the buffer that holds its data. In a
    dict with more than *sample_limit* items, or a list, tuple or set with more
    than :data:`LIST_LIMIT`, only that many are measured and the result is
    scaled to the full length, so millions of particles are measured in a
    moment. Objects reached twice are counted once.

    Args:
        obj: Object to measure.
        seen (set | None): Ids already counted.
        sample_limit (int): Items measured per dict. A limit above
            :data:`SAMPLE_LIMIT` applies to lists too.

    Returns:
        int: Approximate size in bytes.
    """
    import numpy as np
    seen = set() if seen is None else seen
    if id(obj) in seen:
        return 0
    seen.add(id(obj))
    if isinstance(obj, np.ndarray):
        return _array_size(obj, seen)
    if isinstance(obj, ParticleTable):
        return obj.nbytes()
    size = sys.getsizeof(obj)
    if isinstance(obj, dict) or (hasattr(obj, "items") and hasattr(obj, "keys") and not isinstance(obj, type)):
        items = list(obj.items())
        part = items[:sample_limit]
        inner = sum(estimate_size(k, seen, sample_limit) + estimate_size(v, seen, sample_limit)
                    for k, v in part)
        return size + (inner * len(items) // len(part) if part else 0)
    if isinstance(obj, (list, tuple, set, frozenset)):
        items = obj if isinstance(obj, (list, tuple)) else list(obj)
        limit = sample_limit if sample_limit > SAMPLE_LIMIT else min(LIST_LIMIT, sample_limit)
        part = items[::-(-len(items) // limit) or 1]
        inner = sum(estimate_size(x, seen, sample_limit) for x in part)
        return size + (inner * len(items) // len(part) if part else 0)
    return size


def _array_size(arr, seen):
    """Bytes of an array: its own header, plus the buffer holding its data once.

    numpy counts an array's data in ``sys.getsizeof`` only when the array owns
    it. A view's data lives in its base, followed here down to the object that
    owns the memory: another array, a ``bytes`` or ``bytearray``, a
    ``memoryview`` or a memory map.
    """
    import mmap

    import numpy as np
    if arr.base is None:
        return sys.getsizeof(arr)
    owner = arr.base
    while isinstance(owner, np.ndarray) and owner.base is not None:
        owner = owner.base
    size = sys.getsizeof(arr)
    if id(owner) in seen:
        return size
    seen.add(id(owner))
    if isinstance(owner, np.ndarray):
        return size + sys.getsizeof(owner)
    if isinstance(owner, memoryview):
        return size + owner.nbytes
    if isinstance(owner, mmap.mmap):
        return size + len(owner)
    return size + sys.getsizeof(owner)


def sample_memory(store):
    """Memory of every sample, split into :data:`SAMPLE_CATEGORIES`.

    Args:
        store: A :class:`core.model.SampleStore`.

    Returns:
        dict[str, dict[str, int]]: ``{sample: {category: bytes}}``.
    """
    from dataclasses import fields

    from core.model import UNSET
    out = {}
    for name in store:
        sample = store[name]
        seen = set()
        sizes = dict.fromkeys(SAMPLE_CATEGORIES, 0)
        for part_name, part in (("info", sample.info), ("signals", sample.signals),
                                ("detection", sample.detection), ("particles", sample.particles)):
            for f in fields(part):
                value = getattr(part, f.name)
                if value is UNSET or isinstance(value, bool):
                    continue
                category = _FIELD_CATEGORY.get((part_name, f.name), "other")
                sizes[category] += estimate_size(value, seen)
        out[name] = sizes
    return out


def report_samples(main_window, reason=""):
    """Write the memory of the samples to the log, compared with the whole app.

    Two lines: the total per category with what the rest of the app uses, and
    the largest samples.

    Args:
        main_window: Main window with a ``samples`` store.
        reason (str): What triggered the reading.

    Returns:
        list[str]: The lines written.
    """
    store = getattr(main_window, "samples", None)
    if store is None:
        return []
    per_sample = sample_memory(store)
    totals = dict.fromkeys(SAMPLE_CATEGORIES, 0)
    for sizes in per_sample.values():
        for k, v in sizes.items():
            totals[k] += v
    all_samples = sum(totals.values())
    app = process_memory_mb()
    mb = 1e6
    parts = ", ".join(f"{k} {v / mb:,.0f} MB" for k, v in totals.items() if v)
    rest = f", rest of the app {app - all_samples / mb:,.0f} MB" if app is not None else ""
    app_txt = f"app {app:,.0f} MB" if app is not None else "app unknown"
    first = (f"Sample memory: {app_txt} | {len(per_sample)} samples {all_samples / mb:,.0f} MB "
             f"({parts}){rest} [{reason}]")
    biggest = sorted(per_sample.items(), key=lambda kv: -sum(kv[1].values()))[:5]
    top = "; ".join(
        f"{name} {sum(s.values()) / mb:,.0f} MB ("
        + ", ".join(f"{k} {v / mb:,.0f}" for k, v in s.items() if v >= mb / 2) + ")"
        for name, s in biggest)
    second = f"Largest samples: {top}" if top else "Largest samples: none"
    _itk_log.info(first)
    _itk_log.info(second)
    return [first, second]
