"""The tab that looks for the best number of clusters."""

from __future__ import annotations

import math

import numpy as np
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from results.cluster.best_k import (
    K_RULE_OPTIONS,
    K_RULE_USUAL,
    vote_optimal_per_metric,
    why_this_number,
)
from results.cluster.evaluation_figure import (
    METRIC_CHIP,
    draw_evaluation,
    summary_height,
)
from results.cluster.look import current_plot_palette
from results.cluster.metrics import DEFAULT_METRICS, METRIC_COLORS, METRIC_REGISTRY
from results.cluster.sample_figures import draw_evaluation_per_sample
from results.cluster.window.figure_tools import SafeFigureCanvas, popout_button
from results.cluster.window.workers import EvalWorker

NOT_TESTED = ("“① Evaluate K” gives each number of groups a score: how close the particles of one group are, and how far "
              "apart the groups are.")


class EvaluationPart:
    """The evaluation tab: the scores and the number of clusters they pick."""

    def _build_eval_tab(self):
        tab = QWidget()
        vl = QVBoxLayout(tab)
        vl.setContentsMargins(4, 4, 4, 4)

        self.why_label = QLabel(NOT_TESTED)
        self.why_label.setObjectName("summary")
        self.why_label.setWordWrap(True)
        self.why_label.setTextFormat(Qt.RichText)
        vl.addWidget(self.why_label)

        hl = QHBoxLayout()
        hl.addWidget(QLabel("View:"))
        self.algo_view = QComboBox()
        self.algo_view.addItem('All Algorithms')
        self.algo_view.currentTextChanged.connect(self._refresh_eval_plot)
        hl.addWidget(self.algo_view)
        self.eval_scope_label = QLabel("Scope:")
        hl.addWidget(self.eval_scope_label)
        self.eval_scope_combo = QComboBox()
        self.eval_scope_combo.addItems(['Pooled', 'Per-sample'])
        self.eval_scope_combo.setCurrentText('Per-sample')
        self.eval_scope_combo.currentTextChanged.connect(self._refresh_eval_plot)
        hl.addWidget(self.eval_scope_combo)
        hl.addSpacing(12)
        hl.addWidget(QLabel("Pick K by:"))
        self.k_rule_combo = QComboBox()
        self.k_rule_combo.addItems(K_RULE_OPTIONS)
        self.k_rule_combo.setCurrentText(self.fitter.k_rule())
        self.k_rule_combo.setToolTip(
            "Each metric's usual rule: the highest Silhouette, the elbow of "
            "Calinski-Harabasz, the lowest Davies-Bouldin, and so on.\n"
            "Elbow on every metric: the K after which more clusters stop "
            "improving each metric much. On the Combo_mass benchmark it did "
            "better with five or more true groups, worse overall, and it never "
            "picks the first or last K tried.")
        self.k_rule_combo.currentTextChanged.connect(self._on_k_rule_changed)
        hl.addWidget(self.k_rule_combo)
        hl.addStretch()
        po = popout_button(self._pop_out_scores)
        hl.addWidget(po)
        vl.addLayout(hl)

        self.eval_fig = Figure(figsize=(12, 8), dpi=120, tight_layout=True)
        self.eval_canvas = SafeFigureCanvas(self.eval_fig)
        self.eval_canvas.setContextMenuPolicy(Qt.CustomContextMenu)
        self.eval_canvas.customContextMenuRequested.connect(
            lambda pos: self._ctx_menu(pos, 'eval'))
        self.eval_canvas.mpl_connect('pick_event', self._on_eval_pick)
        self.eval_scroll = QScrollArea()
        self.eval_scroll.setWidgetResizable(True)
        self.eval_scroll.setFrameShape(QFrame.NoFrame)
        self.eval_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.eval_scroll.setWidget(self.eval_canvas)
        vl.addWidget(self.eval_scroll, stretch=1)

        self.eval_tab_idx = self.tabs.addTab(tab, "① How many groups?")

    def _update_eval_scope_visibility(self):
        """Hide the Pooled/Per-sample scope toggle for single-sample input.

        With one sample the per-sample grid is identical to the pooled view, so
        the toggle would be noise. We hide it and force 'Pooled' so
        _refresh_eval_plot always takes the standard single-figure path.
        """
        show = self.fitter.is_multi()
        if hasattr(self, 'eval_scope_combo'):
            self.eval_scope_combo.setVisible(show)
            self.eval_scope_label.setVisible(show)
            if not show:
                self.eval_scope_combo.blockSignals(True)
                self.eval_scope_combo.setCurrentText('Pooled')
                self.eval_scope_combo.blockSignals(False)

    def _run_evaluation(self):
        """Launch K-evaluation on a background worker thread.

        Validates inputs, disables the trigger, and starts an
        :class:`EvalWorker`.  Results are applied on the main thread in
        :meth:`_on_eval_done` as the worker signals arrive, so the progress bar
        animates and the UI stays responsive during the scoring sweep.
        """
        if getattr(self, '_eval_worker', None) is not None \
                and self._eval_worker.isRunning():
            return

        elements = self.fitter.elements()
        if not elements:
            QMessageBox.warning(self, "Warning", "No elements available.")
            return

        self.status.setText("Evaluating cluster numbers…")
        cfg = self.node.config
        prior = self.fitter.eval_seconds(
            cfg.get('enabled_algorithms', ['K-Means', 'Hierarchical', 'DBSCAN']),
            cfg.get('enabled_metrics', list(DEFAULT_METRICS)),
            self.fitter.particle_count(), include_prepare=True)
        if self.fitter.is_multi():
            prior *= 1.5
        self.fitter.arm_stop(raises=True)
        self._start_job("① Evaluate K", prior, message="Preparing data…")
        self.eval_btn.setEnabled(False)
        self.bootstrap_results = {}
        self.bootstrap_stability = {}

        worker = EvalWorker(self, elements)
        worker.progressed.connect(self._on_cluster_progress)
        worker.done.connect(self._on_eval_done)
        worker.failed.connect(self._on_eval_failed)
        worker.finished.connect(self._on_eval_thread_finished)
        self._eval_worker = worker
        worker.start()

    def _on_eval_done(self, payload):
        """Apply evaluation results on the main thread and refresh the UI.

        Args:
            payload (dict): Bundle from the worker with the prepared ``data``,
                ``eval_results`` and the per-sample results.
        """
        try:
            self.fitter.matrix = payload['data']
            self.eval_results = payload['eval_results']
            self.per_sample_eval = payload['per_sample_eval']
            self.per_sample_optk = payload['per_sample_optk']

            self._determine_optimal_k()

            self.algo_view.blockSignals(True)
            self.algo_view.clear()
            self.algo_view.addItem('All Algorithms')
            for a in self.eval_results:
                self.algo_view.addItem(a)
            self.algo_view.blockSignals(False)

            all_k = set()
            for r in self.eval_results.values():
                all_k.update(r['k_values'])
            self.k_combo.clear()
            sorted_k = sorted(all_k)
            for k in sorted_k:
                self.k_combo.addItem(str(k))
            if self.optimal_k:
                self.k_combo.setCurrentText(str(self.optimal_k))
            self.k_combo.setEnabled(True)

            if sorted_k:
                self.k_slider.blockSignals(True)
                self.k_slider.setRange(min(sorted_k), max(sorted_k))
                self.k_slider.setValue(self.optimal_k or sorted_k[0])
                self.k_slider.blockSignals(False)
                self.k_slider.setEnabled(True)
            self._update_live_k_availability()

            self._refresh_eval_plot()
            self._update_optimal_label()
            self._show_why()
            self._update_metric_picks_ui()

            self._set_progress(100.0)
            self.cluster_btn.setEnabled(True)
            self.bs_btn.setEnabled(True)
            if self.optimal_k:
                tail = f" via {self.selected_metric}" if self.selected_metric else ""
                self.status.setText(
                    f"Evaluation complete — suggested K={self.optimal_k}{tail}."
                    " Click a metric chip to switch, or pick K manually.")
            else:
                self.status.setText(
                    "Evaluation complete — no K could be selected (try a wider K range).")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Evaluation failed:\n{e}")
            self.status.setText("Evaluation failed")

    def _on_eval_failed(self, message):
        """Report an evaluation-worker failure to the user.

        Args:
            message (str): Exception message from the worker.
        """
        if "Insufficient data" in message:
            QMessageBox.warning(self, "Warning", message)
        else:
            QMessageBox.critical(self, "Error", f"Evaluation failed:\n{message}")
        self.status.setText("Evaluation failed")

    def _on_eval_thread_finished(self):
        """Clean up after the evaluation worker terminates."""
        self._end_job("① Evaluate K")
        self._after_stop()
        self.eval_btn.setEnabled(True)
        self._eval_worker = None

    def _determine_optimal_k(self):
        """Compute the optimal K independently for each enabled metric.

        Each algorithm casts one vote per metric for the K it prefers under
        that metric's registry selection rule (maximisation, minimisation, or
        elbow/Kneedle), and ties are broken by the best mean score in the
        metric's ``direction``. The per-metric winners populate the toolbar
        chips, and the best-scoring algorithm at each winning K is recorded for
        the chip tooltip. This follows the "use several indices and let
        agreement decide" guidance of Ikotun, Habyarimana & Ezugwu
        (*Heliyon* 11, 2025, e41953); the per-metric voting and tie-break are
        delegated to :func:`vote_optimal_per_metric`.
        """
        self.optimal_per_metric = {}
        self.optimal_algo_per_metric = {}

        if not self.eval_results:
            self.optimal_k = None
            self.optimal_algo = None
            self.selected_metric = None
            return

        enabled = self.node.config.get('enabled_metrics', list(DEFAULT_METRICS))
        enabled = [m for m in enabled if m in METRIC_REGISTRY]

        picks, _ = vote_optimal_per_metric(
            self.eval_results, enabled, k_rule=self.fitter.k_rule())

        for metric, chosen_k in picks.items():
            self.optimal_per_metric[metric] = int(chosen_k)
            scores_key = METRIC_REGISTRY[metric]['key']
            lower_better = (METRIC_REGISTRY[metric]['direction'] == 'min')
            best_score = np.inf if lower_better else -np.inf
            best_algo = None
            for algo, res in self.eval_results.items():
                k_vals = res.get('k_values', [])
                scores = res.get(scores_key, [])
                if chosen_k in k_vals and len(scores) == len(k_vals):
                    s = scores[k_vals.index(chosen_k)]
                    better = s < best_score if lower_better else s > best_score
                    if better:
                        best_score = s
                        best_algo = algo
            self.optimal_algo_per_metric[metric] = best_algo

        if self.optimal_per_metric:
            default = ('Silhouette' if 'Silhouette' in self.optimal_per_metric
                       else next(iter(self.optimal_per_metric)))
            self.selected_metric = default
            self.optimal_k = self.optimal_per_metric[default]
            self.optimal_algo = self.optimal_algo_per_metric.get(default)
        else:
            self.selected_metric = None
            self.optimal_k = None
            self.optimal_algo = None

    def _show_why(self):
        """Say in words which number each score picks, and how sure that is."""
        first, rest = why_this_number(self.optimal_per_metric, self.selected_metric, self.eval_results,
                                      (self.bootstrap_stability or {}).get(self.selected_metric))
        self.why_label.setText(f"<b>{first}</b> {rest}" if first else NOT_TESTED)

    def _update_optimal_label(self):
        """Show the K that ② Cluster will use, marking whether it is the suggested one."""
        if not hasattr(self, 'optimal_label'):
            return
        opt = getattr(self, 'optimal_k', None)
        metric = getattr(self, 'selected_metric', None)
        algo = getattr(self, 'optimal_algo', None)
        k_text = self.k_combo.currentText() if hasattr(self, 'k_combo') else ''
        if opt and k_text == str(opt):
            txt = f"Optimal K: {opt}  ▾"
        elif opt and k_text:
            txt = f"K: {k_text}  (optimal {opt})  ▾"
        elif k_text:
            txt = f"K: {k_text}  ▾"
        else:
            txt = "Optimal K: —"
        self.optimal_label.setText(txt)
        tip = "K used by ② Cluster. Click to choose another K."
        if opt:
            why = " ".join(x for x in (
                f"via {metric}" if metric else "",
                f"({algo})" if algo else "") if x)
            tip = f"Suggested K = {opt} {why}".rstrip() + "\n" + tip
        self.optimal_label.setToolTip(tip)

    def _fill_k_menu(self):
        """List the K values to choose from, with the suggested one marked."""
        menu = self._k_menu
        menu.clear()
        current = self.k_combo.currentText()
        opt = getattr(self, 'optimal_k', None)
        for i in range(self.k_combo.count()):
            k = self.k_combo.itemText(i)
            label = f"{k}   · suggested" if opt and k == str(opt) else k
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(k == current)
            act.triggered.connect(lambda _=False, v=k: self.k_combo.setCurrentText(v))

    def _update_metric_picks_ui(self):
        """Rebuild the per-metric K-pick chips in the toolbar.

        When bootstrap data is available, each chip also displays the
        fraction of bootstraps that picked the same K, e.g. "Silhouette:
        K=4 (87%)"; a narrow window gets the short names. The chip tooltip lists the top-3 K's seen in the
        bootstrap distribution.
        """
        while self.metric_picks_layout.count():
            item = self.metric_picks_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not self.optimal_per_metric:
            return

        pal = self.node.config.get('_theme') or current_plot_palette()
        compact = len(self.optimal_per_metric) > 3 or self.width() < (1600 if self.bootstrap_stability else 1400)
        for metric, k in self.optimal_per_metric.items():
            color = pal.get('accent', METRIC_COLORS.get(metric, '#2563EB'))
            selected = (metric == self.selected_metric)
            bg = color if selected else pal.get('surface_alt', '#FFFFFF')
            fg = 'white' if selected else pal.get('text', color)
            edge = color if selected else pal.get('border_str', color)
            name = METRIC_CHIP.get(metric, metric) if compact else metric
            algo_hint = self.optimal_algo_per_metric.get(metric, '')

            stab = self.bootstrap_stability.get(metric)
            stab_pct = None
            if stab and stab.get('n', 0) > 0:
                dist = stab.get('distribution', {})
                stab_pct = dist.get(k, 0) / stab['n']
                label_text = (f"{name} {k} · {stab_pct:.0%}" if compact
                              else f"{name}: K={k} ({stab_pct:.0%})")
            else:
                label_text = f"{name} {k}" if compact else f"{name}: K={k}"

            btn = QPushButton(label_text)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: {bg}; color: {fg};
                    border: 1px solid {edge}; padding: 3px {6 if compact else 10}px;
                    border-radius: 11px; font-size: 11px;
                    font-weight: {'bold' if selected else 'normal'};
                }}
                QPushButton:hover {{ background: {color}; color: white; border-color: {color}; }}
            """)
            btn.setMinimumWidth(btn.sizeHint().width())
            tip = f"Use K={k} (best by {metric}"
            if algo_hint:
                tip += f", top algo: {algo_hint}"
            tip += ")"
            if stab:
                top3 = sorted(stab['distribution'].items(),
                              key=lambda kv: -kv[1])[:3]
                lines = [
                    f"\n\nBootstrap stability (n={stab['n']}):",
                    f"  • This K ({k}): {stab_pct:.0%}",
                ]
                for kk, count in top3:
                    if kk == k:
                        continue
                    lines.append(
                        f"  • K={kk}: {count / stab['n']:.0%}")
                lines.append(
                    f"  Most-picked K in bootstrap: "
                    f"{stab['mode_k']} ({stab['mode_frac']:.0%})")
                tip += '\n'.join(lines)
            btn.setToolTip(tip)
            btn.clicked.connect(
                lambda _, m=metric, kk=k: self._select_metric_pick(m, kk))
            self.metric_picks_layout.addWidget(btn)

    def _select_metric_pick(self, metric, k):
        """Switch the active K selection to the given metric's suggestion.

    Args:
        metric (str): Metric name whose K should become active.
        k (int): K value to select.
    """
        self.selected_metric = metric
        self.optimal_k = k
        self.optimal_algo = self.optimal_algo_per_metric.get(metric)
        idx = self.k_combo.findText(str(k))
        if idx >= 0:
            self.k_combo.setCurrentIndex(idx)
        self._update_optimal_label()
        self._show_why()
        self._update_metric_picks_ui()
        self._refresh_eval_plot()
        self.status.setText(
            f"K={k} selected via {metric} — click ② Cluster to apply")

    def _on_eval_pick(self, event):
        """Click a point on an evaluation curve, or a heatmap column, to set K."""
        k_values = getattr(event.artist, '_eval_k_values', None)
        k_grid = getattr(event.artist, '_eval_k_grid', None)
        if k_grid is not None:
            x = getattr(event.mouseevent, 'xdata', None)
            y = getattr(event.mouseevent, 'ydata', None)
            if x is None or y is None:
                return
            r, c = int(round(float(y))), int(round(float(x)))
            if not (0 <= r < k_grid.shape[0] and 0 <= c < k_grid.shape[1]) \
                    or not np.isfinite(k_grid[r, c]):
                return
            k = int(k_grid[r, c])
        elif k_values is not None:
            x = getattr(event.mouseevent, 'xdata', None)
            if x is None:
                return
            col = int(round(float(x)))
            if not 0 <= col < len(k_values):
                return
            k = int(k_values[col])
        else:
            if not hasattr(event, 'ind') or len(event.ind) == 0:
                return
            xdata = event.artist.get_xdata()
            k = int(round(float(xdata[event.ind[0]])))
        combo_idx = self.k_combo.findText(str(k))
        if combo_idx >= 0:
            self.k_combo.setCurrentIndex(combo_idx)
            self.status.setText(
                f"K set to {k} from evaluation curve — click ② Cluster to apply")

    def _eval_min_height(self, per_sample):
        """Height the ① Evaluation figure needs so no chart gets squeezed.

        The top row (card and heatmap or table) takes a fixed height and every
        chart row below gets enough room for its title, values and K axis.
        When the window is shorter, the tab scrolls.

        Args:
            per_sample (bool): True for the per-sample view.

        Returns:
            int: Minimum height in pixels.
        """
        cfg = self.node.config
        metrics = [m for m in cfg.get('enabled_metrics', list(DEFAULT_METRICS))
                   if m in METRIC_REGISTRY]
        if per_sample:
            return 360 + 130 * max(len(metrics), 1)
        panels = len(metrics) + (1 if 'Gaussian Mixture' in (self.eval_results or {}) else 0)
        rows = len(metrics) * len(self.eval_results or {})
        top = 380 + (summary_height(rows) - 3.0) * self.eval_fig.get_dpi()
        return int(top) + 290 * max(math.ceil(panels / 4), 1)

    def _refresh_eval_plot(self):
        if not self.eval_results:
            return
        view = self.algo_view.currentText() or 'All Algorithms'
        scope = (self.eval_scope_combo.currentText()
                 if hasattr(self, 'eval_scope_combo') else 'Pooled')
        per_sample = scope == 'Per-sample' and self.fitter.is_multi() and bool(self.per_sample_eval)
        if hasattr(self, 'eval_scroll'):
            self.eval_canvas.setMinimumHeight(self._eval_min_height(per_sample))
        if per_sample:
            draw_evaluation_per_sample(
                self.eval_fig, self.per_sample_eval, self.node.config,
                per_sample_optk=self.per_sample_optk, view_algo=view,
                selected_metric=self.selected_metric, used_k=self._k_in_use(),
                pooled_picks=self.optimal_per_metric)
        else:
            draw_evaluation(self.eval_fig, self.eval_results, self.node.config,
                             self._k_in_use(), view,
                             optimal_per_metric=self.optimal_per_metric,
                             selected_metric=self.selected_metric,
                             bootstrap_stability=self.bootstrap_stability)
        self.eval_canvas.draw()

    def _k_in_use(self):
        """Return the K ② Cluster will use: the K box, else the suggested K."""
        try:
            return int(self.k_combo.currentText())
        except (ValueError, AttributeError):
            return self.optimal_k

    def _refresh_eval_plot_later(self):
        """Redraw the ① Evaluation summary once the current event is handled.

        Several K changes can arrive together (the combo, the slider, a metric
        chip); one short single-shot timer folds them into one redraw.
        """
        timer = getattr(self, '_eval_redraw_timer', None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(60)
            timer.timeout.connect(self._refresh_eval_plot)
            self._eval_redraw_timer = timer
        timer.start()

    def _on_k_rule_changed(self, rule):
        """Store the K selection rule and re-pick every metric's K with it.

        Args:
            rule (str): One of :data:`K_RULE_OPTIONS`.
        """
        if rule not in K_RULE_OPTIONS or rule == self.node.config.get('k_rule', K_RULE_USUAL):
            return
        self.node.config['k_rule'] = rule
        if not self.eval_results:
            return
        previous = self.selected_metric
        self._determine_optimal_k()
        if previous in self.optimal_per_metric:
            self.selected_metric = previous
            self.optimal_k = self.optimal_per_metric[previous]
            self.optimal_algo = self.optimal_algo_per_metric.get(previous)
        if self.optimal_k:
            self.k_combo.setCurrentText(str(self.optimal_k))
        self._update_optimal_label()
        self._show_why()
        self._update_metric_picks_ui()
        self._refresh_eval_plot()
        if self.optimal_k:
            self.status.setText(
                f"K = {self.optimal_k} by {rule.lower()} — click ② Cluster to apply")
