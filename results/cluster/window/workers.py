"""The clustering steps that run in the background."""

from __future__ import annotations

import logging
import threading

import numpy as np
from PySide6.QtCore import QThread, Signal

from results.cluster import safe_switch
from results.cluster.helper import StopRequested

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.workers')


PROGRESS_RESOLUTION = 1000


class ClusterWorker(QThread):
    """Background worker that runs the clustering pipeline off the UI thread.

    The worker performs the expensive, CPU-bound stages — data preparation,
    fitting every enabled algorithm, and characterisation — without blocking
    the GUI.  Progress and results are delivered back to the main thread via
    signals; the dialog connects to these and does all drawing on the main
    thread, since matplotlib/Qt widgets are not thread-safe.

    Signals:
        progressed (int, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with a results payload dict.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)
    decision_needed = Signal(object)
    cancelled = Signal()

    def __init__(self, dialog, sel_k, elements, data, enabled, parent=None, plan=None):
        super().__init__(parent)
        self._dlg = dialog
        self._sel_k = sel_k
        self._elements = elements
        self._data = data
        self._enabled = enabled
        self._plan = list(plan or [])

    def _at(self, stage, fallback):
        """Percent of the run done when ``stage`` starts, weighted by its expected time.

        Args:
            stage (str): ``prepare``, an algorithm name or ``characterise``.
            fallback (float): Percent to use when the stage is not in the plan.

        Returns:
            float: Percent complete.
        """
        names = [k for k, _ in self._plan]
        if stage not in names:
            return fallback
        total = sum(w for _, w in self._plan) or 1.0
        before = sum(w for _, w in self._plan[:names.index(stage)])
        return 100.0 * before / total
        self._decision_event = threading.Event()
        self._decision = False

    def answer(self, accepted):
        """Deliver the user's choice from the memory notice to the waiting run.

        Args:
            accepted (bool): True to run with the switches, False to cancel.
        """
        self._decision = bool(accepted)
        self._decision_event.set()

    def _ask(self, entries):
        """Pause until the user answers the memory notice.

        Returns:
            bool | None: The answer, or None when the dialog is closing.
        """
        self.decision_needed.emit(entries)
        while not self._decision_event.wait(0.2):
            if self.isInterruptionRequested():
                return None
        return self._decision

    def run(self):
        """Execute the pipeline on the worker thread, its fits in the helper process."""
        self._dlg.fitter.run_with_helper(self._run)

    def _run(self):
        """The clustering pipeline itself."""
        try:
            dlg = self._dlg
            data = self._data
            if data is None:
                self.progressed.emit(self._at('prepare', 10), "Preparing data…")
                data = dlg.fitter.prepare(self._elements)
            if data is None:
                self.failed.emit("No data available after preparation.")
                return

            elements_eff = dlg.fitter.kept_elements or self._elements

            first = self._enabled[0] if self._enabled else None
            self.progressed.emit(self._at(first, 15), "Checking memory…")
            entries = dlg.fitter.memory_plan(self._enabled, data)
            if entries:
                accepted = self._ask(entries)
                if accepted is None:
                    return
                if not accepted:
                    self.cancelled.emit()
                    return
            switches = {e['algo']: e for e in entries}

            final_results = {}
            n_algos = max(len(self._enabled), 1)
            for i, algo in enumerate(self._enabled):
                dlg.fitter.check_stop()
                pct = self._at(algo, 20 + int(50 * i / n_algos))
                switch = switches.get(algo)
                if switch is not None:
                    self.progressed.emit(
                        pct, f"Fitting {algo} on {switch['n_fit']:,} "
                             f"sampled particles…")
                    labels, _ = safe_switch.sample_and_assign(
                        lambda x, a=algo: dlg.fitter.run_algo(a, self._sel_k, x),
                        data, switch['n_fit'],
                        metric=dlg.fitter.assign_metric(algo))
                    _itk_log.info("Memory guard: %s", safe_switch.describe(switch))
                else:
                    self.progressed.emit(pct, f"Fitting {algo}…")
                    if algo == 'SOM':
                        labels = dlg.fitter.som_where_stoppable(
                            self._sel_k, data, dlg.node.config,
                        )
                    else:
                        labels = dlg.fitter.run_algo(algo, self._sel_k, data)
                if labels is not None:
                    final_results[algo] = {
                        'labels': labels,
                        'n_clusters': len(np.unique(labels[labels >= 0])),
                        'n_noise': int(np.sum(labels == -1)),
                    }
                    if switch is not None:
                        final_results[algo]['sampled'] = dict(switch)
                    if (algo == 'Gaussian Mixture'
                            and getattr(dlg.fitter, 'gmm', None) is not None):
                        proba = dlg.fitter.gmm.predict_proba(data)
                        thr = float(dlg.node.config.get(
                            'gmm_ambiguous_threshold', 0.7))
                        max_p = proba.max(axis=1)
                        final_results[algo]['proba'] = proba
                        final_results[algo]['max_proba'] = max_p
                        final_results[algo]['ambiguous'] = int(
                            (max_p < thr).sum())

            dlg.fitter.check_stop()
            dlg.final_results = final_results
            self.progressed.emit(self._at('characterise', 75), "Characterising clusters…")
            dlg._characterise(elements_eff)

            self.progressed.emit(99, "Rendering…")
            self.done.emit({
                'data': data,
                'elements_eff': elements_eff,
                'sel_k': self._sel_k,
            })
        except StopRequested:
            _itk_log.info("② Cluster stopped by the user")
        except Exception as exc: 
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))


class EvalWorker(QThread):
    """Background worker that runs K-evaluation off the UI thread.

    Mirrors :class:`ClusterWorker` but for the ① Evaluate K step: it prepares
    the data and runs the (potentially slow) multi-K, multi-algorithm scoring
    sweep — plus the per-sample sweep for multi-sample input — without freezing
    the GUI.  All widget updates happen on the main thread in the dialog's
    ``_on_eval_done`` handler.

    Signals:
        progressed (int, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with a results payload dict.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, dialog, elements, parent=None):
        super().__init__(parent)
        self._dlg = dialog
        self._elements = elements

    def run(self):
        """Run the job with its own helper process, so Stop ends it at once."""
        self._dlg.fitter.run_with_helper(self._run)

    def _run(self):
        """Run preparation and K-evaluation, emitting progress and results."""
        try:
            dlg = self._dlg
            self.progressed.emit(5.0, "Preparing data…")
            data = dlg.fitter.prepare(self._elements)
            if data is None or len(data) < 2:
                self.failed.emit("Insufficient data for clustering.")
                return

            multi = dlg.fitter.is_multi()
            pooled_span = (10.0, 55.0) if multi else (10.0, 90.0)

            def _pooled_progress(frac):
                lo, hi = pooled_span
                self.progressed.emit(lo + (hi - lo) * frac,
                                     "Scoring cluster counts…")

            eval_results = dlg.fitter.evaluate(
                data, collect_som=True, progress_cb=_pooled_progress)

            if multi:
                self.progressed.emit(58.0, "Scoring per sample…")
                per_sample_eval, per_sample_optk = dlg.fitter.evaluate_per_sample(data)
            else:
                per_sample_eval, per_sample_optk = {}, {}

            self.progressed.emit(95.0, "Selecting optimal K…")
            self.done.emit({
                'data': data,
                'eval_results': eval_results,
                'per_sample_eval': per_sample_eval,
                'per_sample_optk': per_sample_optk,
            })
        except StopRequested:
            _itk_log.info("① Evaluate K stopped by the user")
        except Exception as exc: 
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))


