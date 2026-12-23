"""Time estimates for clustering work, shown in the one clustering progress bar.

Before a run, the time comes from curves measured on the app's own code:
``logs/bench_cluster_scaling.py`` (every algorithm with default settings,
2,000 to 128,000 synthetic spICP-ToF-MS compositions, 54 elements, CLR,
Python 3.13, results in ``logs/cluster_scaling_results_py313.csv``) and the
``[TIMING]`` lines the app logged for t-SNE and UMAP on real data. Each curve is
``seconds = t_ref * (n / n_ref) ** b``, fitted on the runs of 16,000 particles
and more where there were at least two.

Real data and settings rarely match the benchmark, so every finished fit
teaches a correction factor for its algorithm (:func:`learn`), kept between
sessions. While a run is going, the pace of the work already done takes over
from the prediction (:class:`Progress`).

Two curves are not measured and are only starting points until the app has
learned them: Spectral (one benchmark size, 2,000 particles, quadratic growth
assumed) and the silhouette score of ① Evaluate K (quadratic in particles).
"""

import json
import logging
import math
import re
import threading
import time

_log = logging.getLogger("IsotopeTrack.results.cluster.eta")

CURVES = {
    "K-Means": (128000, 0.273, 0.56),
    "MiniBatch K-Means": (128000, 0.064, 0.29),
    "Birch": (128000, 3.612, 1.36),
    "Gaussian Mixture": (128000, 0.618, 0.85),
    "SOM": (128000, 0.529, 0.82),
    "HDBSCAN": (128000, 145.833, 1.97),
    "DBSCAN": (128000, 6.801, 1.68),
    "OPTICS": (128000, 694.924, 1.95),
    "Mean Shift": (32000, 291.241, 1.65),
    "Hierarchical": (64000, 30.252, 2.02),
    "Spectral": (2000, 361.543, 2.0),
    "reduce:t-SNE": (35327, 267.0, 1.38),
    "reduce:UMAP": (35327, 22.0, 0.38),
    "reduce:PCA": (35327, 0.2, 1.0),
    "display:t-SNE": (5711, 7.5, 1.0),
    "display:UMAP": (35327, 57.0, 1.0),
    "display:PCA": (35327, 0.1, 1.0),
    "metric:silhouette_scores": (35000, 12.0, 2.0),
}
DEFAULT_CURVE = (10000, 0.5, 1.0)
DEFAULT_METRIC_CURVE = (35000, 0.05, 1.0)
SETTINGS_KEY = "cluster/eta_factors"
LEARN_RATE = 0.5
FACTOR_LIMITS = (0.02, 50.0)
MIN_PACE_SECONDS = 1.5
MIN_PACE_FRACTION = 0.02

_factors = None
_lock = threading.Lock()


def _settings():
    """Return the app's QSettings, or None outside a Qt application."""
    try:
        from PySide6.QtCore import QSettings
        return QSettings("IsotopeTrack", "IsotopeTrack")
    except Exception:
        _log.exception("Handled exception opening the settings")
        return None


def _load():
    """Return the learned correction factors, reading them once from settings."""
    global _factors
    if _factors is None:
        _factors = {}
        s = _settings()
        if s is not None:
            try:
                raw = s.value(SETTINGS_KEY, "")
                if raw:
                    _factors = {k: float(v) for k, v in json.loads(raw).items()}
            except Exception:
                _log.exception("Handled exception reading the learned clustering times")
    return _factors


def _save():
    """Write the learned correction factors back to settings."""
    s = _settings()
    if s is not None:
        try:
            s.setValue(SETTINGS_KEY, json.dumps(_factors))
        except Exception:
            _log.exception("Handled exception saving the learned clustering times")


