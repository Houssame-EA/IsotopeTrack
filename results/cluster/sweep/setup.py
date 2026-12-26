"""The page of the sweep window with what to try."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from results.cluster.metrics import METRIC_REGISTRY
from results.cluster.options import DIM_REDUCTION_OPTIONS
from results.cluster.prep import DR_PARAM_SPECS
from results.cluster.sweep.known_samples import (
    DEFAULT_EXTERNAL_METRICS,
    EXTERNAL_METRICS,
    parse_components,
    resolve_components,
)
from results.cluster.sweep.options import (
    DATA_TYPES,
    DEFAULT_DATA_TYPES,
    DEFAULT_DIM_REDUCTIONS,
    DEFAULT_SCALINGS,
    SCALINGS,
    count_combinations,
    expand_pre_combos,
    normalize_dr_selections,
)
from results.cluster.sweep.ranking import compact_payload
from results.cluster.sweep.widgets import AlgoCard, DRCard

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.sweep.setup')


class SetupPart:
    """The setup page: the samples, the settings to go through and the time it takes."""

    def _build_setup_tab(self):
        """Build the scrollable setup tab with pinned run controls."""
        tab = QWidget()
        outer = QVBoxLayout(tab)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setSpacing(12)
        v.setContentsMargins(6, 6, 6, 6)

        gt = QGroupBox("Advanced — known components (ground truth)")
        gt.setCheckable(True)
        gt.setChecked(False)
        gt.setToolTip(
            "Off (default): components are unknown, so pipelines are ranked "
            "by internal metrics only.\n"
            "On: enter the components you prepared and rank the sweep "
            "against that ground truth with external indices.")
        self.gt_group = gt
        gtl = QVBoxLayout(gt)
        self.gt_body = QWidget()
        gtb = QVBoxLayout(self.gt_body)
        gtb.setContentsMargins(0, 0, 0, 0)
        gtb.addWidget(QLabel(
            "Enter the components you prepared, separated by ';'. "
            "Group alloys/molecules with '+' or fused symbols, e.g. "
            "<b>107Ag ; 48Ti ; 140Ce ; 56Fe+60Ni+59Co</b><br>"
            "A '+' entry is its own truth group: "
            "<b>107Ag ; 197Au ; 107Ag+197Au</b> gives pure silver, pure "
            "gold and the Ag–Au alloy as three separate groups.<br>"
            "To separate two standards made of the <i>same</i> elements, "
            "give each one its mass percentages and a tolerance: "
            "<b>AgAu(1)=107Ag:80+197Au:20 ~5 ; "
            "AgAu(2)=107Ag:50+197Au:50 ~5</b>. Particles outside every "
            "tolerance fall to 'other'."))
        self.components_edit = QLineEdit("107Ag ; 48Ti ; 140Ce ; 56Fe+60Ni+59Co")
        self.components_edit.setToolTip(
            "Name=El:pct+El:pct ~tol   e.g. AgAu(1)=107Ag:80+197Au:20 ~5")
        self.components_edit.textChanged.connect(self._refresh_components_note)
        gtb.addWidget(self.components_edit)
        self.components_note = QLabel("")
        self.components_note.setWordWrap(True)
        self.components_note.setStyleSheet("font-size:11px;")
        gtb.addWidget(self.components_note)

        matchrow = QHBoxLayout()
        self.presence_lbl = QLabel("Element counts as present above:")
        matchrow.addWidget(self.presence_lbl)
        self.presence_spin = QDoubleSpinBox()
        self.presence_spin.setRange(0.0, 100.0)
        self.presence_spin.setDecimals(2)
        self.presence_spin.setSingleStep(0.5)
        self.presence_spin.setValue(0.0)
        self.presence_spin.setSuffix(" %")
        self.presence_spin.setMaximumWidth(110)
        self.presence_spin.setToolTip(
            "0 % (default): any non-zero signal counts as present, so the "
            "match is purely the elemental combination.\n"
            "Raise it only if trace bleed-through is turning pure particles "
            "into apparent alloys — an element must then carry at least this "
            "share of the particle's total signal to count. A particle that "
            "has signal but nothing above the threshold keeps its strongest "
            "element.")
        matchrow.addWidget(self.presence_spin)
        matchrow.addStretch()
        gtb.addLayout(matchrow)

        extrow = QHBoxLayout()
        extrow.addWidget(self._axis_box(
            "External metrics (vs truth)", list(EXTERNAL_METRICS.keys()),
            DEFAULT_EXTERNAL_METRICS, 'ext_boxes'))
        extrow.addStretch()
        gtb.addLayout(extrow)
        gtl.addWidget(self.gt_body)
        self.gt_body.setVisible(False)
        gt.toggled.connect(self._on_mode_changed)
        v.addWidget(gt)

        axes = QHBoxLayout()
        axes.setSpacing(10)
        axes.addWidget(self._axis_box("Data type", DATA_TYPES,
                                      DEFAULT_DATA_TYPES, 'data_boxes'))
        axes.addWidget(self._axis_box("Scaling", SCALINGS,
                                      DEFAULT_SCALINGS, 'scale_boxes'))
        dr_box = self._axis_box("Dim. reduction", DIM_REDUCTION_OPTIONS,
                                DEFAULT_DIM_REDUCTIONS, 'dr_boxes')
        ncrow = QHBoxLayout()
        _nc_note = QLabel("PCA keeps every component (a rotation), so no "
                          "element information is lost.")
        _nc_note.setWordWrap(True)
        _nc_note.setStyleSheet("color:#64748B;font-size:10px;")
        ncrow.addWidget(_nc_note)
        dr_box.layout().addLayout(ncrow)
        mtrow = QHBoxLayout()
        mtrow.addWidget(QLabel("Min. particles per type:"))
        self.min_type_count = QSpinBox()
        self.min_type_count.setRange(1, 100000)
        self.min_type_count.setValue(1)
        self.min_type_count.setMaximumWidth(90)
        self.min_type_count.setToolTip(
            "Drop particles whose elemental combination (the set of "
            "elements present) is shared by fewer than this many particles. "
            "1 = keep everything. Same filter as the main clustering dialog "
            "— e.g. set to 11 to remove combinations occurring 10 times or "
            "fewer.")
        mtrow.addWidget(self.min_type_count)
        mtrow.addStretch()
        dr_box.layout().addLayout(mtrow)
        self.kfilter_cb = QCheckBox("Filter by cluster count")
        self.kfilter_cb.setToolTip(
            "Off (default): every algorithm keeps whatever number of "
            "clusters it finds — HDBSCAN may return hundreds and that is "
            "accepted. On: keep only results whose cluster count is within "
            "the range below.")
        self.kfilter_cb.toggled.connect(self._on_kfilter_toggled)
        dr_box.layout().addWidget(self.kfilter_cb)
        krow = QHBoxLayout()
        krow.addWidget(QLabel("from"))
        self.min_k = QSpinBox()
        self.min_k.setRange(1, 100)
        self.min_k.setValue(2)
        self.max_k = QSpinBox()
        self.max_k.setRange(2, 100000)
        self.max_k.setValue(30)
        krow.addWidget(self.min_k)
        krow.addWidget(QLabel("to"))
        krow.addWidget(self.max_k)
        krow.addStretch()
        dr_box.layout().addLayout(krow)
        self._on_kfilter_toggled(False)
        axes.addWidget(dr_box)
        axes.addWidget(self._axis_box(
            "Internal metrics", list(METRIC_REGISTRY.keys()),
            list(METRIC_REGISTRY.keys())[:3], 'int_boxes'))
        v.addLayout(axes)

        dr_group = QGroupBox("Reduction parameters "
                             "(ranges build the sweep, like the "
                             "algorithms below)")
        dr_grid = QGridLayout(dr_group)
        dr_grid.setSpacing(10)
        self.dr_cards = {}
        parametrised = [n for n in DIM_REDUCTION_OPTIONS
                        if DR_PARAM_SPECS.get(n, {}).get('params')]
        for i, name in enumerate(parametrised):
            card = DRCard(name)
            self.dr_cards[name] = card
            dr_grid.addWidget(card, i // 2, i % 2)
            cb = self.dr_boxes.get(name)
            if cb is not None:
                card.setEnabled(cb.isChecked())
                cb.toggled.connect(card.setEnabled)
                cb.toggled.connect(self._update_estimate)
        dr_note = QLabel(
            "Each parameter combination is a separate embedding, not a "
            "separate fit: five perplexities means five t-SNE runs for "
            "every data type and scaling you ticked. Reductions dominate "
            "the runtime — the estimate below counts them.")
        dr_note.setWordWrap(True)
        dr_note.setStyleSheet("color:#64748B;font-size:10px;")
        dr_grid.addWidget(dr_note, (len(parametrised) + 1) // 2, 0, 1, 2)
        v.addWidget(dr_group)

        algo_group = QGroupBox("Algorithms && parameters "
                               "(tick to include; ranges build the sweep)")
        grid = QGridLayout(algo_group)
        grid.setSpacing(10)
        self.algo_cards = {}
        available = self._available_algorithms()
        for i, name in enumerate(available):
            card = AlgoCard(name)
            self.algo_cards[name] = card
            grid.addWidget(card, i // 2, i % 2)
        v.addWidget(algo_group)
        v.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        ctl = QHBoxLayout()
        self.estimate_lbl = QLabel("")
        est_btn = QPushButton("Estimate size")
        est_btn.setAutoDefault(False)
        est_btn.clicked.connect(self._update_estimate)
        self.run_btn = QPushButton("▶ Run sweep")
        self.run_btn.setDefault(True)
        self.run_btn.clicked.connect(self._run)
        self.cancel_btn = QPushButton("■  Stop")
        self.cancel_btn.setObjectName("stopBtn")
        self.cancel_btn.setFixedHeight(28)
        self.cancel_btn.setToolTip("Stop the sweep at once; the results finished so far are kept")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel)
        ctl.addWidget(est_btn)
        ctl.addWidget(self.estimate_lbl, 1)
        ctl.addWidget(self.run_btn)
        outer.addLayout(ctl)

        self._job = None
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setFixedHeight(22)
        self.progress.setTextVisible(True)
        bar_row = QHBoxLayout()
        bar_row.setSpacing(8)
        bar_row.addWidget(self.progress, 1)
        bar_row.addWidget(self.cancel_btn)
        outer.addLayout(bar_row)
        self._bar_timer = QTimer(self)
        self._bar_timer.setInterval(500)
        self._bar_timer.timeout.connect(self._refresh_bar)
        self._bar_timer.start()
        self._refresh_bar()

        self.progress_detail = QLabel("")
        self.progress_detail.setVisible(False)
        self.progress_detail.setWordWrap(True)
        self.progress_detail.setTextInteractionFlags(
            Qt.TextSelectableByMouse)
        self.progress_detail.setStyleSheet(
            "color: #64748B; font-size: 11px;")
        outer.addWidget(self.progress_detail)
        return tab

    def _axis_box(self, title, options, defaults, attr):
        """Build a titled checkbox column and store its boxes on ``attr``."""
        box = QGroupBox(title)
        lay = QVBoxLayout(box)
        boxes = {}
        for opt in options:
            cb = QCheckBox(opt)
            cb.setChecked(opt in defaults)
            boxes[opt] = cb
            lay.addWidget(cb)
        lay.addStretch()
        setattr(self, attr, boxes)
        return box

    def _is_unknown(self):
        """Return True when no ground truth is provided (default mode).

        The advanced group box acts as the mode switch: collapsed (unchecked)
        means the components are unknown and only internal metrics apply.
        """
        return not self.gt_group.isChecked()

    def _on_mode_changed(self, advanced):
        """Show/hide the ground-truth controls when the mode toggles."""
        self.gt_body.setVisible(bool(advanced))
        if advanced:
            self._refresh_components_note()
        self._refresh_rank_combo()

    def _refresh_components_note(self, *_):
        """Report what the components field parsed to, and what was dropped.

        Runs on every keystroke so the silent drops — an element you did not
        measure, a name typed twice, two entries with identical elements —
        are visible before the sweep is launched rather than only as a truth
        group with zero members afterwards.
        """
        note = getattr(self, 'components_note', None)
        if note is None:
            return
        text = self.components_edit.text().strip()
        if not text:
            note.setText("<span style='color:#B45309'>No components "
                         "entered — every particle would be 'other'.</span>")
            return
        try:
            if getattr(self, '_note_elements', None) is None:
                self._note_elements = self._get_elements()
            res = resolve_components(parse_components(text),
                                     self._note_elements)
        except Exception:
            _itk_log.exception("Handled exception in _refresh_components_note")
            note.setText("")
            return
        n = len(res['names'])
        parts = ["%d truth group%s recognised" % (n, '' if n == 1 else 's')]
        nc = res.get('composition_count', 0)
        if nc:
            parts.append("%d matched by composition" % nc)
        parts.extend(res['issues'])
        colour = '#B45309' if (res['issues'] or n == 0) else '#64748B'
        note.setText("<span style='color:%s'>%s.</span>"
                     % (colour, "; ".join(parts)))

    def _on_kfilter_toggled(self, checked):
        """Enable the cluster-count bounds only when filtering is on."""
        self.min_k.setEnabled(checked)
        self.max_k.setEnabled(checked)

    def _gather_kwargs(self):
        """Collect the current setup into :func:`run_sweep` keyword args."""
        unknown = self._is_unknown()
        algo_selections = {}
        for name, card in self.algo_cards.items():
            if card.isChecked():
                algo_selections[name] = card.selections()
        components = [] if unknown else parse_components(self.components_edit.text())
        external = ([] if unknown
                    else [o for o, cb in self.ext_boxes.items() if cb.isChecked()])
        if self.kfilter_cb.isChecked():
            min_c, max_c = self.min_k.value(), self.max_k.value()
        else:
            min_c, max_c = 1, 10 ** 9
        return dict(
            particle_data=self._get_particle_data(),
            elements=self._get_elements(),
            components=components,
            data_types=[o for o, cb in self.data_boxes.items() if cb.isChecked()],
            scalings=[o for o, cb in self.scale_boxes.items() if cb.isChecked()],
            dim_reductions=[o for o, cb in self.dr_boxes.items() if cb.isChecked()],
            dr_selections={
                name: card.selections()
                for name, card in getattr(self, 'dr_cards', {}).items()
                if self.dr_boxes.get(name) is not None
                and self.dr_boxes[name].isChecked()},
            algo_selections=algo_selections,
            internal_metrics=[o for o, cb in self.int_boxes.items() if cb.isChecked()],
            external_metrics=external,
            truth_presence_threshold=self.presence_spin.value() / 100.0,
            min_type_count=self.min_type_count.value(),
            min_clusters=min_c,
            max_clusters=max_c,
            som_runner=self._som_runner,
        )

    def _update_estimate(self):
        """Show the estimated number of fits for the current setup."""
        kw = self._gather_kwargs()
        if not kw['algo_selections']:
            self.estimate_lbl.setText("Select at least one algorithm.")
            return 0
        dr_map = normalize_dr_selections(kw['dim_reductions'],
                                         kw.get('dr_selections'))
        pre = expand_pre_combos(kw['data_types'], kw['scalings'], dr_map)
        n = count_combinations(pre, kw['algo_selections'])
        n_red = len([c for c in pre if c[2] != 'None'])
        msg = f"≈ {n:,} fits across {len(pre)} preprocessing combo(s)"
        if n_red:
            msg += f", incl. {n_red:,} embedding(s) to compute"
        self.estimate_lbl.setText(msg + ".")
        self.estimate_lbl.setStyleSheet(
            "color:#B45309;" if n_red > 40 else "")
        self._last_reduction_count = n_red
        return n

    def _collect_state(self):
        """Return a serialisable snapshot of setup and results.

        The snapshot is stored on the node, which the project file saves
        and restores, so a sweep survives closing the project rather than
        only the current session. Results are compacted first — see
        :func:`compact_payload`.

        Returns:
            dict: Setup selections plus the compacted sweep payload.
        """
        return {
            'components': self.components_edit.text(),
            'presence_pct': self.presence_spin.value(),
            'data_types': [o for o, cb in self.data_boxes.items() if cb.isChecked()],
            'scalings': [o for o, cb in self.scale_boxes.items() if cb.isChecked()],
            'dim_reductions': [o for o, cb in self.dr_boxes.items() if cb.isChecked()],
            'ext': [o for o, cb in self.ext_boxes.items() if cb.isChecked()],
            'int': [o for o, cb in self.int_boxes.items() if cb.isChecked()],
            'min_k': self.min_k.value(),
            'max_k': self.max_k.value(),
            'min_type_count': self.min_type_count.value(),
            'rank_by': self.rank_combo.currentText(),
            'unknown': self._is_unknown(),
            'kfilter': self.kfilter_cb.isChecked(),
            'algos': {n: c.get_state() for n, c in self.algo_cards.items()},
            'dr_params': {n: c.get_state()
                          for n, c in getattr(self, 'dr_cards', {}).items()},
            'last': compact_payload(self._last),
            'last_min_type': self._last_min_type,
        }

    def _save_state(self):
        """Persist the current snapshot on the node for later openings."""
        if self.node is not None:
            try:
                self.node._cluster_test_state = self._collect_state()
            except Exception:
                _itk_log.exception("Handled exception in _save_state")

    def _restore_state(self):
        """Restore setup and results from the node, if any were saved."""
        state = getattr(self.node, '_cluster_test_state', None) if self.node else None
        if not state:
            return
        try:
            self.components_edit.setText(state.get('components', self.components_edit.text()))
            self.presence_spin.setValue(
                float(state.get('presence_pct', self.presence_spin.value())))
            self._set_axis(self.data_boxes, state.get('data_types'))
            self._set_axis(self.scale_boxes, state.get('scalings'))
            self._set_axis(self.dr_boxes, state.get('dim_reductions'))
            for n, st in (state.get('dr_params') or {}).items():
                if n in getattr(self, 'dr_cards', {}):
                    self.dr_cards[n].set_state(st)
            self._set_axis(self.ext_boxes, state.get('ext'))
            self._set_axis(self.int_boxes, state.get('int'))
            self.gt_group.setChecked(not bool(state.get('unknown', True)))
            self._on_mode_changed(self.gt_group.isChecked())
            self.kfilter_cb.setChecked(bool(state.get('kfilter', False)))
            self._on_kfilter_toggled(self.kfilter_cb.isChecked())
            if state.get('min_k'):
                self.min_k.setValue(state['min_k'])
            if state.get('max_k'):
                self.max_k.setValue(state['max_k'])
            if state.get('min_type_count'):
                self.min_type_count.setValue(state['min_type_count'])
            if state.get('rank_by'):
                self._refresh_rank_combo()
                self.rank_combo.setCurrentText(state['rank_by'])
            for n, st in state.get('algos', {}).items():
                if n in self.algo_cards:
                    self.algo_cards[n].set_state(st)
            self._last_min_type = state.get('last_min_type', 1)
            self._last = state.get('last')
            if self._last:
                self._show_results(self._last)
        except Exception:
            _itk_log.exception("Handled exception in _restore_state")

    def _set_axis(self, boxes, values):
        """Check exactly the boxes whose option appears in ``values``."""
        if values is None:
            return
        for o, cb in boxes.items():
            cb.setChecked(o in values)