class BootstrapWorker(QThread):
    """Background worker that runs the K-stability bootstrap off the UI thread.

    For each of ``n_boot`` resamples drawn with replacement from the prepared
    data matrix, the full evaluation pipeline is rerun and the per-metric
    optimal K is recorded. Aggregating across resamples yields, per metric, the
    most-frequently selected K and the fraction of resamples that agreed — a
    direct, non-parametric measure of how stable each metric's K choice is to
    sampling variation. This is the bootstrap-stability assessment recommended
    for cluster-validity selection by Ikotun, Habyarimana & Ezugwu
    (*Heliyon* 11, 2025, e41953) and follows the classic non-parametric
    bootstrap of Efron & Tibshirani (*An Introduction to the Bootstrap*,
    Chapman & Hall, 1993).

    Running this on a :class:`QThread` (rather than a ``processEvents`` loop on
    the GUI thread) keeps the interface fully responsive and lets the user
    cancel cleanly via a thread-safe flag. Only bootstrap-safe metrics are
    evaluated, so expensive O(n^2) indices are skipped automatically.

    Signals:
        progressed (float, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with
            ``{'stability': {...}, 'results': {...}, 'cancelled': bool,
            'completed': int, 'n_boot': int}``.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, dialog, data, enabled_algos, bootstrap_metrics,
                 n_boot, seed, parent=None):
        super().__init__(parent)
        self._dlg = dialog
        self._data = data
        self._enabled_algos = enabled_algos
        self._metrics = bootstrap_metrics
        self._n_boot = n_boot
        self._seed = seed
        self._cancel = False

    def cancel(self):
        """Request cancellation; the loop stops after the current resample."""
        self._cancel = True

    def run(self):
        """Run the job with its own helper process, so Stop ends it at once."""
        self._dlg.fitter.run_with_helper(self._run)

    def _run(self):
        """Execute the bootstrap loop on the worker thread and emit results."""
        try:
            dlg = self._dlg
            data = self._data
            rng = np.random.default_rng(self._seed)
            n_rows = len(data)
            tally = {m: [] for m in self._metrics}

            completed = 0
            for b in range(self._n_boot):
                if self._cancel:
                    break
                idx = rng.integers(0, n_rows, size=n_rows)
                data_b = data[idx]
                try:
                    eb = dlg.fitter.evaluate(
                        data_b, enabled_algos=self._enabled_algos,
                        enabled_metrics=self._metrics, collect_som=False)
                    picks = dlg.fitter.pick_per_metric(eb)
                except StopRequested:
                    break
                except Exception:
                    _itk_log.exception("Handled exception in run")
                    picks = {}
                for metric, k in picks.items():
                    if metric in tally:
                        tally[metric].append(k)
                completed = b + 1
                self.progressed.emit(
                    100.0 * completed / self._n_boot,
                    f"Bootstrapping K stability ({completed}/{self._n_boot})…")

            results = {m: list(v) for m, v in tally.items() if v}
            stability = {}
            for metric, ks in results.items():
                counter = {}
                for k in ks:
                    counter[k] = counter.get(k, 0) + 1
                mode_k = sorted(counter.items(),
                                key=lambda kv: (-kv[1], kv[0]))[0][0]
                stability[metric] = {
                    'mode_k': int(mode_k),
                    'mode_frac': float(counter[mode_k] / len(ks)),
                    'distribution': counter,
                    'n': len(ks),
                }

            self.done.emit({
                'stability': stability,
                'results': results,
                'cancelled': self._cancel,
                'completed': completed,
                'n_boot': self._n_boot,
            })
        except Exception as exc: 
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))


class StabilityWorker(QThread):
    """Background worker computing bootstrap assignment stability.

    Implements the cluster-wise stability assessment of Hennig (2007): the
    selected algorithm is refit at the selected K on ``n_boot`` bootstrap
    resamples of the prepared data matrix. For every reference cluster the
    best-matching bootstrap cluster is found in each resample and their
    Jaccard coefficient recorded; the mean over resamples is that cluster's
    stability (>= 0.85 highly stable, < 0.5 "dissolved"). Simultaneously a
    per-particle score is accumulated: the fraction of resamples containing
    the particle in which its bootstrap cluster mapped back to its reference
    cluster — a consensus measure of how trustworthy each individual
    assignment is.

    References:
        C. Hennig, "Cluster-wise assessment of cluster stability,"
        *Comput. Stat. Data Anal.* 52(1), 2007, 258-271,
        doi:10.1016/j.csda.2006.11.025.

    Signals:
        progressed (float, str): Percent complete (0-100) and a status message.
        done (object): Emitted on success with ``{'algo', 'n_boot',
            'cluster_jaccard', 'particle_stability', 'cancelled'}``.
        failed (str): Emitted on error with the exception message.
    """

    progressed = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, dialog, data, algo, sel_k, ref_labels,
                 n_boot, seed, parent=None):
        super().__init__(parent)
        self._dlg = dialog
        self._data = data
        self._algo = algo
        self._sel_k = sel_k
        self._ref = np.asarray(ref_labels)
        self._n_boot = n_boot
        self._seed = seed
        self._cancel = False

    def cancel(self):
        """Request cancellation; the loop stops after the current resample."""
        self._cancel = True

    def run(self):
        """Run the job with its own helper process, so Stop ends it at once."""
        self._dlg.fitter.run_with_helper(self._run)

    def _run(self):
        """Execute the stability bootstrap loop and emit aggregated results."""
        try:
            dlg = self._dlg
            data = self._data
            ref = self._ref
            n = len(data)
            rng = np.random.default_rng(self._seed)
            cids = sorted(int(c) for c in np.unique(ref) if c >= 0)
            jaccard = {c: [] for c in cids}
            hits = np.zeros(n, dtype=np.float64)
            seen = np.zeros(n, dtype=np.float64)
            completed = 0

            for b in range(self._n_boot):
                if self._cancel:
                    break
                self.progressed.emit(
                    100.0 * b / self._n_boot,
                    f"Stability resample {b + 1}/{self._n_boot}…")
                idx = rng.integers(0, n, n)
                u = np.unique(idx)
                if len(u) < 10:
                    continue
                try:
                    lb = dlg.fitter.run_algo(self._algo, self._sel_k, data[u])
                except StopRequested:
                    break
                if lb is None:
                    continue
                lb = np.asarray(lb)
                ref_u = ref[u]
                bcids = [int(c) for c in np.unique(lb) if c >= 0]
                if not bcids:
                    continue

                mapping = {}
                for c in bcids:
                    mc = lb == c
                    overlaps = [(int(np.sum(mc & (ref_u == r))), r)
                                for r in cids]
                    mapping[c] = max(overlaps)[1]

                for r in cids:
                    mr = ref_u == r
                    if not mr.any():
                        continue
                    best = 0.0
                    for c in bcids:
                        mc = lb == c
                        union = int(np.sum(mr | mc))
                        if union:
                            best = max(best,
                                       int(np.sum(mr & mc)) / union)
                    jaccard[r].append(best)

                mapped = np.array([mapping.get(int(v), -9) for v in lb])
                valid = lb >= 0
                seen[u] += valid
                hits[u] += valid & (mapped == ref_u)
                completed += 1

            particle = hits / np.maximum(seen, 1.0)
            payload = {
                'algo': self._algo,
                'n_boot': completed,
                'cluster_jaccard': {
                    c: float(np.mean(v)) for c, v in jaccard.items() if v},
                'particle_stability': particle,
                'particle_n_sampled': seen,
                'cancelled': self._cancel,
            }
            self.done.emit(payload)
        except Exception as exc:
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))
