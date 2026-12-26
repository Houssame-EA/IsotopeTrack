"""The window that tries many clusterings at once."""

from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from results.cluster import eta
from results.cluster.metrics import METRIC_REGISTRY
from results.cluster.prep import dr_params_str, non_default_dr_params
from results.cluster.sweep.fit import (
    SWEEP_SEED,
    Preprocessor,
    make_host_som_runner,
    run_algorithm,
)
from results.cluster.sweep.known_samples import EXTERNAL_METRICS
from results.cluster.sweep.options import ALGO_PARAM_SPECS
from results.cluster.sweep.ranking import (
    analyze_metric_trust,
    best_dr_suffix,
    borda_count_rank,
    per_cluster_silhouette,
    rank_results,
)
from results.cluster.sweep.run import SOM_QUALITY_COLS
from results.cluster.sweep.setup import SetupPart
from results.cluster.sweep.widgets import LeaderboardModel, SweepWorker
from results.particle_reader import isotope_labels
from results.utils_sort import sort_isotopes_by_mass

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.sweep.window')


class CustomClusterTestDialog(SetupPart, QDialog):
    """Configure, run, and review a custom pipeline sweep against truth.

    Setup and results are persisted on the node between openings, so closing
    and reopening the dialog keeps the data until the user clears it.
    """

    def __init__(self, host_dialog=None, particle_data=None, elements=None,
                 node=None, som_runner=None, parent=None):
        """Build the dialog and restore any saved state from the node.

        Args:
            host_dialog (QDialog or None): The owning clustering dialog.
            particle_data (list or None): Explicit particle records.
            elements (list or None): Explicit element columns.
            node (object or None): The clustering node used for persistence.
            som_runner (callable or None): Optional SOM hook.
            parent (QWidget or None): Optional parent.
        """
        super().__init__(parent or host_dialog)
        self.host = host_dialog
        self.node = node or (host_dialog.node if host_dialog else None)
        self._particle_data = particle_data
        self._elements = elements
        self._som_runner = som_runner
        self._worker = None
        self._last = None
        self._last_min_type = 1
        self._ranked = []
        self._detail_pre = None
        self._note_elements = None

        self.setWindowTitle("Everything everywhere all at once: custom cluster test")
        self.setMinimumSize(1000, 680)
        self.resize(1400, 900)
        self._build_ui()
        self._restore_state()
        self._refresh_components_note()

    def _get_particle_data(self):
        """Return particle records, resolving from the node if needed."""
        if self._particle_data is not None:
            return self._particle_data
        if self.node and getattr(self.node, 'input_data', None):
            return self.node.input_data.get('particle_data', [])
        return []

    def _get_elements(self):
        """Return element columns, resolving from the host or data."""
        if self._elements:
            return list(self._elements)
        if self.host is not None:
            kept = self.host.fitter.kept_elements or self.host._elements_cache
            if kept:
                return list(kept)
        return sort_isotopes_by_mass(isotope_labels(self._get_particle_data()))

    def _available_algorithms(self):
        """Return the algorithm keys whose cards should be shown.

        Every algorithm of :data:`ALGO_PARAM_SPECS` is offered except those flagged
        ``needs_som`` (currently ``SOM``) when no ``som_runner`` was supplied,
        since SOM cannot be fitted without the host's training routine and
        would otherwise appear as a card that always fails.

        Returns:
            list[str]: Algorithm keys to build cards for.
        """
        have_som = self._som_runner is not None
        return [n for n in ALGO_PARAM_SPECS
                if have_som or not ALGO_PARAM_SPECS[n].get('needs_som')]

    def _build_ui(self):
        """Assemble the setup and results tabs."""
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_setup_tab(), "① Setup")
        self.tabs.addTab(self._build_results_tab(), "② Results")
        root.addWidget(self.tabs)

    def _build_results_tab(self):
        """Build the results tab: leaderboard, detail panel and trust table."""
        tab = QWidget()
        v = QVBoxLayout(tab)
        top = QHBoxLayout()
        self.best_lbl = QLabel("Run a sweep to see results.")
        self.best_lbl.setWordWrap(True)
        top.addWidget(self.best_lbl, 1)
        top.addWidget(QLabel("Rank by:"))
        self.rank_combo = QComboBox()
        self.rank_combo.currentTextChanged.connect(self._repopulate_table)
        top.addWidget(self.rank_combo)
        self.run_cluster_cb = QCheckBox("Cluster now")
        self.run_cluster_cb.setChecked(True)
        self.run_boot_cb = QCheckBox("Bootstrap")
        self.run_boot_cb.setToolTip(
            "After applying, run the main K-stability bootstrap on this "
            "pipeline (prepares the data matrix first).")
        self.apply_btn = QPushButton("Apply selected")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._apply_selected)
        self.export_btn = QPushButton("Export CSV")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._export_csv)
        self.clear_btn = QPushButton("Delete data")
        self.clear_btn.clicked.connect(self._clear_data)
        top.addWidget(self.run_cluster_cb)
        top.addWidget(self.run_boot_cb)
        top.addWidget(self.apply_btn)
        top.addWidget(self.export_btn)
        top.addWidget(self.clear_btn)
        v.addLayout(top)
        self._refresh_rank_combo()

        self.table = QTableView()
        self._model = LeaderboardModel(self)
        self.table.setModel(self._model)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setResizeContentsPrecision(64)
        self.table.selectionModel().selectionChanged.connect(
            self._on_row_selected)
        v.addWidget(self.table, 3)

        v.addWidget(QLabel("<b>Selected pipeline — cluster vs truth "
                           "breakdown</b> (click a row above)"))
        self.detail_table = QTableWidget()
        v.addWidget(self.detail_table, 2)

        v.addWidget(QLabel("<b>Which metric can you trust?</b> "
                           "(internal index vs the ranking metric across the grid)"))
        self.trust_table = QTableWidget()
        v.addWidget(self.trust_table, 1)
        return tab

    def _refresh_rank_combo(self):
        """Populate the ranking dropdown with the metrics valid for the mode."""
        current = self.rank_combo.currentText()
        intl_on = [o for o, cb in self.int_boxes.items() if cb.isChecked()]
        ext_on  = [o for o, cb in self.ext_boxes.items() if cb.isChecked()]
        if self._is_unknown():
            items = list(intl_on or METRIC_REGISTRY.keys())
            if len(intl_on) >= 2:
                items = items + ['Borda (Internal)']
        else:
            items = list(EXTERNAL_METRICS.keys())
            if len(ext_on) >= 2:
                items = items + ['Borda (External)']
            if len(intl_on) >= 2:
                items = items + ['Borda (Internal)']
        self.rank_combo.blockSignals(True)
        self.rank_combo.clear()
        self.rank_combo.addItems(items)
        if current in items:
            self.rank_combo.setCurrentText(current)
        self.rank_combo.blockSignals(False)

    def _run(self):
        """Validate the setup and start the sweep worker."""
        kw = self._gather_kwargs()
        if not kw['data_types'] or not kw['scalings'] or not kw['dim_reductions']:
            QMessageBox.warning(self, "Setup",
                                "Pick at least one option on each axis.")
            return
        if not kw['algo_selections']:
            QMessageBox.warning(self, "Setup", "Select at least one algorithm.")
            return
        if self._is_unknown():
            if not kw['internal_metrics']:
                QMessageBox.warning(self, "Setup",
                                    "Select at least one internal metric.")
                return
        elif not kw['external_metrics']:
            QMessageBox.warning(self, "Setup",
                                "Select at least one external metric.")
            return
        n = self._update_estimate()
        n_red = getattr(self, '_last_reduction_count', 0)
        if n_red > 40:
            ok = QMessageBox.question(
                self, "Many embeddings",
                f"This will compute {n_red:,} separate t-SNE/UMAP/PCA "
                "embeddings before any clustering runs, which usually "
                "dominates the runtime.\n\nProceed?")
            if ok != QMessageBox.Yes:
                return
        elif n > 20000:
            ok = QMessageBox.question(
                self, "Large sweep",
                f"This will run about {n:,} fits and may take a while.\n"
                "Proceed?")
            if ok != QMessageBox.Yes:
                return
        self._last_min_type = kw['min_type_count']
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self._job = eta.Progress("Sweep", None)
        self._job.report(0.0, "Starting", count=(0, n))
        self._refresh_bar()
        self.progress_detail.setText("")
        self.progress_detail.setVisible(False)
        self._worker = SweepWorker(kw)
        self._worker.host_config = (dict(self.node.config)
                                    if self.node is not None else None)
        self._worker.progressed.connect(self._on_progress)
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _cancel(self):
        """Request cancellation of the running sweep."""
        if self._worker is not None:
            self._worker.cancel_event.set()
            self.cancel_btn.setEnabled(False)

    def _refresh_bar(self):
        """Redraw the bar from the running sweep, in the same words as the clustering window."""
        job = self._job
        if job is None:
            self.progress.setValue(0)
            self.progress.setFormat("Ready")
            return
        self.progress.setValue(int(round(job.fraction() * 1000)))
        self.progress.setFormat(job.text())

    def _on_progress(self, done, total, msg):
        """Update the progress bar from worker progress signals."""
        head, _, detail = msg.partition(' · params: ')
        if self._job is not None:
            self._job.report(done / total if total else 0.0, head,
                             count=(done, total))
        self._refresh_bar()
        self.progress.setToolTip(msg.replace(' · params: ', '\n'))
        self.progress_detail.setVisible(bool(detail))
        self.progress_detail.setText(detail)

    def _on_failed(self, msg):
        """Restore controls and report a sweep failure."""
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self._job = None
        self._refresh_bar()
        self.progress_detail.setVisible(False)
        QMessageBox.critical(self, "Sweep failed", msg)

    def _on_done(self, payload):
        """Store and display results once the sweep finishes."""
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self._job = None
        self._refresh_bar()
        self.progress_detail.setVisible(False)
        self._detail_pre = None
        if payload.get('error'):
            QMessageBox.warning(self, "No results", payload['error'])
            return
        self._last = payload
        self._last['unknown'] = self._is_unknown()
        self._show_results(payload)
        self._save_state()
        self.tabs.setCurrentIndex(1)

    def _show_results(self, payload):
        """Render the best-line summary, table and trust panel."""
        truth = payload.get('truth', {})
        counts = truth.get('counts', {})
        tsummary = ', '.join(f"{k}: {v}" for k, v in counts.items())
        results = payload.get('results', [])
        if not results:
            self.best_lbl.setText(
                f"No partition fell within the cluster-count window. "
                f"Truth groups — {tsummary}")
            return
        metric = self.rank_combo.currentText()
        self._repopulate_table()
        if not self._ranked:
            self.best_lbl.setText(
                f"No partition could be ranked. Truth groups — {tsummary}")
            return
        best = self._ranked[0]
        if metric == 'Borda (Internal)':
            score_str = f"Borda ∑ (int) = {best.get('borda_score', 0):.1f}"
        elif metric == 'Borda (External)':
            score_str = f"Borda ∑ (ext) = {best.get('borda_score', 0):.1f}"
        else:
            score_str = f"{metric} = {best.get(metric, float('nan')):.3f}"
        if payload.get('unknown'):
            self.best_lbl.setText(
                f"<b>Best pipeline ({score_str}):</b> "
                f"{best['data_type']} · {best['scaling']} · {best['dim_reduction']}"
                f"{best_dr_suffix(best)} · "
                f"{best['algorithm']} ({best['params_str']}) → "
                f"{best['n_clusters']} clusters, {best['n_noise']} noise."
                f"<br><span style='color:#64748B'>No ground truth — ranked by "
                f"internal metric only "
                f"({payload.get('completed')}/{payload.get('total')} fits)</span>")
        else:
            n_truth = max(len(counts) - 1, 0)
            self.best_lbl.setText(
                f"<b>Best pipeline ({score_str}):</b> "
                f"{best['data_type']} · {best['scaling']} · {best['dim_reduction']}"
                f"{best_dr_suffix(best)} · "
                f"{best['algorithm']} ({best['params_str']}) → "
                f"{best['n_clusters']} clusters, {best['n_noise']} noise "
                f"(you named {n_truth} components)."
                f"<br><span style='color:#64748B'>Truth groups — {tsummary} "
                f"({'cancelled, partial' if payload.get('cancelled') else 'complete'}; "
                f"{payload.get('completed')}/{payload.get('total')} fits)</span>")
        self.apply_btn.setEnabled(True)
        self.export_btn.setEnabled(True)
        self._populate_trust()

    def _repopulate_table(self):
        """Fill the leaderboard, ranked by the chosen metric, best row lit.

        Every scored pipeline is handed to the model — the sweep's full
        output stays reachable, sortable and exportable no matter how
        large the grid was.
        """
        if not self._last or not self._last.get('results'):
            self._model.clear()
            self._ranked = []
            return
        metric  = self.rank_combo.currentText()
        results = self._last['results']
        ext  = [o for o, cb in self.ext_boxes.items() if cb.isChecked()]
        intl = [o for o, cb in self.int_boxes.items() if cb.isChecked()]

        if metric == 'Borda (Internal)':
            self._ranked = borda_count_rank(results, intl, METRIC_REGISTRY)
            borda_col = 'Borda ∑ (int)'
        elif metric == 'Borda (External)':
            self._ranked = borda_count_rank(results, ext, EXTERNAL_METRICS)
            borda_col = 'Borda ∑ (ext)'
        else:
            self._ranked = rank_results(results, metric)
            borda_col = None

        cols = [('#', '_rank', 'int'),
                ('Algorithm', 'algorithm', 'text'),
                ('Data type', 'data_type', 'text'),
                ('Scaling', 'scaling', 'text'),
                ('Reduction', 'dim_reduction', 'text'),
                ('Reduction params', 'dr_params_str', 'text'),
                ('Params', 'params_str', 'text'),
                ('K', 'n_clusters', 'int'),
                ('Noise', 'n_noise', 'int')]
        cols += [(m, m, 'float') for m in ext + intl]
        cols += [(m, m, 'float') for m in SOM_QUALITY_COLS
                 if any(m in r for r in self._ranked)]
        if borda_col:
            cols.append((borda_col, 'borda_score', 'score'))
        self.table.setSortingEnabled(False)
        self._model.set_content(self._ranked, cols)
        self.table.horizontalHeader().setSortIndicator(0, Qt.AscendingOrder)
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()

    def _populate_trust(self):
        """Fill the metric-trust table for the enabled internal metrics."""
        if self._last.get('unknown'):
            self.trust_table.setRowCount(0)
            return
        intl = [o for o, cb in self.int_boxes.items() if cb.isChecked()]
        ref = self.rank_combo.currentText()
        trust = analyze_metric_trust(self._last['results'], intl, reference=ref)
        self.trust_table.setColumnCount(3)
        self.trust_table.setHorizontalHeaderLabels(
            ['Internal metric', f"{ref} of its top pick", f"Spearman vs {ref}"])
        self.trust_table.setRowCount(len(trust))
        for r, t in enumerate(trust):
            tp, sp = t['top_pick_ref'], t['spearman']
            self.trust_table.setItem(r, 0, QTableWidgetItem(t['metric']))
            self.trust_table.setItem(r, 1, QTableWidgetItem(
                '—' if tp != tp else f"{tp:.3f}"))
            self.trust_table.setItem(r, 2, QTableWidgetItem(
                '—' if sp != sp else f"{sp:.3f}"))
        self.trust_table.resizeColumnsToContents()

    def _selected_result(self):
        """Return the result dict for the currently selected table row.

        The model holds the rows in display order, so the view's row index
        is the lookup key and stays correct after any re-sort.

        Returns:
            dict or None: The selected result, or None when nothing is
                selected.
        """
        index = self.table.currentIndex()
        if not index.isValid():
            return None
        return self._model.result_at(index.row())

    def _labels_for_row(self, result):
        """Re-fit one pipeline to obtain its data matrix and cluster labels.

        Returns:
            tuple[np.ndarray or None, np.ndarray or None]: ``(data, labels)``
                where ``data`` is the preprocessed matrix the labels were
                produced on (needed for the per-cluster silhouette), or
                ``(None, None)`` on failure.
        """
        try:
            if self._detail_pre is None:
                self._detail_pre = Preprocessor(
                    self._get_particle_data(), self._get_elements(),
                    min_type_count=self._last_min_type)
            data = self._detail_pre.matrix(
                result['data_type'], result['scaling'], result['dim_reduction'])
            labels = run_algorithm(result['algorithm'], result['params'], data,
                                   som_runner=self._som_runner)
            return data, labels
        except Exception:
            _itk_log.exception("Handled exception in _labels_for_row")
            return None, None

    def _on_row_selected(self, *_args):
        """Show the cluster-vs-truth breakdown for the selected pipeline.

        Args:
            *_args: Selection payloads from the view's ``selectionChanged``
                signal; the current index is read from the view instead.
        """
        result = self._selected_result()
        if result is None or not self._last:
            return
        data, labels = self._labels_for_row(result)
        if labels is None:
            self.detail_table.setRowCount(0)
            return
        self._fill_detail_table(result, labels, data)

    def _fill_detail_table(self, result, labels, data=None):
        """Populate the detail table with per-cluster composition and quality.

        Each cluster row carries its size, its per-cluster mean silhouette (a
        tightness/separation read for that single cluster) and, in truth mode,
        its dominant truth group and the per-truth-name member counts. A final
        "missing / noise" row accounts for every particle not placed in a
        named cluster: rows the algorithm tagged as noise plus rows that were
        filtered out before clustering, so the column totals always reconcile
        with the original particle count.

        Args:
            result (dict): The selected result row.
            labels (np.ndarray): Cluster label per kept particle.
            data (np.ndarray or None): The matrix the labels came from, used
                only for the per-cluster silhouette.
        """
        truth = self._last.get('truth', {})
        names = truth.get('names', [])
        name_to_id = truth.get('name_to_id', {})
        tlabels = truth.get('labels')
        labels = np.asarray(labels)
        sil = per_cluster_silhouette(data, labels) if data is not None else {}
        clusters = sorted(c for c in set(int(x) for x in np.unique(labels)) if c >= 0)
        n_noise = int(np.sum(labels < 0))
        n_original = len(self._get_particle_data())
        n_filtered = max(n_original - len(labels), 0)
        n_missing = n_noise + n_filtered
        unknown = (self._last.get('unknown')
                   or tlabels is None or len(tlabels) != len(labels))

        def _sil_cell(c):
            """Formatted per-cluster silhouette, or em dash when undefined."""
            v = sil.get(c)
            return '—' if v is None else f"{v:.3f}"

        if unknown:
            self.detail_table.setColumnCount(3)
            self.detail_table.setHorizontalHeaderLabels(
                ['Cluster', 'Size', 'Silhouette'])
            self.detail_table.setRowCount(len(clusters) + 1)
            for r, c in enumerate(clusters):
                size = int(np.sum(labels == c))
                self.detail_table.setItem(r, 0, QTableWidgetItem(str(c)))
                self.detail_table.setItem(r, 1, QTableWidgetItem(str(size)))
                self.detail_table.setItem(r, 2, QTableWidgetItem(_sil_cell(c)))
            last = len(clusters)
            self.detail_table.setItem(last, 0, QTableWidgetItem('missing / noise'))
            self.detail_table.setItem(last, 1, QTableWidgetItem(str(n_missing)))
            self.detail_table.setItem(last, 2, QTableWidgetItem('—'))
            self.detail_table.resizeColumnsToContents()
            return

        headers = ['Cluster', 'Size', 'Silhouette', 'Dominant truth'] + names
        self.detail_table.setColumnCount(len(headers))
        self.detail_table.setHorizontalHeaderLabels(headers)
        self.detail_table.setRowCount(len(clusters) + 1)
        for r, c in enumerate(clusters):
            mask = labels == c
            size = int(mask.sum())
            counts = [int(np.sum(tlabels[mask] == name_to_id[nm])) for nm in names]
            dom = names[int(np.argmax(counts))] if counts else '—'
            cells = [str(c), str(size), _sil_cell(c), dom] + [str(x) for x in counts]
            for cc, val in enumerate(cells):
                self.detail_table.setItem(r, cc, QTableWidgetItem(val))
        noise_mask = labels < 0
        noise_counts = ([int(np.sum(tlabels[noise_mask] == name_to_id[nm]))
                         for nm in names] if noise_mask.any() else [0] * len(names))
        last = len(clusters)
        last_cells = (['missing / noise', str(n_missing), '—', '—']
                      + [str(x) for x in noise_counts])
        for cc, val in enumerate(last_cells):
            self.detail_table.setItem(last, cc, QTableWidgetItem(val))
        self.detail_table.resizeColumnsToContents()

    def _apply_config(self, result):
        """Write a result's pipeline into the node's clustering config."""
        if result is None or self.node is None:
            return
        cfg = self.node.config
        cfg['data_type_display'] = result['data_type']
        cfg['scaling'] = {'None': 'Standard'}.get(
            result['scaling'], result['scaling'])
        cfg['dim_reduction'] = result['dim_reduction']
        cfg['dim_reduction_params'] = dict(result.get('dr_params') or {})
        cfg['selected_algorithm'] = result['algorithm']
        cfg['enabled_algorithms'] = [result['algorithm']]
        if 'k' in result['params']:
            cfg['min_clusters'] = cfg['max_clusters'] = int(result['params']['k'])
            cfg['live_k'] = int(result['params']['k'])
            cfg['auto_select_k'] = False
        try:
            from results.cluster.live import ALGO_PARAM_MAP
            pmap = ALGO_PARAM_MAP.get(result['algorithm'], {})
            for pkey, pval in (result.get('params') or {}).items():
                if pkey == 'k':
                    continue
                cfgkey = pmap.get(pkey)
                if cfgkey:
                    cfg[cfgkey] = pval
        except Exception:
            _itk_log.exception("Handled exception copying params")
        try:
            self.node.configuration_changed.emit()
        except Exception:
            _itk_log.exception("Handled exception in _apply_config")

    def _prepare_host_for_cluster(self, result):
        """Set the host's K and enable Cluster/Bootstrap without evaluation.

        This removes the requirement to run K-evaluation first: the chosen K
        is pushed into the host's combo and the trigger buttons are enabled,
        so the host's own Cluster button works directly.

        Returns:
            bool: True if the host was prepared successfully.
        """
        host = self.host
        if host is None:
            return False
        k = int(result['params'].get('k', result.get('n_clusters', 2)))
        try:
            if hasattr(host, 'k_combo'):
                host.k_combo.blockSignals(True)
                if host.k_combo.findText(str(k)) < 0:
                    host.k_combo.addItem(str(k))
                host.k_combo.setCurrentText(str(k))
                host.k_combo.setEnabled(True)
                host.k_combo.blockSignals(False)
            host.optimal_k = k
            host.optimal_algo = result['algorithm']
            if hasattr(host, 'cluster_btn'):
                host.cluster_btn.setEnabled(True)
            if hasattr(host, 'bs_btn'):
                host.bs_btn.setEnabled(True)
            return True
        except Exception:
            _itk_log.exception("Handled exception in _prepare_host_for_cluster")
            return False

    def _host_cluster(self):
        """Trigger the host's clustering run directly."""
        try:
            self.host._run_clustering()
            return True
        except Exception:
            _itk_log.exception("Handled exception in _host_cluster")
            return False

    def _host_bootstrap(self):
        """Prepare the host data matrix and run its K-stability bootstrap."""
        host = self.host
        if host is None:
            return False
        try:
            elements = self._get_elements()
            data = host.fitter.prepare(elements)
            if data is None or len(data) < 10:
                QMessageBox.information(self, "Bootstrap",
                                        "Too few particles for a bootstrap.")
                return False
            host.fitter.matrix = data
            cfg = host.node.config
            enabled_metrics = cfg.get('enabled_metrics', [])
            safe = [m for m in METRIC_REGISTRY
                    if METRIC_REGISTRY[m].get('bootstrap_safe')]
            if not any(m in enabled_metrics for m in safe):
                pick = safe[0] if safe else None
                if pick:
                    cfg['enabled_metrics'] = list(enabled_metrics) + [pick]
            if not host.eval_results:
                host.eval_results = host.fitter.evaluate(
                    data,
                    enabled_algos=cfg.get('enabled_algorithms'),
                    enabled_metrics=[m for m in cfg.get('enabled_metrics', [])
                                     if m in METRIC_REGISTRY])
            host._run_bootstrap()
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Bootstrap",
                                f"Could not start bootstrap: {exc}")
            return False

    def _apply_selected(self):
        """Apply the highlighted row and hand off to the host as chosen."""
        result = self._selected_result()
        if result is None and self._ranked:
            result = self._ranked[0]
        if result is None or self.node is None:
            return
        self._apply_config(result)
        prepped = self._prepare_host_for_cluster(result)
        if self.run_cluster_cb.isChecked() and self._host_cluster():
            self.accept()
            return
        if self.run_boot_cb.isChecked() and self._host_bootstrap():
            self.accept()
            return
        msg = ("Pipeline written to the clustering configuration. "
               "② Cluster is ready with the chosen K — no evaluation needed."
               if prepped else
               "Pipeline written to the clustering configuration.")
        changed = non_default_dr_params(result.get('dim_reduction'),
                                         result.get('dr_params'))
        if changed:
            msg += ("\n\nReduction settings applied too: "
                    + dr_params_str(result.get('dim_reduction'), changed)
                    + ". They are visible under Settings › Preprocessing "
                    "and the live panel redraws in the same space.")
        QMessageBox.information(self, "Applied", msg)

    def _export_csv(self):
        """Write every attempted fit to a CSV file, failures included.

        The leaderboard holds only the fits that produced a usable
        partition. Exporting just those loses the distinction between a
        configuration that was never scheduled and one that was scheduled,
        ran, and failed — both simply have no row. That gap biases any
        average computed downstream, because the fits that die are rarely a
        random sample of the grid: a covariance type that goes singular, or
        a metric that is undefined on an embedding, drops out precisely
        where it performs worst, and the surviving mean then flatters it.

        Every attempted fit is therefore written. Successes carry
        ``status='ok'`` with their cluster counts, runtime and metric
        columns; failures carry ``status='failed'``, the recorded
        ``reason`` (``error``, ``no_labels``, ``out_of_range`` or
        ``metric_undefined``), their identifying parameter string, and
        empty metric cells. Reading the file back, the denominator of any
        per-algorithm summary is recoverable, and so is the question of why
        a configuration is absent.

        ``n_clusters`` counts the partition's groups but says nothing
        about how the particles are distributed between them, and those
        two are not interchangeable: nine balanced clusters and one
        cluster holding almost everything beside eight stragglers both
        report nine. The distinction is the difference between a real
        partition and a degenerate one, and it decides how an external
        score should be read — a high index earned on a partition whose
        largest cluster holds most of the data is measuring the majority
        class, not the clustering. ``cluster_sizes`` therefore records
        every cluster's particle count, largest first, and
        ``largest_cluster_frac`` gives the share held by the biggest one
        as a number that can be filtered and plotted directly.

        ``truth_counts`` carries the same information for the ground
        truth, as ``name:count`` per class. Class balance is a property of
        the dataset rather than of any fit, so it is repeated on every row
        alongside the other run-level columns; without it a score cannot
        be placed against the baseline a majority class already
        guarantees, and the rare classes that motivate the measurement in
        the first place are invisible.

        Five run-level columns are repeated on every row: ``n_particles``,
        ``n_features``, ``truth_counts``, ``seed`` and ``rank_by``. The first three make the
        file self-describing, since a sweep is usually analysed later and
        alongside others. ``rank_by`` names the metric the leaderboard was
        sorted by, which the ``rank`` column alone does not reveal — two
        files exported under different dropdown selections carry ranks that
        are not comparable, and without the column that difference is
        invisible.

        Note that :func:`compact_payload` rolls the per-configuration
        failure list into a summary before a project is saved, so the
        failure rows are available when exporting from a sweep that just
        finished, but not from one restored out of a project file. The
        confirmation message reports both counts so the difference is
        apparent at the point of export.
        """
        if not self._last or not self._last.get('results'):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export results", "cluster_test_results.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        rank_by = self.rank_combo.currentText()
        results = rank_results(self._last['results'], rank_by)
        failures = self._last.get('failures', [])
        metric_cols = ([m for m in EXTERNAL_METRICS if m in results[0]] +
                       [m for m in METRIC_REGISTRY if m in results[0]] +
                       [m for m in SOM_QUALITY_COLS if any(m in r for r in results)])
        n_particles = self._last.get('n_particles', '')
        n_features = self._last.get('n_features', '')
        truth_counts = self._last.get('truth_counts_str', '')
        seed = self._last.get('seed', SWEEP_SEED)
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['rank', 'status', 'reason', 'algorithm', 'data_type',
                        'scaling', 'dim_reduction', 'dr_params_str', 'params',
                        'n_clusters', 'n_noise', 'cluster_sizes',
                        'largest_cluster_frac', 'runtime_s',
                        'n_particles', 'n_features', 'truth_counts', 'seed',
                        'rank_by'] + metric_cols)
            for i, row in enumerate(results):
                w.writerow([i + 1, 'ok', '', row['algorithm'],
                            row['data_type'], row['scaling'],
                            row['dim_reduction'],
                            row.get('dr_params_str', ''),
                            row['params_str'], row['n_clusters'],
                            row['n_noise'], row.get('cluster_sizes', ''),
                            row.get('largest_cluster_frac', ''),
                            row['runtime_s'],
                            n_particles, n_features, truth_counts, seed,
                            rank_by]
                           + [row.get(m, '') for m in metric_cols])
            for row in failures:
                w.writerow(['', 'failed', row.get('reason', ''),
                            row.get('algorithm', ''), row.get('data_type', ''),
                            row.get('scaling', ''), row.get('dim_reduction', ''),
                            row.get('dr_params_str', ''),
                            row.get('params_str', ''), '', '', '', '', '',
                            n_particles, n_features, truth_counts, seed,
                            rank_by]
                           + ['' for _ in metric_cols])
        QMessageBox.information(
            self, "Exported",
            f"Saved to {path}\n{len(results)} fits, {len(failures)} failures.")

    def _clear_data(self):
        """Forget saved results and clear the results view for this node."""
        ok = QMessageBox.question(
            self, "Delete data",
            "Forget the saved sweep results for this node?")
        if ok != QMessageBox.Yes:
            return
        self._last = None
        self._ranked = []
        self._detail_pre = None
        if self.node is not None:
            try:
                self.node._cluster_test_state = None
            except Exception:
                _itk_log.exception("Handled exception in _clear_data")
        self._model.clear()
        self.detail_table.setRowCount(0)
        self.trust_table.setRowCount(0)
        self.best_lbl.setText("Run a sweep to see results.")
        self.apply_btn.setEnabled(False)
        self.export_btn.setEnabled(False)

    def closeEvent(self, event):
        """Persist setup and results when the dialog closes."""
        self._save_state()
        super().closeEvent(event)


