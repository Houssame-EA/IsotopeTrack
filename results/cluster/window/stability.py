"""How sure the number of clusters is, and how stable each cluster is, both shown in the tabs of the window."""

from __future__ import annotations

import numpy as np
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from results.cluster import eta
from results.cluster.best_k import REPEATS
from results.cluster.groups import stability_said
from results.cluster.metrics import DEFAULT_METRICS, METRIC_REGISTRY
from results.cluster.sample_figures import draw_stability
from results.cluster.window.figure_tools import SafeFigureCanvas
from results.cluster.window.workers import BootstrapWorker, StabilityWorker
from results.figures.base.export import export_figure

STABILITY_NOT_TESTED = ("Click “↻ Stability” after “② Cluster”. The particles are drawn again many times and put into groups again. "
                        "Groups that come back each time are real, the others may be chance.")


class StabilityPart:
    """The two checks that repeat the clustering on drawn particles."""

    def _run_bootstrap(self):
        """Launch the K-stability bootstrap on a background worker thread.

        Validates inputs, filters to bootstrap-safe metrics and non-SOM
        algorithms, then starts a :class:`BootstrapWorker`. Results are
        applied on the main thread in :meth:`_on_bootstrap_done`, so the UI
        stays responsive and the high-resolution progress bar animates smoothly
        across resamples. The toolbar button toggles to a Stop control that
        requests cooperative cancellation from the worker.
        """
        if self.final_results:
            self._persist_results_to_node()
        if getattr(self, '_bootstrap_worker', None) is not None \
                and self._bootstrap_worker.isRunning():
            return

        if self.fitter.matrix is None or not self.eval_results:
            QMessageBox.information(
                self, "Bootstrap K",
                "Run ① Evaluate K first — bootstrap reuses that data matrix.")
            return

        data = self.fitter.matrix
        cfg = self.node.config
        n_boot = int(cfg.get('bootstrap_n', REPEATS))
        seed = int(cfg.get('bootstrap_seed', 42))
        n_rows = len(data)
        if n_rows < 10:
            QMessageBox.information(
                self, "Bootstrap K",
                "Too few particles for a meaningful bootstrap.")
            return

        enabled_algos = [a for a in cfg.get(
            'enabled_algorithms', ['K-Means', 'Hierarchical', 'DBSCAN'])
            if a != 'SOM']
        if not enabled_algos:
            QMessageBox.information(
                self, "Bootstrap K",
                "Bootstrap needs at least one non-SOM algorithm enabled.")
            return

        enabled_metrics = cfg.get('enabled_metrics', list(DEFAULT_METRICS))
        bootstrap_metrics = [
            m for m in enabled_metrics
            if m in METRIC_REGISTRY and METRIC_REGISTRY[m]['bootstrap_safe']]
        if not bootstrap_metrics:
            QMessageBox.information(
                self, "Bootstrap K",
                "None of the enabled metrics are bootstrap-safe. Enable a "
                "cheaper index (e.g. Silhouette, S_Dbw, Xie-Beni) to bootstrap.")
            return

        self.fitter.arm_stop(raises=False)
        self.bs_btn.setEnabled(False)
        self.stab_btn.setEnabled(False)
        per_pass = self.fitter.eval_seconds(enabled_algos, bootstrap_metrics,
                                      n_rows, include_prepare=False)
        self._start_job("↻ Bootstrap K", per_pass * n_boot, show_detail=False,
                        message=f"0/{n_boot}")
        self.eval_btn.setEnabled(False)
        self.cluster_btn.setEnabled(False)
        self.status.setText(f"Bootstrapping K stability (n={n_boot})…")

        worker = BootstrapWorker(self, data, enabled_algos,
                                  bootstrap_metrics, n_boot, seed)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_bootstrap_done)
        worker.failed.connect(self._on_bootstrap_failed)
        worker.finished.connect(self._on_bootstrap_thread_finished)
        self._bootstrap_worker = worker
        worker.start()

    def _on_bootstrap_done(self, payload):
        """Apply bootstrap stability results on the main thread.

        Args:
            payload (dict): Bundle from :class:`BootstrapWorker` with the
                aggregated ``stability`` dict, the raw ``results`` distribution,
                a ``cancelled`` flag, and the completed / requested counts.
        """
        self.bootstrap_results = payload.get('results', {})
        self.bootstrap_stability = payload.get('stability', {})
        self._show_why()
        self._update_metric_picks_ui()
        self._refresh_eval_plot()

        completed = payload.get('completed', 0)
        n_boot = payload.get('n_boot', 0)
        if payload.get('cancelled'):
            self.status.setText(
                f"Bootstrap stopped after {completed} iterations — "
                f"stability shown is partial.")
        elif self.bootstrap_stability:
            bits = [
                f"{m}: K={s['mode_k']} ({s['mode_frac']:.0%})"
                for m, s in self.bootstrap_stability.items()]
            self.status.setText(
                f"Bootstrap done (n={n_boot}) — " + " · ".join(bits))
        else:
            self.status.setText(
                "Bootstrap done — no metric could pick K consistently.")

    def _on_bootstrap_failed(self, message):
        """Report a bootstrap-worker failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        QMessageBox.critical(self, "Error", f"Bootstrap failed:\n{message}")
        self.status.setText("Bootstrap failed")

    def _on_bootstrap_thread_finished(self):
        """Restore the toolbar and progress state after the worker terminates."""
        self.bs_btn.setEnabled(True)
        self.stab_btn.setEnabled(bool(self.final_results))
        self._end_job("↻ Bootstrap K")
        self._after_stop()
        self.eval_btn.setEnabled(True)
        self.cluster_btn.setEnabled(True)
        self._bootstrap_worker = None

    def _cancel_bootstrap(self):
        """Request the running bootstrap worker to stop after the current pass."""
        if self.final_results:
            self._persist_results_to_node()
        worker = getattr(self, '_bootstrap_worker', None)
        if worker is not None and worker.isRunning():
            worker.cancel()
            self.status.setText("Cancelling bootstrap…")

    def _run_stability(self):
        """Launch the assignment-stability bootstrap on a worker thread.

        Requires a completed ② Cluster run. The selected algorithm is refit
        at the same K on ``bootstrap_n`` resamples; per-cluster Jaccard and
        per-particle stability scores are shown in the tab "Are the groups stable?" when done.
        """
        if getattr(self, '_stability_worker', None) is not None \
                and self._stability_worker.isRunning():
            return
        algo = (self.optimal_algo
                if self.optimal_algo in self.final_results
                else next(iter(self.final_results), None))
        if not algo or self.fitter.matrix is None:
            QMessageBox.information(
                self, "Stability",
                "Run ② Cluster first — stability refits the final model.")
            return
        if algo == 'SOM':
            QMessageBox.information(
                self, "Stability",
                "Stability bootstrap is not supported for SOM.")
            return
        labels = self.final_results[algo].get('labels')
        if labels is None or len(labels) != len(self.fitter.matrix):
            QMessageBox.information(
                self, "Stability", "No labels available — re-run ② Cluster.")
            return
        cfg = self.node.config
        n_boot = int(cfg.get('bootstrap_n', REPEATS))
        seed = int(cfg.get('bootstrap_seed', 42))
        sel_k = int(self.final_results[algo].get('n_clusters')
                    or cfg.get('min_clusters', 2))

        self.fitter.arm_stop(raises=False)
        self.stab_btn.setEnabled(False)
        self.bs_btn.setEnabled(False)
        self._start_job("↻ Stability",
                        n_boot * eta.predict(algo, len(self.fitter.matrix)),
                        show_detail=False, message=f"0/{n_boot}")
        self.eval_btn.setEnabled(False)
        self.cluster_btn.setEnabled(False)
        self.status.setText(
            f"Bootstrapping assignment stability (n={n_boot})…")

        worker = StabilityWorker(self, self.fitter.matrix, algo,
                                  sel_k, labels, n_boot, seed)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_stability_done)
        worker.failed.connect(self._on_stability_failed)
        worker.finished.connect(self._on_stability_thread_finished)
        self._stability_worker = worker
        worker.start()

    def _cancel_stability(self):
        """Request cooperative cancellation of the stability worker."""
        if getattr(self, '_stability_worker', None) is not None:
            self._stability_worker.cancel()
            self.status.setText("Stopping stability bootstrap…")

    def _on_stability_done(self, payload):
        """Store stability results, persist them, and show the tab.

        Args:
            payload (dict): Bundle from :class:`StabilityWorker` with
                ``cluster_jaccard``, ``particle_stability``, ``algo``,
                ``n_boot`` and a ``cancelled`` flag.
        """
        self.cluster_stability = payload
        self._persist_results_to_node()
        ps = np.asarray(payload.get('particle_stability', []))
        cj = payload.get('cluster_jaccard', {})
        if ps.size and cj:
            n_stable = sum(1 for v in cj.values() if v >= 0.85)
            prefix = ("Stability stopped early"
                      if payload.get('cancelled') else "Stability done")
            self.status.setText(
                f"{prefix} (B={payload.get('n_boot', 0)}) — "
                f"{n_stable}/{len(cj)} clusters ≥ 0.85 Jaccard · "
                f"mean particle stability {ps.mean():.0%}")
            self._show_stability()
            self.tabs.setCurrentIndex(self.stable_tab_idx)
        else:
            self.status.setText("Stability done — no results to display.")

    def _on_stability_failed(self, message):
        """Report a stability-worker failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        QMessageBox.critical(self, "Error", f"Stability failed:\n{message}")
        self.status.setText("Stability failed")

    def _on_stability_thread_finished(self):
        """Restore the toolbar and progress state after the worker exits."""
        self.stab_btn.setEnabled(True)
        self.bs_btn.setEnabled(bool(self.eval_results))
        self._end_job("↻ Stability")
        self._after_stop()
        self.eval_btn.setEnabled(True)
        self.cluster_btn.setEnabled(True)
        self._stability_worker = None

    def _build_stability_tab(self):
        """The tab that shows whether the groups come back when the data are drawn again."""
        tab = QWidget()
        column = QVBoxLayout(tab)
        column.setContentsMargins(8, 6, 8, 8)
        row = QHBoxLayout()
        self.stable_label = QLabel()
        self.stable_label.setObjectName("summary")
        self.stable_label.setWordWrap(True)
        self.stable_label.setTextFormat(Qt.RichText)
        row.addWidget(self.stable_label, 1)
        self.stable_save = self._small_button("Save picture…", "Save the figure as PNG, PDF or SVG",
                                              lambda: export_figure(self.stable_fig, self, "stability"))
        row.addWidget(self.stable_save, 0, Qt.AlignTop)
        column.addLayout(row)
        self.stable_fig = Figure(figsize=(12, 7), dpi=110, tight_layout=True)
        self.stable_canvas = SafeFigureCanvas(self.stable_fig)
        column.addWidget(self.stable_canvas, 1)
        self.stable_empty = QWidget()
        column.addWidget(self.stable_empty, 1)
        self.stable_tab_idx = self.tabs.addTab(tab, "④ Are the groups stable?")
        self._show_stability()

    def _show_stability(self):
        """Write and draw the result of the last test, or how to start one."""
        known = bool((self.cluster_stability or {}).get("cluster_jaccard"))
        for part, shown in ((self.stable_canvas, known), (self.stable_save, known), (self.stable_empty, not known)):
            part.setVisible(shown)
        if not known:
            self.stable_label.setText(STABILITY_NOT_TESTED)
            return
        names = {group.cluster: group.name for group in self.groups}
        first, rest = stability_said(self.cluster_stability, names)
        self.stable_label.setText(f"<b>{first}</b> {rest}")
        draw_stability(self.stable_fig, self.cluster_stability, self.node.config, names)
        self.stable_canvas.draw_idle()
