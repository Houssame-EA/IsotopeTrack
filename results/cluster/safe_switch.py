"""Memory guard for clustering: switch an algorithm to a sampled run when it cannot fit.

Before ② Cluster fits anything, each enabled algorithm's peak memory is
estimated for the particle count about to be clustered and compared with the
memory the computer has free at that moment. An algorithm that would not fit is
offered a safe version: it is fitted on the largest random sample that fits,
and every other particle takes the cluster of its nearest sampled particle. The
user decides in :class:`SafeSwitchDialog` before anything runs.

The memory models come from measuring the app's own ``_run_algo`` with default
settings on synthetic spICP-ToF-MS compositions (54 elements, CLR), 2,000 to
128,000 particles, in a fresh process per fit (``logs/bench_cluster_scaling.py``,
Apple M5 Max, Python 3.13):

* Hierarchical holds the condensed distance matrix twice: 8.5 bytes x n²,
  identical from 16,000 to 64,000 particles (33.2 GB at 64,000).
* Spectral with a dense affinity (``rbf``) builds an n x n affinity and its
  Laplacian: 35-39 bytes x n² measured, 40 used.
* DBSCAN stores every particle's neighbourhood, so its memory follows the
  number of neighbour pairs within ``eps``: about 24 bytes per pair (23.9 at
  32,000, 24.1 at 64,000, 22.6 at 128,000). The pairs depend on the data and
  on ``eps``, so they are counted on a 5,000-particle sample of the data being
  clustered and scaled by (n / 5,000)², which matched the full count within 2%.
* Birch and Mean Shift grow with power laws fitted to the same runs.

Every other algorithm stayed below 40 MB at 128,000 particles and is never
switched for memory.
"""

import ctypes
import ctypes.util
import logging
import os
import sys

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

_log = logging.getLogger("IsotopeTrack.results.cluster.safe_switch")

MEMORY_BUDGET_FRACTION = 0.8
SAMPLE_SEED = 42
PROBE_SIZE = 5000
MIN_FIT = 1000
QUADRATIC_BYTES = {"Hierarchical": 8.5, "Spectral": 40.0}
DBSCAN_BYTES_PER_PAIR = 24.0
POWER_LAWS = {
    "Birch": (128000, 1917.4 * 2**20, 1.38),
    "Mean Shift": (32000, 858.6 * 2**20, 0.90),
}
SPARSE_SPECTRAL_AFFINITIES = ("nearest_neighbors", "precomputed_nearest_neighbors")


class _VmStatistics64(ctypes.Structure):
    """``struct vm_statistics64`` from ``<mach/vm_statistics.h>``."""

    _fields_ = [
        ("free_count", ctypes.c_uint32),
        ("active_count", ctypes.c_uint32),
        ("inactive_count", ctypes.c_uint32),
        ("wire_count", ctypes.c_uint32),
        ("zero_fill_count", ctypes.c_uint64),
        ("reactivations", ctypes.c_uint64),
        ("pageins", ctypes.c_uint64),
        ("pageouts", ctypes.c_uint64),
        ("faults", ctypes.c_uint64),
        ("cow_faults", ctypes.c_uint64),
        ("lookups", ctypes.c_uint64),
        ("hits", ctypes.c_uint64),
        ("purges", ctypes.c_uint64),
        ("purgeable_count", ctypes.c_uint32),
        ("speculative_count", ctypes.c_uint32),
        ("decompressions", ctypes.c_uint64),
        ("compressions", ctypes.c_uint64),
        ("swapins", ctypes.c_uint64),
        ("swapouts", ctypes.c_uint64),
        ("compressor_page_count", ctypes.c_uint32),
        ("throttled_count", ctypes.c_uint32),
        ("external_page_count", ctypes.c_uint32),
        ("internal_page_count", ctypes.c_uint32),
        ("total_uncompressed_pages_in_compressor", ctypes.c_uint64),
    ]