def curve_seconds(key, n):
    """Seconds the benchmark curve predicts for ``key`` on ``n`` particles.

    Args:
        key (str): Algorithm name, or ``reduce:``/``display:``/``metric:`` key.
        n (int): Number of particles.

    Returns:
        float: Predicted seconds, before any learned correction.
    """
    default = DEFAULT_METRIC_CURVE if key.startswith("metric:") else DEFAULT_CURVE
    n_ref, t_ref, b = CURVES.get(key, default)
    return t_ref * (max(int(n), 1) / n_ref) ** b


def predict(key, n):
    """Seconds expected for ``key`` on ``n`` particles, with the learned correction.

    Args:
        key (str): Algorithm name, or ``reduce:``/``display:``/``metric:`` key.
        n (int): Number of particles.

    Returns:
        float: Predicted seconds.
    """
    if not n:
        return 0.0
    with _lock:
        f = _load().get(key, 1.0)
    return curve_seconds(key, n) * f


def learn(key, n, seconds):
    """Teach the estimate how long ``key`` really took on ``n`` particles.

    Very short fits say little about long ones and are ignored. The factor
    moves halfway towards the new ratio each time, in log space, so one odd run
    cannot throw the estimate far off.

    Args:
        key (str): Algorithm name, or ``reduce:``/``display:``/``metric:`` key.
        n (int): Number of particles.
        seconds (float): Measured duration.
    """
    if not n or seconds < 0.2:
        return
    expected = curve_seconds(key, n)
    if expected <= 0:
        return
    lo, hi = FACTOR_LIMITS
    ratio = min(max(seconds / expected, lo), hi)
    with _lock:
        factors = _load()
        old = factors.get(key)
        new = ratio if old is None else math.exp(
            (1 - LEARN_RATE) * math.log(old) + LEARN_RATE * math.log(ratio))
        factors[key] = round(new, 4)
        _save()


def cluster_plan(algos, n, dim_reduction="None", prepare=True):
    """Stages of a ② Cluster run with the seconds each is expected to take.

    Args:
        algos (list[str]): Enabled algorithms, in run order.
        n (int): Number of particles.
        dim_reduction (str): ``None``, ``PCA``, ``t-SNE`` or ``UMAP``.
        prepare (bool): Whether the data still has to be prepared.

    Returns:
        list[tuple[str, float]]: ``(stage, seconds)``; stages are
        ``prepare``, each algorithm name and ``characterise``.
    """
    plan = []
    if prepare:
        red = predict("reduce:" + dim_reduction, n) if dim_reduction not in (None, "", "None") else 0.0
        plan.append(("prepare", red + 0.05))
    fits = [(a, max(predict(a, n), 0.02)) for a in algos]
    plan.extend(fits)
    plan.append(("characterise", 0.3 + 0.05 * sum(s for _, s in fits)))
    return plan


def plan_seconds(plan):
    """Total seconds of a plan from :func:`cluster_plan`."""
    return sum(s for _, s in plan)


def _short(seconds):
    """Round a remaining time to a step that does not flicker."""
    if seconds < 60:
        return int(5 * math.ceil(seconds / 5))
    if seconds < 600:
        return int(10 * math.ceil(seconds / 10))
    return int(60 * math.ceil(seconds / 60))


