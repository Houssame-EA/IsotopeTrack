"""Running the clustering, with the button or while the number of clusters is dragged."""

from __future__ import annotations

import logging

import numpy as np
from PySide6.QtWidgets import QDialog, QMessageBox
from sklearn.cluster import KMeans

from results.cluster import eta, safe_switch
from results.cluster.names import write_cluster_names
from results.cluster.output import TWO_MOST_COMMON, USUAL
from results.cluster.window.workers import ClusterWorker
from tools.theme import theme

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.clustering')


class ClusteringPart:
    """The clustering step and the slider with the number of clusters."""

    def _run_clustering(self):
        """Launch the clustering pipeline on a background worker thread.

        Validates the selected K, prepares the cached data reference, disables
        the trigger button, and starts a :class:`ClusterWorker`.  All drawing
        happens later on the main thread in :meth:`_on_cluster_done` as the
        worker's signals arrive, so the UI never freezes during computation.
        """
        k_text = self.k_combo.currentText()
        sel_k = int(k_text) if k_text else self.optimal_k
        if not sel_k:
            return
        if getattr(self, '_cluster_worker', None) is not None \
                and self._cluster_worker.isRunning():
            return

        elements = self.fitter.elements()
        enabled = self.node.config.get('enabled_algorithms',
                                       ['K-Means', 'Hierarchical', 'DBSCAN'])

        self.status.setText(f"Clustering with K={sel_k}…")
        plan = eta.cluster_plan(enabled, self.fitter.particle_count(),
                                self.node.config.get('dim_reduction', 'None'),
                                prepare=self.fitter.matrix is None)
        self.fitter.arm_stop(raises=True)
        self._start_job("② Cluster", eta.plan_seconds(plan), message="Starting…")
        self.cluster_btn.setEnabled(False)

        worker = ClusterWorker(self, sel_k, elements,
                                self.fitter.matrix, enabled, plan=plan)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_cluster_done)
        worker.failed.connect(self._on_cluster_failed)
        worker.decision_needed.connect(self._on_cluster_decision)
        worker.cancelled.connect(self._on_cluster_cancelled)
        worker.finished.connect(self._on_cluster_thread_finished)
        self._cluster_worker = worker
        worker.start()

    def _on_cluster_decision(self, entries):
        """Show the memory notice and pass the answer back to the waiting worker.

        Args:
            entries (list[dict]): Algorithms that cannot fit, from the plan.
        """
        worker = getattr(self, '_cluster_worker', None)
        palette = theme.palette
        self.status.setText("Some algorithms need more memory than is free")
        dlg = safe_switch.SafeSwitchDialog(self, entries, palette)
        accepted = dlg.exec() == QDialog.DialogCode.Accepted
        if worker is not None:
            worker.answer(accepted)

    def _on_cluster_cancelled(self):
        """Report that the user cancelled at the memory notice."""
        self.status.setText("Clustering cancelled")

    def _on_cluster_progress(self, pct, message):
        """Update the progress bar and status text from worker signals.

        Args:
            pct (float): Percent complete (0-100); fractional values are
                rendered at one-decimal resolution.
            message (str): Status message to display.
        """
        job = getattr(self, '_job', None)
        if job is not None:
            job.report(max(0.0, min(100.0, float(pct))) / 100.0, message)
        self._refresh_bar()
        self.status.setText(message)

    def _on_cluster_done(self, payload):
        """Finalise clustering results on the main thread and draw all figures.

        Args:
            payload (dict): Result bundle from the worker containing ``data``,
                ``elements_eff`` and ``sel_k``.
        """
        try:
            data = payload['data']
            elements_eff = payload['elements_eff']
            sel_k = payload['sel_k']
            self.fitter.matrix = data

            _lt = getattr(self, '_live_tab', None)
            if _lt is not None:
                _lt.arm()

            self.node.config['_sample_arr'] = self.fitter.samples
            self.node.config['_sample_names'] = (
                list(np.unique(self.fitter.samples))
                if self.fitter.samples is not None else [])
            self.node.config['_elements_filtered'] = list(
                self.fitter.kept_elements or elements_eff or [])
            self._stamp_fit(data, sel_k)

            self._elements_cache = elements_eff

            prev_sel = list(self.node.config.get(
                'overview_selected_elements', []))
            self.node.config['overview_selected_elements'] = [
                e for e in prev_sel if e in elements_eff
            ]

            self.ov_algo.blockSignals(True)
            self.ov_algo.clear()
            for a in self.characterisation:
                self.ov_algo.addItem(a)
            if self.optimal_algo and self.optimal_algo in self.characterisation:
                self.ov_algo.setCurrentText(self.optimal_algo)
            self.ov_algo.blockSignals(False)
            self.given_names = {}
            self.cluster_stability = {}
            if self.node.config.get('output_names') == TWO_MOST_COMMON:
                self.node.config['output_names'] = USUAL
                self._fill_name_modes()
            self._draw_overview()
            self._redraw_overview_figure()

            self.export_btn.setEnabled(True)
            self.methods_btn.setEnabled(True)
            self.stab_btn.setEnabled(True)
            self._set_progress(100.0)
            gmm_fr = self.final_results.get('Gaussian Mixture', {})
            if 'ambiguous' in gmm_fr:
                thr = float(self.node.config.get(
                    'gmm_ambiguous_threshold', 0.7))
                self.status.setText(
                    f"Clustering complete — K={sel_k} — GMM: "
                    f"{gmm_fr['ambiguous']} ambiguous particles "
                    f"(max membership < {thr:.0%})")
            else:
                self.status.setText(f"Clustering complete — K={sel_k}")
            sampled = [fr['sampled'] for fr in self.final_results.values()
                       if isinstance(fr, dict) and fr.get('sampled')]
            if sampled:
                self.status.setText(
                    self.status.text() + " — "
                    + "; ".join(safe_switch.describe(e) for e in sampled))
            self._persist_results_to_node(sel_k, new_fit=True)


        except Exception as e:
            QMessageBox.critical(self, "Error", f"Rendering failed:\n{e}")
            self.status.setText("Clustering failed")

    def _stamp_fit(self, data, sel_k):
        """Record what this clustering run fitted, so other tabs can reuse it.

        The ③ Clusters tab shows the same clustering as ② Cluster. Without a
        stamp it has no way to tell that the result already on hand answers its
        own question, so it refits from scratch every time it is opened. The
        stamp carries a fingerprint per algorithm plus the identity of the
        particle set, and the tab adopts these labels only when both match
        exactly.

        Never raises: a missing stamp only costs the other tab a refit.

        Args:
            data (np.ndarray): The prepared matrix that was clustered.
            sel_k (int): The cluster count that was used.
        """
        try:
            from results.cluster.live import fit_fingerprint, index_signature
        except Exception:
            try:
                from .live import fit_fingerprint, index_signature
            except Exception:
                _itk_log.exception("Handled exception importing the fit stamp")
                return
        try:
            cfg = self.node.config
            dr = cfg.get('dim_reduction', 'None')
            arr = np.asarray(data)
            cfg['_fit_stamp'] = {
                'index_sig': index_signature(self.fitter.rows),
                'k': int(sel_k),
                'fit_dims': int(arr.shape[1]) if arr.ndim == 2 else None,
                'fit_space': ('scaled features' if dr in (None, 'None')
                              else f'{dr} space'),
                'fingerprints': {
                    algo: fit_fingerprint(cfg, algo, sel_k)
                    for algo in (self.final_results or {})
                },
            }
        except Exception:
            _itk_log.exception("Handled exception stamping the fit")

    def _on_cluster_failed(self, message):
        """Report a worker-thread failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        QMessageBox.critical(self, "Error", f"Clustering failed:\n{message}")
        self.status.setText("Clustering failed")

    def _on_cluster_thread_finished(self):
        """Clean up after the worker thread terminates (success or failure)."""
        self._end_job("② Cluster")
        self._after_stop()
        self.cluster_btn.setEnabled(True)
        self._cluster_worker = None
        backend = getattr(getattr(self, '_live_tab', None), 'backend', None)
        if backend is not None:
            backend.host_run_ended()

    def _characterise(self, elements):
        """Describe the clusters of the last clustering and name them.

        Args:
            elements (list[str]): Elements to describe, in order.
        """
        if not self.final_results:
            return
        self.characterisation = self.fitter.describe(self.final_results, elements)
        self._rebuild_display_labels()

    def _rebuild_display_labels(self):
        """Name the clusters again, after a clustering or a display setting."""
        write_cluster_names(self.characterisation, self.node.config)

    def _update_live_k_availability(self):
        """Enable or disable the Live checkbox based on the current algorithm.

        Called when eval finishes or the algorithm changes.  When live mode is
        not supported, the checkbox is unchecked and disabled with an
        explanatory tooltip so the user understands why.
        """
        ok = self.fitter.live_k_supported()
        self.live_k_check.setEnabled(ok)
        if not ok:
            self.live_k_check.setChecked(False)
            enabled = self.node.config.get('enabled_algorithms', [])
            if len(enabled) != 1:
                self.live_k_check.setToolTip(
                    "Live K needs exactly one algorithm selected.")
            else:
                self.live_k_check.setToolTip(
                    f"{enabled[0]} is too slow for live K — use the Cluster "
                    f"button.\nLive K supports Hierarchical and K-Means.")
        else:
            self.live_k_check.setToolTip(
                "Re-cluster live as you drag K.\n"
                "Hierarchical recuts its tree instantly; K-Means refits fast.")

    def _on_k_combo_changed(self, text):
        """Sync the slider to the combo when the combo changes.

        Args:
            text (str): New combo text (the selected K as a string).
        """
        if not text:
            return
        try:
            k = int(text)
        except ValueError:
            _itk_log.exception("Handled exception in _on_k_combo_changed")
            return
        if self.k_slider.value() != k:
            self.k_slider.blockSignals(True)
            self.k_slider.setValue(k)
            self.k_slider.blockSignals(False)
        self.node.config['live_k'] = k
        self._sync_live_tab()

    def _on_k_slider_changed(self, k):
        """Sync the combo to the slider and, if live mode is on, schedule a recut.

        Args:
            k (int): New K value from the slider.
        """
        txt = str(k)
        if self.k_combo.currentText() != txt:
            self.k_combo.blockSignals(True)
            idx = self.k_combo.findText(txt)
            if idx >= 0:
                self.k_combo.setCurrentIndex(idx)
            self.k_combo.blockSignals(False)
        self.node.config['live_k'] = k
        self._sync_live_tab()
        if (self.live_k_check.isChecked()
                and self.fitter.live_k_supported()
                and self.fitter.matrix is not None):
            self.status.setText(f"K = {k} …")
            self._live_k_timer.start()

    def _do_live_k(self):
        """Recompute clustering for the current slider K on the main thread.

        Debounced via ``_live_k_timer``.  Hierarchical uses a cached linkage
        tree and recuts with ``fcluster`` (near-instant); K-Means does a fast
        refit.  Both are quick enough to run inline without freezing the UI, so
        no worker thread is needed here — that keeps the animation snappy.
        """
        if self.fitter.matrix is None or not self.fitter.live_k_supported():
            return
        if getattr(self, '_cluster_worker', None) is not None \
                and self._cluster_worker.isRunning():
            self._live_k_timer.start()
            return

        k = self.k_slider.value()
        data = self.fitter.matrix
        algo = self.node.config['enabled_algorithms'][0]
        cfg = self.node.config

        try:
            if algo == 'Hierarchical':
                labels = self.fitter.recut_tree(data, k, cfg)
            else:
                labels = KMeans(
                    n_clusters=k, random_state=42,
                    n_init=cfg.get('kmeans_n_init', 10),
                    max_iter=cfg.get('kmeans_max_iter', 300),
                ).fit_predict(data)

            self.final_results = {algo: {
                'labels': labels,
                'n_clusters': len(np.unique(labels[labels >= 0])),
                'n_noise': int(np.sum(labels == -1)),
            }}
            self._characterise(self._elements_cache or self.fitter.elements())

            self.ov_algo.blockSignals(True)
            self.ov_algo.clear()
            for a in self.characterisation:
                self.ov_algo.addItem(a)
            self.ov_algo.blockSignals(False)
            self._draw_overview()

            n_cl = self.final_results[algo]['n_clusters']
            self.status.setText(f"Live K = {k}  →  {n_cl} clusters")
        except Exception as e:
            _itk_log.exception("Handled exception in _do_live_k")
            self.status.setText(f"Live K failed: {e}")