def _macos_available():
    """Free plus inactive memory, as Activity Monitor and psutil count it."""
    lib = ctypes.CDLL(ctypes.util.find_library("System") or "/usr/lib/libSystem.B.dylib")
    lib.mach_host_self.restype = ctypes.c_uint32
    lib.host_statistics64.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p,
                                      ctypes.POINTER(ctypes.c_uint32)]
    lib.host_statistics64.restype = ctypes.c_int
    info = _VmStatistics64()
    count = ctypes.c_uint32(ctypes.sizeof(info) // 4)
    host_vm_info64 = 4
    kr = lib.host_statistics64(lib.mach_host_self(), host_vm_info64,
                               ctypes.byref(info), ctypes.byref(count))
    if kr != 0:
        raise OSError(f"host_statistics64 returned {kr}")
    page = os.sysconf("SC_PAGE_SIZE")
    return (int(info.free_count) + int(info.inactive_count)) * page


def _linux_available():
    """``MemAvailable`` from ``/proc/meminfo``."""
    with open("/proc/meminfo", encoding="ascii") as fh:
        for line in fh:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    raise OSError("MemAvailable not found")


def _windows_available():
    """``ullAvailPhys`` from ``GlobalMemoryStatusEx``."""
    class _MemoryStatusEx(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    return int(status.ullAvailPhys)


def available_memory_bytes():
    """Return the memory free for new work right now, in bytes, or None.

    Returns:
        int | None: Available bytes, or None when the platform cannot say;
        the guard is then skipped rather than guessed.
    """
    try:
        if sys.platform == "darwin":
            return _macos_available()
        if sys.platform.startswith("linux"):
            return _linux_available()
        if sys.platform == "win32":
            return _windows_available()
    except Exception:
        _log.exception("Could not read the available memory")
    return None


def _neighbour_pairs(data, eps, metric, size):
    """Count neighbour pairs within ``eps`` on a random sample of ``size`` rows.

    Args:
        data (np.ndarray): Matrix being clustered.
        eps (float): DBSCAN radius.
        metric (str): DBSCAN metric.
        size (int): Sample size.

    Returns:
        int: Pairs, each particle counted as its own neighbour as DBSCAN does.
    """
    from sklearn.neighbors import NearestNeighbors
    rng = np.random.default_rng(SAMPLE_SEED)
    idx = rng.choice(len(data), size, replace=False)
    sample = np.asarray(data, float)[idx]
    nn = NearestNeighbors(radius=float(eps), metric=metric).fit(sample)
    total = 0
    for start in range(0, size, 1000):
        hoods = nn.radius_neighbors(sample[start:start + 1000], return_distance=False)
        total += int(sum(len(h) for h in hoods))
    return total


def memory_model(algo, n, cfg, data=None, dbscan_metric="euclidean"):
    """Return a function giving ``algo``'s peak bytes for a particle count, or None.

    Args:
        algo (str): Algorithm name as the app uses it.
        n (int): Particles about to be clustered.
        cfg (dict): Node configuration.
        data (np.ndarray | None): The matrix, needed for DBSCAN's pair count.
        dbscan_metric (str): DBSCAN's normalised metric.

    Returns:
        callable | None: ``bytes(n)``, or None when memory is not a concern.
    """
    if algo == "Hierarchical":
        c = QUADRATIC_BYTES["Hierarchical"]
        return lambda m: c * float(m) ** 2
    if algo == "Spectral":
        if str(cfg.get("spectral_affinity", "rbf")) in SPARSE_SPECTRAL_AFFINITIES:
            return None
        c = QUADRATIC_BYTES["Spectral"]
        return lambda m: c * float(m) ** 2
    if algo == "DBSCAN" and data is not None and n > PROBE_SIZE:
        pairs = _neighbour_pairs(data, cfg.get("dbscan_eps", 0.5), dbscan_metric, PROBE_SIZE)
        per_n2 = DBSCAN_BYTES_PER_PAIR * pairs / float(PROBE_SIZE) ** 2
        return lambda m: per_n2 * float(m) ** 2
    if algo in POWER_LAWS:
        n0, b0, p = POWER_LAWS[algo]
        return lambda m: b0 * (float(m) / n0) ** p
    return None


def _largest_fit(model, n, budget):
    """Largest particle count whose estimated memory stays within ``budget``."""
    lo, hi = 1, n
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if model(mid) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return max(min(MIN_FIT, n), lo)


def plan(algos, data, cfg, dbscan_metric="euclidean"):
    """List the algorithms that cannot fit in memory, with their safe sample size.

    Args:
        algos (list[str]): Enabled algorithms.
        data (np.ndarray): Prepared matrix about to be clustered.
        cfg (dict): Node configuration.
        dbscan_metric (str): DBSCAN's normalised metric.

    Returns:
        list[dict]: One entry per algorithm to switch, with ``algo``, ``n``,
        ``need`` and ``budget`` (bytes), ``available`` (bytes) and ``n_fit``.
        Empty when everything fits or the free memory cannot be read.
    """
    available = available_memory_bytes()
    if available is None:
        return []
    budget = available * MEMORY_BUDGET_FRACTION
    n = int(len(data))
    _log.info("Memory guard: %s free, budget %s, %d particles",
              format_bytes(available), format_bytes(budget), n)
    out = []
    for algo in algos:
        try:
            model = memory_model(algo, n, cfg, data, dbscan_metric)
        except Exception:
            _log.exception("Could not estimate the memory of %s", algo)
            continue
        if model is None:
            continue
        need = model(n)
        if need <= budget:
            continue
        out.append({"algo": algo, "n": n, "need": float(need), "budget": float(budget),
                    "available": float(available), "n_fit": int(_largest_fit(model, n, budget))})
    return out


def sample_and_assign(fit, data, n_fit, metric="euclidean"):
    """Fit on a random sample, then give every other particle its nearest sampled particle's cluster.

    Args:
        fit (callable): ``fit(sample_matrix) -> labels`` running the chosen algorithm.
        data (np.ndarray): Full matrix.
        n_fit (int): Sample size.
        metric (str): Distance used to find the nearest sampled particle.

    Returns:
        tuple: ``(labels, sample_index)``, or ``(None, None)`` when the fit failed.
    """
    from sklearn.neighbors import NearestNeighbors
    data = np.asarray(data, float)
    n = len(data)
    rng = np.random.default_rng(SAMPLE_SEED)
    idx = np.sort(rng.choice(n, int(n_fit), replace=False))
    labels_s = fit(data[idx])
    if labels_s is None:
        return None, None
    labels_s = np.asarray(labels_s, int)
    labels = np.empty(n, dtype=int)
    labels[idx] = labels_s
    rest = np.setdiff1d(np.arange(n), idx, assume_unique=True)
    if len(rest):
        nn = NearestNeighbors(n_neighbors=1, algorithm="brute", metric=metric).fit(data[idx])
        _, nearest = nn.kneighbors(data[rest])
        labels[rest] = labels_s[nearest[:, 0]]
    return labels, idx


def format_bytes(b):
    """Human-readable size, for example ``'347 GB'`` or ``'8.2 GB'``."""
    gb = float(b) / 2**30
    if gb >= 10:
        return f"{gb:,.0f} GB"
    if gb >= 1:
        return f"{gb:.1f} GB"
    return f"{float(b) / 2**20:,.0f} MB"


def describe(entry):
    """One-line summary of a switch, for the status bar and the logs."""
    return (f"{entry['algo']} ran on {entry['n_fit']:,} sampled particles of "
            f"{entry['n']:,} (full run needed about {format_bytes(entry['need'])})")


def methods_sentence(entry):
    """Sentence for the methods paragraph describing a sampled run."""
    return (f"Because a full {entry['algo']} run on {entry['n']:,} particles needed "
            f"about {format_bytes(entry['need'])} of memory, more than was available, "
            f"{entry['algo']} was fitted on a random sample of {entry['n_fit']:,} "
            f"particles (seed = {SAMPLE_SEED}) and every remaining particle was "
            f"assigned the cluster of its nearest sampled particle in the "
            f"clustering space.")


class SafeSwitchDialog(QDialog):
    """Ask before running algorithms that cannot fit in memory on a sample."""

    def __init__(self, parent, entries, palette=None):
        """Build the notice.

        Args:
            parent (QWidget | None): Parent widget.
            entries (list[dict]): Output of :func:`plan`.
            palette: The app's theme palette, or None for Qt defaults.
        """
        super().__init__(parent)
        self.setWindowTitle("Not enough memory for some algorithms")
        self.setModal(True)
        self.setMinimumWidth(620)
        n = entries[0]["n"]
        available = entries[0]["available"]
        budget = entries[0]["budget"]

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(6)
        title = QLabel(f"Large dataset: {n:,} particles")
        title.setObjectName("ssTitle")
        lay.addWidget(title)
        sub = QLabel(f"Free memory now: {format_bytes(available)} · "
                     f"clustering may use up to {format_bytes(budget)} "
                     f"({MEMORY_BUDGET_FRACTION:.0%})")
        sub.setObjectName("ssMuted")
        lay.addWidget(sub)
        lay.addSpacing(8)

        rows = QWidget()
        grid = QGridLayout(rows)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        for r, e in enumerate(entries):
            name = QLabel(e["algo"])
            name.setObjectName("ssAlgo")
            detail = QLabel(
                f"Needs about {format_bytes(e['need'])}, more than the "
                f"{format_bytes(e['budget'])} available. Switches to: clustering "
                f"{e['n_fit']:,} randomly sampled particles, then giving every "
                f"other particle the cluster of its nearest sampled particle.")
            detail.setWordWrap(True)
            detail.setObjectName("ssText")
            tag = QLabel("switched")
            tag.setObjectName("ssTag")
            tag.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
            name.setAlignment(Qt.AlignmentFlag.AlignTop)
            grid.addWidget(name, r, 0)
            grid.addWidget(detail, r, 1)
            grid.addWidget(tag, r, 2)
        grid.setColumnStretch(1, 1)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName("ssLine")
        lay.addWidget(line)
        lay.addWidget(rows)

        note = QLabel("Other enabled algorithms run normally on all particles. "
                      "Sampled results approximate a full run; the status bar "
                      "and the methods paragraph say so.")
        note.setWordWrap(True)
        note.setObjectName("ssMuted")
        lay.addSpacing(6)
        lay.addWidget(note)
        lay.addSpacing(8)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        run = QPushButton("Run with switches")
        run.setObjectName("ssPrimary")
        run.setDefault(True)
        run.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(run)
        lay.addLayout(buttons)
        if palette is not None:
            self.setStyleSheet(self._style(palette))

    @staticmethod
    def _style(p):
        """Stylesheet built from the app's theme palette."""
        return f"""
            QDialog {{ background: {p.bg_secondary}; }}
            QLabel {{ color: {p.text_primary}; font-size: 13px; }}
            QLabel#ssTitle {{ font-size: 16px; font-weight: 600; }}
            QLabel#ssMuted {{ color: {p.text_secondary}; font-size: 12px; }}
            QLabel#ssAlgo {{ font-weight: 600; }}
            QLabel#ssText {{ color: {p.text_secondary}; }}
            QLabel#ssTag {{ color: {p.warning}; font-weight: 600; }}
            QFrame#ssLine {{ color: {p.border}; background: {p.border}; max-height: 1px; border: none; }}
            QPushButton {{ padding: 6px 16px; border-radius: 6px; border: 1px solid {p.border};
                           background: {p.bg_primary}; color: {p.text_primary}; }}
            QPushButton:hover {{ background: {p.bg_hover}; }}
            QPushButton#ssPrimary {{ background: {p.accent}; color: {p.text_inverse}; border: none; }}
            QPushButton#ssPrimary:hover {{ background: {p.accent_hover}; }}
        """