def clock_text(seconds):
    """Elapsed time as ``m:ss`` or ``h:mm:ss``."""
    s = int(max(seconds, 0))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def left_text(seconds):
    """Remaining time as shown in the bar, for example ``about 0:40 left``."""
    s = _short(max(seconds, 1))
    if s < 600:
        return f"about {clock_text(s)} left"
    h, m = divmod(s // 60, 60)
    return f"about {h} h {m:02d} min left" if h else f"about {m} min left"


def rough_text(seconds):
    """A duration said before anything runs, for example ``about 1 min``."""
    if seconds < 10:
        return "a few seconds"
    if seconds < 50:
        return f"about {_short(seconds)} s"
    m = int(round(seconds / 60))
    if m < 90:
        return f"about {max(m, 1)} min"
    h, m = divmod(m, 60)
    return f"about {h} h {m:02d} min"


_COUNT = re.compile(r"(\d+)\s*/\s*(\d+)")


class Progress:
    """One running job: what it is, how far it got and how long is left.

    The work done is a fraction from 0 to 1, reported by the job. The time
    left blends the prediction made before the start with the pace of the work
    done so far, trusting the pace more as the job advances. The pace is taken
    at the last report and counts down from there, so a long step does not make
    the time left grow; once it runs out, the bar says the job is taking
    longer than expected. A job that
    reports its progress in coarse steps, such as one long fit, still shows a
    moving bar: the bar follows the elapsed share of the expected time.

    Args:
        label (str): What is running, for example ``"② Cluster"``.
        prior (float or None): Seconds expected before the start.
        show_detail (bool): Show the job's messages, such as ``Fitting
            HDBSCAN``; jobs whose messages only repeat a count leave it off.
        clock (callable): Time source, replaceable in tests.
    """

    def __init__(self, label, prior=None, show_detail=True, clock=time.monotonic):
        self.label = label
        self.prior = prior if prior and prior > 0 else None
        self.show_detail = show_detail
        self._clock = clock
        self._t0 = clock()
        self.done = 0.0
        self._t_done = 0.0
        self.detail = ""
        self.count = None
        self._shown = 0.0

    def elapsed(self):
        """Seconds since the job started."""
        return self._clock() - self._t0

    def report(self, fraction, message=None, count=None):
        """Record the job's own progress and message.

        Args:
            fraction (float): Work done, 0 to 1.
            message (str or None): The job's status message; None keeps the
                last one. An ``a/b`` in it is read as a count when no count
                is given.
            count (tuple or None): ``(done, total)`` to show instead of a
                percentage.
        """
        fraction = min(max(float(fraction), 0.0), 1.0)
        if fraction > self.done:
            self.done = fraction
            self._t_done = self.elapsed()
        if message is None:
            return
        text = message.strip().rstrip("…").rstrip(".").strip()
        if count is None:
            m = _COUNT.search(text)
            if m:
                count = (int(m.group(1)), int(m.group(2)))
        self.count = count
        if self.show_detail:
            text = _COUNT.sub("", text).replace("()", "").strip(" —-·")
            self.detail = text

    def remaining(self):
        """Seconds left, ``None`` while there is nothing to go on, or ``-1`` past the prediction."""
        e = self.elapsed()
        f = self.done
        t = self._t_done
        pace = None
        if f >= MIN_PACE_FRACTION and t >= MIN_PACE_SECONDS and f < 1:
            pace = t / f * (1 - f) - (e - t)
        if self.prior is None:
            if pace is None:
                return None
            return pace if pace > 0 else -1
        prior_left = self.prior - e
        if pace is None:
            return prior_left if prior_left > 0 else -1
        w = min(1.0, 3 * f)
        left = w * pace + (1 - w) * prior_left
        return left if left > 0 else -1

    def fraction(self):
        """Share of the bar to fill, never going backwards."""
        left = self.remaining()
        e = self.elapsed()
        by_time = 0.0
        if left is not None and left > 0:
            by_time = e / (e + left)
        elif left == -1:
            by_time = 0.99
        self._shown = max(self._shown, min(max(self.done, by_time), 0.99 if self.done < 1 else 1.0))
        return self._shown

    def text(self):
        """The bar's one line: what · done · elapsed · time left."""
        parts = [self.label]
        if self.detail:
            parts.append(self.detail)
        frac = self.fraction()
        parts.append(f"{self.count[0]} / {self.count[1]}" if self.count else f"{int(frac * 100)}%")
        parts.append(clock_text(self.elapsed()))
        left = self.remaining()
        if left is None:
            parts.append("estimating…")
        elif left == -1:
            parts.append("longer than expected")
        else:
            parts.append(left_text(left))
        return " · ".join(parts)
