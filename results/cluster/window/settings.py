"""The window with the settings of the clustering."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from results.cluster.best_k import MANY_REPEATS, REPEATS
from results.cluster.look import current_plot_palette
from results.cluster.metrics import DEFAULT_METRICS, METRICS
from results.cluster.options import (
    ALGORITHMS,
    DATA_TYPE_OPTIONS,
    DIM_REDUCTION_OPTIONS,
    SCALING_OPTIONS,
    as_flag,
    normalize_metric,
)
from results.cluster.params import (
    METRIC_OPTIONS,
    SOM_FINAL_ALGO_OPTIONS,
    SOM_INIT_LINEAR,
    SOM_INIT_OPTIONS,
    SOM_MAX_SIDE,
    SOM_SIGMA_MAX,
    SOM_SIZE_AUTO,
    SOM_SIZE_OPTIONS,
    SOM_TRAIN_BATCH,
    SOM_TRAIN_OPTIONS,
    SPECTRAL_AFFINITY_OPTIONS,
    som_batch_sigma,
)
from results.cluster.prep import DR_PARAM_SPECS, KEEP_ALL, dr_defaults
from results.figures.base.per_ml import conc_meta_available
from widget.unit_combo import UnitComboBox


class ClusteringSettingsDialog(QDialog):
    """Full settings dialog opened from right-click → Configure."""

    def __init__(self, config, parent=None, input_data=None, som_shape=None):
        """Initialise the dialog and build the UI from the supplied config.

        Args:
            config (dict): Current node configuration dictionary; a shallow
                copy is taken so the original is not mutated until ``collect``
                is called and the caller applies the result.
            parent (QWidget | None): Optional parent widget.
            input_data (dict | None): Node input payload, used to detect whether
                a transport rate is available for particles-per-mL output.
            som_shape (tuple | None): ``(rows, cols, n_particles)`` an Auto map
                gets on the current data, shown under Map size while it is set
                to Auto.
        """
        super().__init__(parent)
        self.setWindowTitle("Clustering Analysis Settings")
        self.setMinimumWidth(480)
        self._cfg = dict(config)
        self._input_data = input_data
        self._som_shape = som_shape
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(8)
        scroll.setWidget(container)
        outer.addWidget(scroll)

        g = QGroupBox("Data Type")
        fl = QFormLayout(g)
        self.data_type = UnitComboBox()
        self.data_type.addItems(DATA_TYPE_OPTIONS)
        self.data_type.setCurrentText(self._cfg.get('data_type_display', 'Counts'))
        fl.addRow("Data:", self.data_type)
        self.y_axis_unit = QComboBox()
        self.y_axis_unit.addItem("Particle", "count")
        self.y_axis_unit.addItem("Particle per mL", "per_ml")
        _cu = self._cfg.get('y_axis_unit', 'count')
        self.y_axis_unit.setCurrentIndex(1 if _cu == 'per_ml' else 0)
        if not conc_meta_available(getattr(self, '_input_data', None)):
            _ix = self.y_axis_unit.findData('per_ml')
            _itm = self.y_axis_unit.model().item(_ix)
            if _itm is not None:
                _itm.setEnabled(False)
            if _cu == 'per_ml':
                self.y_axis_unit.setCurrentIndex(0)
        fl.addRow("Cluster size unit:", self.y_axis_unit)
        layout.addWidget(g)

        g = QGroupBox("Preprocessing")
        fl = QFormLayout(g)
        self.scaling = QComboBox()
        self.scaling.addItems(SCALING_OPTIONS)
        self.scaling.setCurrentText(self._cfg.get('scaling', 'CLR'))
        fl.addRow("Scaling:", self.scaling)

        self.dim_red = QComboBox()
        self.dim_red.addItems(DIM_REDUCTION_OPTIONS)
        self.dim_red.setCurrentText(self._cfg.get('dim_reduction', 'None'))
        fl.addRow("Dim. Reduction:", self.dim_red)

        _dr_note = QLabel("Clustering always uses every element; PCA/t-SNE/UMAP "
                          "set how the figures are projected.")
        _dr_note.setWordWrap(True)
        _dr_note.setStyleSheet("color:#64748B;font-size:10px;")
        fl.addRow("", _dr_note)

        self.dr_param_box = QGroupBox("Reduction parameters")
        self.dr_param_form = QFormLayout(self.dr_param_box)
        self.dr_param_form.setContentsMargins(8, 4, 8, 8)
        self.dr_param_widgets = {}
        self._build_dr_param_form(self.dim_red.currentText())
        self.dim_red.currentTextChanged.connect(self._build_dr_param_form)
        fl.addRow(self.dr_param_box)

        self.filter_zeros = QCheckBox("Filter zero-only particles")
        self.filter_zeros.setChecked(self._cfg.get('filter_zeros', True))
        fl.addRow(self.filter_zeros)

        self.min_type_count = QSpinBox()
        self.min_type_count.setRange(1, 100000)
        self.min_type_count.setValue(
            self._cfg.get('min_particle_type_count', 5))
        self.min_type_count.setMaximumWidth(80)
        fl.addRow("Min. particles per type:", self.min_type_count)
        layout.addWidget(g)

        g = QGroupBox("Algorithm")
        vl = QVBoxLayout(g)

        sel_hl = QHBoxLayout()
        sel_hl.addWidget(QLabel("Select:"))
        self.algo_combo = QComboBox()
        self.algo_combo.addItems(ALGORITHMS)
        self.algo_combo.setCurrentText(self._cfg.get('selected_algorithm', 'K-Means'))
        sel_hl.addWidget(self.algo_combo)
        sel_hl.addStretch()
        vl.addLayout(sel_hl)

        sep = QFrame(); sep.setFrameShape(QFrame.HLine); sep.setStyleSheet("color:#E2E8F0;")
        vl.addWidget(sep)

        self.algo_stack = QStackedWidget()
        self._algo_pages = {}

        p0 = QWidget(); f0 = QFormLayout(p0); f0.setContentsMargins(4, 4, 4, 4)
        self.km_n_init = QSpinBox(); self.km_n_init.setRange(1, 50)
        self.km_n_init.setValue(self._cfg.get('kmeans_n_init', 10))
        self.km_max_iter = QSpinBox(); self.km_max_iter.setRange(50, 2000)
        self.km_max_iter.setValue(self._cfg.get('kmeans_max_iter', 300))
        self.km_tol = QDoubleSpinBox(); self.km_tol.setRange(0.000001, 0.01)
        self.km_tol.setDecimals(6); self.km_tol.setSingleStep(0.0001)
        self.km_tol.setValue(self._cfg.get('kmeans_tol', 0.0001))
        self.km_algorithm = QComboBox()
        self.km_algorithm.addItems(['lloyd', 'elkan'])
        self.km_algorithm.setCurrentText(self._cfg.get('kmeans_algorithm', 'lloyd'))
        f0.addRow("n_init:", self.km_n_init)
        f0.addRow("max_iter:", self.km_max_iter)
        f0.addRow("tol:", self.km_tol)
        f0.addRow("algorithm:", self.km_algorithm)
        self._algo_pages['K-Means'] = self.algo_stack.addWidget(p0)

        p1 = QWidget(); f1 = QFormLayout(p1); f1.setContentsMargins(4, 4, 4, 4)
        self.hier_linkage = QComboBox()
        self.hier_linkage.addItems(['ward', 'complete', 'average', 'single'])
        self.hier_linkage.setCurrentText(self._cfg.get('hier_linkage', 'ward'))
        self.hier_metric = QComboBox()
        self.hier_metric.addItems(METRIC_OPTIONS)
        self.hier_metric.setCurrentText(
            normalize_metric(self._cfg.get('hier_metric', 'euclidean')))
        f1.addRow("Linkage:", self.hier_linkage)
        f1.addRow("Distance metric:", self.hier_metric)
        def _sync_hier_metric(txt):
            """Disable the metric picker when Ward linkage is selected.

            Args:
                txt (str): Currently selected linkage method name.
            """
            self.hier_metric.setEnabled(txt != 'ward')
            if txt == 'ward':
                self.hier_metric.setCurrentText('euclidean')
        self.hier_linkage.currentTextChanged.connect(_sync_hier_metric)
        _sync_hier_metric(self.hier_linkage.currentText())
        self._algo_pages['Hierarchical'] = self.algo_stack.addWidget(p1)

        p2 = QWidget(); f2 = QFormLayout(p2); f2.setContentsMargins(4, 4, 4, 4)
        self.dbscan_eps = QDoubleSpinBox(); self.dbscan_eps.setRange(0.01, 50.0)
        self.dbscan_eps.setSingleStep(0.05); self.dbscan_eps.setDecimals(3)
        self.dbscan_eps.setValue(self._cfg.get('dbscan_eps', 0.5))
        self.dbscan_min_samp = QSpinBox(); self.dbscan_min_samp.setRange(2, 100)
        self.dbscan_min_samp.setValue(self._cfg.get('dbscan_min_samples', 5))
        self.dbscan_metric = QComboBox()
        self.dbscan_metric.addItems(METRIC_OPTIONS)
        self.dbscan_metric.setCurrentText(
            normalize_metric(self._cfg.get('dbscan_metric', 'euclidean')))
        self.dbscan_algorithm = QComboBox()
        self.dbscan_algorithm.addItems(['auto', 'ball_tree', 'kd_tree', 'brute'])
        self.dbscan_algorithm.setCurrentText(
            self._cfg.get('dbscan_algorithm', 'auto'))
        self.dbscan_leaf_size = QSpinBox(); self.dbscan_leaf_size.setRange(5, 200)
        self.dbscan_leaf_size.setValue(self._cfg.get('dbscan_leaf_size', 30))
        f2.addRow("eps:", self.dbscan_eps)
        f2.addRow("min_samples:", self.dbscan_min_samp)
        f2.addRow("metric:", self.dbscan_metric)
        f2.addRow("algorithm:", self.dbscan_algorithm)
        f2.addRow("leaf_size:", self.dbscan_leaf_size)
        self._algo_pages['DBSCAN'] = self.algo_stack.addWidget(p2)

        p8 = QWidget(); f8 = QFormLayout(p8); f8.setContentsMargins(4, 4, 4, 4)
        self.hdbscan_min_cluster = QSpinBox(); self.hdbscan_min_cluster.setRange(2, 200)
        self.hdbscan_min_cluster.setValue(self._cfg.get('hdbscan_min_cluster_size', 5))
        self.hdbscan_min_samp = QSpinBox(); self.hdbscan_min_samp.setRange(1, 100)
        self.hdbscan_min_samp.setValue(self._cfg.get('hdbscan_min_samples', 5))
        self.hdbscan_metric = QComboBox()
        self.hdbscan_metric.addItems(METRIC_OPTIONS)
        self.hdbscan_metric.setCurrentText(
            normalize_metric(self._cfg.get('hdbscan_metric', 'euclidean')))
        self.hdbscan_selection = QComboBox()
        self.hdbscan_selection.addItems(['eom', 'leaf'])
        self.hdbscan_selection.setCurrentText(
            self._cfg.get('hdbscan_cluster_selection_method', 'eom'))
        self.hdbscan_sel_eps = QDoubleSpinBox()
        self.hdbscan_sel_eps.setRange(0.0, 10.0)
        self.hdbscan_sel_eps.setSingleStep(0.05); self.hdbscan_sel_eps.setDecimals(3)
        self.hdbscan_sel_eps.setValue(
            self._cfg.get('hdbscan_cluster_selection_epsilon', 0.0))
        self.hdbscan_alpha = QDoubleSpinBox(); self.hdbscan_alpha.setRange(0.1, 5.0)
        self.hdbscan_alpha.setSingleStep(0.1); self.hdbscan_alpha.setDecimals(3)
        self.hdbscan_alpha.setValue(self._cfg.get('hdbscan_alpha', 1.0))
        self.hdbscan_max_size = QSpinBox(); self.hdbscan_max_size.setRange(0, 100000)
        self.hdbscan_max_size.setValue(self._cfg.get('hdbscan_max_cluster_size', 0))
        self.hdbscan_single = QCheckBox("allow_single_cluster")
        self.hdbscan_single.setChecked(as_flag(
            self._cfg.get('hdbscan_allow_single_cluster'), False))
        f8.addRow("min_cluster_size:", self.hdbscan_min_cluster)
        f8.addRow("min_samples:", self.hdbscan_min_samp)
        f8.addRow("metric:", self.hdbscan_metric)
        f8.addRow("cluster_selection_method:", self.hdbscan_selection)
        f8.addRow("cluster_selection_epsilon:", self.hdbscan_sel_eps)
        f8.addRow("alpha:", self.hdbscan_alpha)
        f8.addRow("max_cluster_size (0 = none):", self.hdbscan_max_size)
        f8.addRow(self.hdbscan_single)
        self._algo_pages['HDBSCAN'] = self.algo_stack.addWidget(p8)

        p3 = QWidget(); f3 = QFormLayout(p3); f3.setContentsMargins(4, 4, 4, 4)
        self.spec_n_neighbors = QSpinBox(); self.spec_n_neighbors.setRange(2, 50)
        self.spec_n_neighbors.setValue(self._cfg.get('spectral_n_neighbors', 10))
        self.spec_affinity = QComboBox()
        self.spec_affinity.addItems(SPECTRAL_AFFINITY_OPTIONS)
        self.spec_affinity.setCurrentText(self._cfg.get('spectral_affinity', 'rbf'))
        self.spec_gamma = QDoubleSpinBox(); self.spec_gamma.setRange(0.001, 100.0)
        self.spec_gamma.setSingleStep(0.1); self.spec_gamma.setDecimals(3)
        self.spec_gamma.setValue(self._cfg.get('spectral_gamma', 1.0))
        self.spec_n_init = QSpinBox(); self.spec_n_init.setRange(1, 50)
        self.spec_n_init.setValue(self._cfg.get('spectral_n_init', 10))
        self.spec_assign_labels = QComboBox()
        self.spec_assign_labels.addItems(['kmeans', 'discretize', 'cluster_qr'])
        self.spec_assign_labels.setCurrentText(
            self._cfg.get('spectral_assign_labels', 'kmeans'))
        f3.addRow("n_neighbors:", self.spec_n_neighbors)
        f3.addRow("affinity:", self.spec_affinity)
        f3.addRow("gamma (rbf):", self.spec_gamma)
        f3.addRow("n_init:", self.spec_n_init)
        f3.addRow("assign_labels:", self.spec_assign_labels)
        self._algo_pages['Spectral'] = self.algo_stack.addWidget(p3)

        p9 = QWidget(); f9 = QFormLayout(p9); f9.setContentsMargins(4, 4, 4, 4)
        self.som_size = QComboBox()
        self.som_size.addItems(SOM_SIZE_OPTIONS)
        self.som_size.setCurrentText(self._cfg.get('som_size', SOM_SIZE_AUTO))
        self.som_size.setToolTip(
            "Auto sizes the map from the data each time it is trained: about "
            "5·√n neurons for n particles, with the sides in the ratio of the "
            "spread along the first two principal components.")
        self.som_size_hint = QLabel()
        self.som_size_hint.setObjectName("somSizeHint")
        self.som_size_hint.setStyleSheet(
            f"font-size: 11px; color: {current_plot_palette()['text_muted']};")
        self.som_rows = QSpinBox(); self.som_rows.setRange(3, SOM_MAX_SIDE)
        self.som_rows.setValue(self._cfg.get('som_rows', 10))
        self.som_cols = QSpinBox(); self.som_cols.setRange(3, SOM_MAX_SIDE)
        self.som_cols.setValue(self._cfg.get('som_cols', 10))
        self._som_manual = (self.som_rows.value(), self.som_cols.value())
        self.som_init = QComboBox()
        self.som_init.addItems(SOM_INIT_OPTIONS)
        self.som_init.setCurrentText(self._cfg.get('som_init', SOM_INIT_LINEAR))
        self.som_init.setToolTip(
            "Linear lays the grid flat on the plane of the first two principal "
            "components, spread over the data. Random starts from random "
            "numbers unrelated to the data.")
        self.som_training = QComboBox()
        self.som_training.addItems(SOM_TRAIN_OPTIONS)
        self.som_training.setCurrentText(self._cfg.get('som_training', SOM_TRAIN_BATCH))
        self.som_training.setToolTip(
            "Batch uses every particle in every round and gives the same map "
            "every time; the neighbourhood starts at a quarter of the map's "
            "longer side and shrinks to 1. Sequential trains on one randomly "
            "picked particle per step, with Sigma, Learning rate and Iterations.")
        self.som_rounds = QSpinBox(); self.som_rounds.setRange(1, 500)
        self.som_rounds.setValue(self._cfg.get('som_rounds', 20))
        self.som_sigma = QDoubleSpinBox(); self.som_sigma.setRange(0.1, SOM_SIGMA_MAX)
        self.som_sigma.setSingleStep(0.1); self.som_sigma.setDecimals(2)
        self.som_sigma.setValue(self._cfg.get('som_sigma', 1.0))
        self._som_seq_sigma = self.som_sigma.value()
        self.som_lr = QDoubleSpinBox(); self.som_lr.setRange(0.01, 1.0)
        self.som_lr.setSingleStep(0.05); self.som_lr.setDecimals(3)
        self.som_lr.setValue(self._cfg.get('som_lr', 0.5))
        self.som_n_iter = QSpinBox(); self.som_n_iter.setRange(100, 20000)
        self.som_n_iter.setSingleStep(500)
        self.som_n_iter.setValue(self._cfg.get('som_n_iter', 2000))
        self.som_final_algo = QComboBox()
        self.som_final_algo.addItems(SOM_FINAL_ALGO_OPTIONS)
        self.som_final_algo.setCurrentText(
            self._cfg.get('som_final_algo', 'Hierarchical (Ward)'))
        f9.addRow("Map size:", self.som_size)
        f9.addRow("", self.som_size_hint)
        f9.addRow("Grid rows:", self.som_rows)
        f9.addRow("Grid cols:", self.som_cols)
        f9.addRow("Start:", self.som_init)
        f9.addRow("Training:", self.som_training)
        f9.addRow("Rounds:", self.som_rounds)
        f9.addRow("Sigma (σ) start:", self.som_sigma)
        f9.addRow("Learning rate:", self.som_lr)
        f9.addRow("Iterations:", self.som_n_iter)
        f9.addRow("Final clustering:", self.som_final_algo)
        self._algo_pages['SOM'] = self.algo_stack.addWidget(p9)
        self.som_size.currentTextChanged.connect(self._sync_som_size)
        self._sync_som_size()
        self.som_training.currentTextChanged.connect(self._sync_som_training)
        for box in (self.som_rows, self.som_cols):
            box.valueChanged.connect(self._sync_som_training)
        self._sync_som_training()

        p4 = QWidget(); f4 = QFormLayout(p4); f4.setContentsMargins(4, 4, 4, 4)
        self.mbkm_n_init = QSpinBox(); self.mbkm_n_init.setRange(1, 50)
        self.mbkm_n_init.setValue(self._cfg.get('mbkm_n_init', 3))
        self.mbkm_batch = QSpinBox(); self.mbkm_batch.setRange(32, 10000)
        self.mbkm_batch.setSingleStep(64)
        self.mbkm_batch.setValue(self._cfg.get('mbkm_batch_size', 1024))
        self.mbkm_max_iter = QSpinBox(); self.mbkm_max_iter.setRange(10, 1000)
        self.mbkm_max_iter.setValue(self._cfg.get('mbkm_max_iter', 100))
        self.mbkm_no_improve = QSpinBox(); self.mbkm_no_improve.setRange(1, 100)
        self.mbkm_no_improve.setValue(
            self._cfg.get('mbkm_max_no_improvement', 10))
        self.mbkm_reassign = QDoubleSpinBox(); self.mbkm_reassign.setRange(0.0, 1.0)
        self.mbkm_reassign.setSingleStep(0.01); self.mbkm_reassign.setDecimals(3)
        self.mbkm_reassign.setValue(
            self._cfg.get('mbkm_reassignment_ratio', 0.01))
        f4.addRow("n_init:", self.mbkm_n_init)
        f4.addRow("batch_size:", self.mbkm_batch)
        f4.addRow("max_iter:", self.mbkm_max_iter)
        f4.addRow("max_no_improvement:", self.mbkm_no_improve)
        f4.addRow("reassignment_ratio:", self.mbkm_reassign)
        self._algo_pages['MiniBatch K-Means'] = self.algo_stack.addWidget(p4)

        p6 = QWidget(); f6 = QFormLayout(p6); f6.setContentsMargins(4, 4, 4, 4)
        self.ms_auto_bw = QCheckBox("Auto bandwidth (estimate_bandwidth)")
        self.ms_auto_bw.setChecked(self._cfg.get('meanshift_auto_bw', True))
        self.ms_bandwidth = QDoubleSpinBox(); self.ms_bandwidth.setRange(0.01, 100.0)
        self.ms_bandwidth.setSingleStep(0.1); self.ms_bandwidth.setDecimals(3)
        self.ms_bandwidth.setValue(self._cfg.get('meanshift_bandwidth', 1.0))
        self.ms_bandwidth.setEnabled(not self.ms_auto_bw.isChecked())
        self.ms_auto_bw.toggled.connect(lambda c: self.ms_bandwidth.setEnabled(not c))
        self.ms_min_bin_freq = QSpinBox(); self.ms_min_bin_freq.setRange(1, 20)
        self.ms_min_bin_freq.setValue(self._cfg.get('meanshift_min_bin_freq', 1))
        self.ms_max_iter = QSpinBox(); self.ms_max_iter.setRange(50, 2000)
        self.ms_max_iter.setValue(self._cfg.get('meanshift_max_iter', 300))
        self.ms_cluster_all = QCheckBox("cluster_all")
        self.ms_cluster_all.setChecked(as_flag(
            self._cfg.get('meanshift_cluster_all'), True))
        f6.addRow(self.ms_auto_bw)
        f6.addRow("bandwidth:", self.ms_bandwidth)
        f6.addRow("min_bin_freq:", self.ms_min_bin_freq)
        f6.addRow("max_iter:", self.ms_max_iter)
        f6.addRow(self.ms_cluster_all)
        self._algo_pages['Mean Shift'] = self.algo_stack.addWidget(p6)

        p_birch = QWidget(); f_birch = QFormLayout(p_birch)
        f_birch.setContentsMargins(4, 4, 4, 4)
        self.birch_threshold = QDoubleSpinBox(); self.birch_threshold.setRange(0.05, 5.0)
        self.birch_threshold.setSingleStep(0.05); self.birch_threshold.setDecimals(3)
        self.birch_threshold.setValue(self._cfg.get('birch_threshold', 0.5))
        self.birch_branching = QSpinBox(); self.birch_branching.setRange(10, 200)
        self.birch_branching.setValue(self._cfg.get('birch_branching_factor', 50))
        f_birch.addRow("threshold:", self.birch_threshold)
        f_birch.addRow("branching_factor:", self.birch_branching)
        self._algo_pages['Birch'] = self.algo_stack.addWidget(p_birch)

        p_optics = QWidget(); f_optics = QFormLayout(p_optics)
        f_optics.setContentsMargins(4, 4, 4, 4)
        self.optics_min_samp = QSpinBox(); self.optics_min_samp.setRange(2, 100)
        self.optics_min_samp.setValue(self._cfg.get('optics_min_samples', 5))
        self.optics_metric = QComboBox()
        self.optics_metric.addItems(METRIC_OPTIONS)
        self.optics_metric.setCurrentText(
            normalize_metric(self._cfg.get('optics_metric', 'euclidean')))
        self.optics_cluster_method = QComboBox()
        self.optics_cluster_method.addItems(['xi', 'dbscan'])
        self.optics_cluster_method.setCurrentText(
            self._cfg.get('optics_cluster_method', 'xi'))
        self.optics_xi = QDoubleSpinBox(); self.optics_xi.setRange(0.001, 0.999)
        self.optics_xi.setSingleStep(0.01); self.optics_xi.setDecimals(3)
        self.optics_xi.setValue(self._cfg.get('optics_xi', 0.05))
        self.optics_max_eps = QDoubleSpinBox()
        self.optics_max_eps.setRange(0.0, 1000.0)
        self.optics_max_eps.setSingleStep(0.5); self.optics_max_eps.setDecimals(3)
        self.optics_max_eps.setValue(self._cfg.get('optics_max_eps', 0.0))
        self.optics_min_cluster = QSpinBox()
        self.optics_min_cluster.setRange(0, 10000)
        self.optics_min_cluster.setValue(
            self._cfg.get('optics_min_cluster_size', 0))
        self.optics_pred_corr = QCheckBox("predecessor_correction")
        self.optics_pred_corr.setChecked(as_flag(
            self._cfg.get('optics_predecessor_correction'), True))
        f_optics.addRow("min_samples:", self.optics_min_samp)
        f_optics.addRow("metric:", self.optics_metric)
        f_optics.addRow("cluster_method:", self.optics_cluster_method)
        f_optics.addRow("xi:", self.optics_xi)
        f_optics.addRow("max_eps (0 = inf):", self.optics_max_eps)
        f_optics.addRow("min_cluster_size (0 = auto):", self.optics_min_cluster)
        f_optics.addRow(self.optics_pred_corr)
        self._algo_pages['OPTICS'] = self.algo_stack.addWidget(p_optics)

        p_gmm = QWidget(); f_gmm = QFormLayout(p_gmm)
        f_gmm.setContentsMargins(4, 4, 4, 4)
        self.gmm_cov = QComboBox()
        self.gmm_cov.addItems(['full', 'tied', 'diag', 'spherical'])
        self.gmm_cov.setCurrentText(self._cfg.get('gmm_covariance_type', 'full'))
        self.gmm_n_init = QSpinBox(); self.gmm_n_init.setRange(1, 20)
        self.gmm_n_init.setValue(self._cfg.get('gmm_n_init', 1))
        self.gmm_init_params = QComboBox()
        self.gmm_init_params.addItems(
            ['kmeans', 'k-means++', 'random', 'random_from_data'])
        self.gmm_init_params.setCurrentText(
            self._cfg.get('gmm_init_params', 'kmeans'))
        self.gmm_tol = QDoubleSpinBox(); self.gmm_tol.setRange(0.000001, 0.1)
        self.gmm_tol.setDecimals(6); self.gmm_tol.setSingleStep(0.0001)
        self.gmm_tol.setValue(self._cfg.get('gmm_tol', 0.001))
        self.gmm_reg_covar = QDoubleSpinBox()
        self.gmm_reg_covar.setRange(0.000000001, 0.01)
        self.gmm_reg_covar.setDecimals(9); self.gmm_reg_covar.setSingleStep(0.000001)
        self.gmm_reg_covar.setValue(self._cfg.get('gmm_reg_covar', 0.000001))
        f_gmm.addRow("covariance_type:", self.gmm_cov)
        f_gmm.addRow("n_init:", self.gmm_n_init)
        f_gmm.addRow("init_params:", self.gmm_init_params)
        f_gmm.addRow("tol:", self.gmm_tol)
        f_gmm.addRow("reg_covar:", self.gmm_reg_covar)
        self._algo_pages['Gaussian Mixture'] = self.algo_stack.addWidget(p_gmm)

        def _switch_page(text):
            """Show the settings panel for the chosen algorithm.

            Args:
                text (str): Algorithm name as it appears in ``ALGORITHMS``.
            """
            idx = self._algo_pages.get(text, 0)
            self.algo_stack.setCurrentIndex(idx)
        self.algo_combo.currentTextChanged.connect(_switch_page)
        _switch_page(self.algo_combo.currentText())

        vl.addWidget(self.algo_stack)
        layout.addWidget(g)

        g = QGroupBox("Evaluation && Metrics")
        fl = QFormLayout(g)
        w = QWidget()
        hl = QHBoxLayout(w)
        hl.setContentsMargins(0, 0, 0, 0)
        self.min_k = QSpinBox()
        self.min_k.setRange(2, 10)
        self.min_k.setValue(self._cfg.get('min_clusters', 2))
        self.min_k.setMaximumWidth(55)
        self.max_k = QSpinBox()
        self.max_k.setRange(3, 500)
        self.max_k.setValue(self._cfg.get('max_clusters', 20))
        self.max_k.setMaximumWidth(55)
        hl.addWidget(QLabel("K from"))
        hl.addWidget(self.min_k)
        hl.addWidget(QLabel("to"))
        hl.addWidget(self.max_k)
        hl.addStretch()
        fl.addRow("K Range:", w)

        self.auto_k = QCheckBox("Auto-select optimal K")
        self.auto_k.setChecked(self._cfg.get('auto_select_k', True))
        fl.addRow(self.auto_k)

        enabled_m = self._cfg.get('enabled_metrics',
                                  list(DEFAULT_METRICS))
        self.metric_cbs = {}
        for m in METRICS:
            cb = QCheckBox(m)
            cb.setChecked(m in enabled_m)
            self.metric_cbs[m] = cb
            fl.addRow(cb)

        bs_w = QWidget()
        bs_hl = QHBoxLayout(bs_w)
        bs_hl.setContentsMargins(0, 0, 0, 0)
        bs_hl.setSpacing(6)
        self.bs_n = QSpinBox()
        self.bs_n.setRange(10, 1000)
        self.bs_n.setSingleStep(10)
        self.bs_n.setValue(self._cfg.get('bootstrap_n', REPEATS))
        self.bs_n.setToolTip(f"How often the particles are drawn again, for Bootstrap K and Stability. "
                             f"{REPEATS} is a quick check; use {MANY_REPEATS} or more for a paper.")
        self.bs_n.setMaximumWidth(70)
        self.bs_seed = QSpinBox()
        self.bs_seed.setRange(0, 2_000_000_000)
        self.bs_seed.setValue(self._cfg.get('bootstrap_seed', 42))
        self.bs_seed.setMaximumWidth(90)
        bs_hl.addWidget(QLabel("n ="))
        bs_hl.addWidget(self.bs_n)
        bs_hl.addWidget(QLabel("seed ="))
        bs_hl.addWidget(self.bs_seed)
        bs_hl.addStretch()
        fl.addRow("Bootstrap:", bs_w)

        layout.addWidget(g)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        outer.addWidget(btns)

    def _build_dr_param_form(self, dim_reduction):
        """Rebuild the reduction-parameter rows for ``dim_reduction``.

        One widget per parameter in :data:`~results.cluster.prep.DR_PARAM_SPECS`,
        seeded from the saved config and falling back to the spec default — the
        value this pipeline used before the parameter was exposed, so an
        untouched project keeps clustering exactly as it did.

        Unlike the sweep tool's cards these are single values, not ranges: the
        clustering tab runs one pipeline, it does not explore a grid.

        Saved values are reused only for the reduction they were saved under.
        ``n_components`` and ``random_state`` exist on several reductions and
        mean different things on each, so a PCA variance ratio of 0.95 carried
        into UMAP would silently become a single component.

        Args:
            dim_reduction (str): The reduction now selected.
        """
        form = getattr(self, 'dr_param_form', None)
        if form is None:
            return
        while form.rowCount():
            form.removeRow(0)
        self.dr_param_widgets = {}
        spec = DR_PARAM_SPECS.get(dim_reduction, {}).get('params', {})
        self.dr_param_box.setVisible(bool(spec))
        if not spec:
            return
        saved = (dict(self._cfg.get('dim_reduction_params') or {})
                 if self._cfg.get('dim_reduction') == dim_reduction else {})
        defaults = dr_defaults(dim_reduction)
        for pname, pspec in spec.items():
            value = saved.get(pname, defaults.get(pname))
            if pspec['kind'] == 'choice':
                w = QComboBox()
                w.addItems([str(o) for o in pspec['options']])
                w.setCurrentText(str(value))
                getter = w.currentText
            elif pspec['kind'] == 'float_range':
                w = QDoubleSpinBox()
                w.setDecimals(int(pspec.get('decimals', 3)))
                w.setRange(float(pspec.get('min', 0.0)),
                           float(pspec.get('max', 1e6)))
                try:
                    w.setValue(float(value))
                except (TypeError, ValueError):
                    w.setValue(float(defaults.get(pname) or 0.0))
                getter = w.value
            else:
                w = QSpinBox()
                w.setRange(int(pspec.get('min', 0)), int(pspec.get('max', 10**6)))
                try:
                    w.setValue(int(value))
                except (TypeError, ValueError):
                    w.setValue(int(defaults.get(pname) or 0))
                getter = w.value
            w.setMaximumWidth(140)
            self.dr_param_widgets[pname] = getter
            form.addRow(pspec['label'] + ':', w)
        if 'n_components' in spec:
            warn = QLabel(
                "'%s' keeps every component, which is what makes PCA a plain "
                "rotation. Choosing fewer discards variance, and the first "
                "thing that usually goes is the rare particle types." % KEEP_ALL)
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#B45309;font-size:10px;")
            form.addRow("", warn)

    def _collect_dr_params(self):
        """Return ``{param: value}`` for the current reduction's widgets."""
        return {p: get() for p, get in
                getattr(self, 'dr_param_widgets', {}).items()}

    def _sync_som_training(self, *_):
        """Enable only the settings the chosen SOM training reads.

        Under Batch the greyed Sigma box shows the width Batch starts from on
        the map size shown above it; the Sequential value is kept aside and
        put back when Sequential is chosen again.
        """
        batch = self.som_training.currentText().startswith('Batch')
        sigma = self.som_sigma
        if batch:
            if sigma.isEnabled():
                self._som_seq_sigma = sigma.value()
            sigma.blockSignals(True)
            sigma.setValue(som_batch_sigma(self.som_rows.value(), self.som_cols.value()))
            sigma.blockSignals(False)
        elif not sigma.isEnabled():
            sigma.setValue(self._som_seq_sigma)
        self.som_rounds.setEnabled(batch)
        for w in (sigma, self.som_lr, self.som_n_iter):
            w.setEnabled(not batch)

    def _som_is_auto(self):
        """Return True when the map size is chosen from the data."""
        return self.som_size.currentText().startswith('Auto')

    def _sync_som_size(self, *_):
        """Lock Grid rows and Grid cols while Map size is Auto, and say why.

        While Auto is chosen the two boxes show the size an Auto map gets on
        the current data, when that is known; the values typed for Manual are
        kept aside and put back when Manual is chosen again.
        """
        auto = self._som_is_auto()
        rows, cols = self.som_rows, self.som_cols
        if auto:
            if rows.isEnabled():
                self._som_manual = (rows.value(), cols.value())
            if self._som_shape:
                r, c, n = self._som_shape
                for box, v in ((rows, r), (cols, c)):
                    box.blockSignals(True)
                    box.setValue(int(v))
                    box.blockSignals(False)
                self.som_size_hint.setText(
                    f"For this data: {r} × {c} = {r * c:,} neurons ({n:,} particles)")
            else:
                self.som_size_hint.setText(
                    "Set from the data each time the map is trained (≈ 5·√n neurons)")
        else:
            if not rows.isEnabled():
                rows.setValue(self._som_manual[0])
                cols.setValue(self._som_manual[1])
            self.som_size_hint.setText("")
        rows.setEnabled(not auto)
        cols.setEnabled(not auto)
        self.som_size_hint.setVisible(auto)
        if hasattr(self, 'som_training'):
            self._sync_som_training()

    def collect(self) -> dict:
        """Collect all widget values into a configuration dictionary.

        Returns:
            dict: Updated configuration with every setting reflected from the
                current widget state; safe to pass directly to
                ``node.config.update()``.
        """
        out = dict(self._cfg)
        out['data_type_display'] = self.data_type.currentText()
        out['y_axis_unit'] = self.y_axis_unit.currentData()
        out['scaling'] = self.scaling.currentText()
        out['dim_reduction'] = self.dim_red.currentText()
        out['dim_reduction_params'] = self._collect_dr_params()
        out['filter_zeros'] = self.filter_zeros.isChecked()
        out['min_particle_type_count'] = self.min_type_count.value()
        out['min_clusters'] = self.min_k.value()
        out['max_clusters'] = self.max_k.value()
        out['auto_select_k'] = self.auto_k.isChecked()
        out['enabled_metrics'] = [m for m, cb in self.metric_cbs.items() if cb.isChecked()]
        out['bootstrap_n']    = self.bs_n.value()
        out['bootstrap_seed'] = self.bs_seed.value()

        selected = self.algo_combo.currentText()
        out['selected_algorithm'] = selected
        out['enabled_algorithms'] = [selected]

        out['kmeans_n_init']    = self.km_n_init.value()
        out['kmeans_max_iter']  = self.km_max_iter.value()
        out['kmeans_tol']       = self.km_tol.value()
        out['kmeans_algorithm'] = self.km_algorithm.currentText()

        out['hier_linkage']          = self.hier_linkage.currentText()
        out['hier_metric']           = self.hier_metric.currentText()

        out['dbscan_eps']         = self.dbscan_eps.value()
        out['dbscan_min_samples'] = self.dbscan_min_samp.value()
        out['dbscan_metric']      = self.dbscan_metric.currentText()
        out['dbscan_algorithm']   = self.dbscan_algorithm.currentText()
        out['dbscan_leaf_size']   = self.dbscan_leaf_size.value()

        out['spectral_n_neighbors'] = self.spec_n_neighbors.value()
        out['spectral_affinity']    = self.spec_affinity.currentText()
        out['spectral_gamma']         = self.spec_gamma.value()
        out['spectral_n_init']        = self.spec_n_init.value()
        out['spectral_assign_labels'] = self.spec_assign_labels.currentText()

        out['mbkm_n_init']      = self.mbkm_n_init.value()
        out['mbkm_batch_size']  = self.mbkm_batch.value()
        out['mbkm_max_iter']    = self.mbkm_max_iter.value()
        out['mbkm_max_no_improvement'] = self.mbkm_no_improve.value()
        out['mbkm_reassignment_ratio'] = self.mbkm_reassign.value()

        out['meanshift_auto_bw']      = self.ms_auto_bw.isChecked()
        out['meanshift_bandwidth']    = self.ms_bandwidth.value()
        out['meanshift_min_bin_freq'] = self.ms_min_bin_freq.value()
        out['meanshift_max_iter']     = self.ms_max_iter.value()
        out['meanshift_cluster_all']  = self.ms_cluster_all.isChecked()

        out['hdbscan_min_cluster_size'] = self.hdbscan_min_cluster.value()
        out['hdbscan_min_samples']      = self.hdbscan_min_samp.value()
        out['hdbscan_metric']           = self.hdbscan_metric.currentText()
        out['hdbscan_cluster_selection_method'] = self.hdbscan_selection.currentText()
        out['hdbscan_cluster_selection_epsilon'] = self.hdbscan_sel_eps.value()
        out['hdbscan_alpha']            = self.hdbscan_alpha.value()
        out['hdbscan_max_cluster_size'] = self.hdbscan_max_size.value()
        out['hdbscan_allow_single_cluster'] = self.hdbscan_single.isChecked()

        out['som_size']       = self.som_size.currentText()
        out['som_init']       = self.som_init.currentText()
        out['som_training']   = self.som_training.currentText()
        out['som_rounds']     = self.som_rounds.value()
        if self._som_is_auto():
            out['som_rows'], out['som_cols'] = self._som_manual
        else:
            out['som_rows']   = self.som_rows.value()
            out['som_cols']   = self.som_cols.value()
        out['som_sigma']      = (self._som_seq_sigma if not self.som_sigma.isEnabled()
                                 else self.som_sigma.value())
        out['som_lr']         = self.som_lr.value()
        out['som_n_iter']     = self.som_n_iter.value()
        out['som_final_algo']      = self.som_final_algo.currentText()

        out['birch_threshold']        = self.birch_threshold.value()
        out['birch_branching_factor'] = self.birch_branching.value()

        out['optics_min_samples']    = self.optics_min_samp.value()
        out['optics_metric']         = self.optics_metric.currentText()
        out['optics_cluster_method'] = self.optics_cluster_method.currentText()
        out['optics_xi']                     = self.optics_xi.value()
        out['optics_max_eps']                = self.optics_max_eps.value()
        out['optics_min_cluster_size']       = self.optics_min_cluster.value()
        out['optics_predecessor_correction'] = self.optics_pred_corr.isChecked()

        out['gmm_covariance_type'] = self.gmm_cov.currentText()
        out['gmm_n_init']      = self.gmm_n_init.value()
        out['gmm_init_params'] = self.gmm_init_params.currentText()
        out['gmm_tol']         = self.gmm_tol.value()
        out['gmm_reg_covar']   = self.gmm_reg_covar.value()

        return out