def attach_to_dialog(host_dialog):
    """Add a 'Custom Test' button to an existing clustering dialog.

    Inserts a button after the host's ② Cluster button that opens the
    :class:`CustomClusterTestDialog`.  Returns the created button, or
    ``None`` if the host layout could not be found.

    Args:
        host_dialog (QDialog): The owning ``ClusteringDisplayDialog``.

    Returns:
        QPushButton or None: The created button.
    """
    btn = QPushButton("Everything at once")
    btn.setObjectName("toolBtn")
    btn.setFixedHeight(30)

    def _open():
        """Open the custom-test dialog wired to the host's data and SOM."""
        dlg = CustomClusterTestDialog(
            host_dialog=host_dialog,
            node=getattr(host_dialog, 'node', None),
            som_runner=make_host_som_runner(host_dialog.fitter),
        )
        dlg.setWindowModality(Qt.NonModal)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.Window)
        host_dialog._custom_test_dialog = dlg
        dlg.show()

    btn.clicked.connect(_open)
    try:
        export = getattr(host_dialog, 'export_btn', None)
        lay = getattr(host_dialog, '_toolbar_row', None)
        if lay is None and export is not None and export.parent() is not None:
            lay = export.parent().layout()
        after = getattr(host_dialog, 'cluster_btn', None)
        if lay is not None and after is not None and lay.indexOf(after) >= 0:
            lay.insertWidget(lay.indexOf(after) + 1, btn)
        elif lay is not None and export is not None:
            idx = lay.indexOf(export)
            lay.insertWidget(max(idx, 0), btn)
    except Exception:
        _itk_log.exception("Handled exception in attach_to_dialog")
    return btn
