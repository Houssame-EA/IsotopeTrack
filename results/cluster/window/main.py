"""The clustering window."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from results.cluster import helper as fit_helper
from results.cluster.best_k import DEFAULT_K_RANGE
from results.cluster.fitter import Fitter
from results.cluster.look import current_plot_palette
from results.cluster.sweep.window import attach_to_dialog
from results.cluster.window.clustering import ClusteringPart
from results.cluster.window.evaluation import EvaluationPart
from results.cluster.window.figure_tools import FigurePart
from results.cluster.window.groups import GroupsPart
from results.cluster.window.overview import OverviewPart
from results.cluster.window.progress import ProgressPart
from results.cluster.window.results import ResultsPart
from results.cluster.window.settings import ClusteringSettingsDialog
from results.cluster.window.stability import StabilityPart
from results.cluster.window.style import soft_accent, window_style
from results.cluster.window.workers import PROGRESS_RESOLUTION
from tools.theme import theme
from widget.windows import release_window

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.main')


class ClusteringDisplayDialog(FigurePart, GroupsPart, OverviewPart, EvaluationPart, StabilityPart,
                              ClusteringPart, ProgressPart, ResultsPart, QDialog):
    """The clustering window: the toolbar, the tabs and the line at the bottom.

    What each part does is in its own file of this package; the computing is
    in ``fitter`` (:class:`~results.cluster.fitter.Fitter`), without a window.
    """

    def __init__(self, node, parent_window=None):
        super().__init__(parent_window)
        self.node = node
        self.fitter = Fitter(node)
        self.parent_window = parent_window
        self.setWindowTitle("Clustering Analysis")
        self.setMinimumSize(1200, 800)
        self.setWindowModality(Qt.NonModal)
        self.setWindowFlags(self.windowFlags() | Qt.Window)

        self.eval_results = {}
        self.final_results = {}
        self.characterisation = {}
        self.optimal_k = None
        self.optimal_algo = None
        self.optimal_per_metric = {}
        self.optimal_algo_per_metric = {}
        self.selected_metric = None
        self.bootstrap_results = {}
        self.bootstrap_stability = {}
        self.cluster_stability = {}
        self._bootstrap_cancel = False
        self.per_sample_eval = {}
        self.per_sample_optk = {}
        self._elements_cache = []
        self._cluster_worker = None
        self._eval_worker = None
        self._bootstrap_worker = None
        self._live_k_timer = QTimer(self)
        self._live_k_timer.setSingleShot(True)
        self._live_k_timer.setInterval(150)
        self._live_k_timer.timeout.connect(self._do_live_k)
        self._tree_info = None
        self.given_names = {}
        self._shown_number = None
        self._overview_window = None

        self._pal = current_plot_palette()
        self._dark = self._pal['dark']

        self._build_ui()
        self._apply_theme()
        self.node.configuration_changed.connect(self._on_node_changed)

        theme.themeChanged.connect(self._on_app_theme_changed)
        attach_to_dialog(self)

        QTimer.singleShot(0, self._restore_saved_results)
        QTimer.singleShot(0, fit_helper.warm)

    def _on_app_theme_changed(self, _name=None):
        """Re-theme the dialog and redraw figures when the app theme changes.

        Connected to the application's ``ThemeManager.themeChanged`` signal so
        switching dark/light anywhere in the app instantly restyles this dialog
        and its plots without needing to reopen it.

        Args:
            _name (str): Palette name emitted by the signal (unused).
        """
        self._pal = current_plot_palette()
        self._dark = self._pal['dark']
        self._apply_theme()
        try:
            if self.eval_results:
                self._refresh_eval_plot()
            if self.final_results:
                self._draw_overview()
            self._show_stability()
        except Exception:
            _itk_log.exception("Handled exception in _on_app_theme_changed")
        try:
            if getattr(self, '_live_tab', None) is not None:
                self._live_tab.apply_theme()
        except Exception:
            _itk_log.exception("Handled exception theming live tab")

    def _apply_theme(self):
        """Apply the active palette to the whole dialog as one stylesheet.

        Builds a single Qt stylesheet from ``self._pal`` covering the dialog,
        toolbar, tabs, combos, spinboxes, slider, checkboxes, progress bar and
        status strip, then sets matplotlib figure facecolors to match so the
        plots blend into the surrounding chrome in both light and dark modes.
        Re-callable at any time (e.g. when the OS theme changes).
        """
        p = self._pal
        self.node.config['_theme'] = dict(p)
        self.node.config['_dark'] = self._dark
        self.setStyleSheet(window_style(p))

        if hasattr(self, 'optimal_label'):
            self.optimal_label.setStyleSheet(
                f"QToolButton {{ font-weight: bold; color: {p['accent']}; padding: 4px 8px; "
                f"font-size: 12px; background: transparent; border: none; border-radius: 6px; }}"
                f"QToolButton:hover {{ background: {soft_accent(p)}; }}"
                f"QToolButton::menu-indicator {{ image: none; width: 0; }}")
        if hasattr(self, 'status'):
            self.status.setStyleSheet(
                f"color: {p['text_muted']}; font-size: 11px; "
                f"padding: 2px 8px; background: transparent;")

        for fig in (getattr(self, n, None) for n in (
                'eval_fig',)):
            if fig is not None:
                fig.patch.set_facecolor(p['plot_bg'])
        for canvas in (getattr(self, n, None) for n in (
                'eval_canvas',)):
            if canvas is not None:
                try:
                    canvas.draw_idle()
                except Exception:
                    _itk_log.exception("Handled exception in _apply_theme")
        if hasattr(self, 'table'):
            self._color_groups()
        if hasattr(self, 'metric_picks_layout') and getattr(self, 'optimal_per_metric', None):
            self._update_metric_picks_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        toolbar = QFrame()
        toolbar.setObjectName("toolbar")
        toolbar.setFixedHeight(84)
        tv = QVBoxLayout(toolbar)
        tv.setContentsMargins(8, 6, 8, 6)
        tv.setSpacing(6)
        tl = QHBoxLayout()
        tl.setSpacing(6)
        tv.addLayout(tl)
        self._toolbar_row = tl
        bl = QHBoxLayout()
        bl.setSpacing(8)
        tv.addLayout(bl)

        self.eval_btn = self._make_btn("① Evaluate K", self._run_evaluation)
        tl.addWidget(self.eval_btn)

        self.bs_btn = self._make_btn("↻ Bootstrap K", self._run_bootstrap)
        self.bs_btn.setEnabled(False)
        self.bs_btn.setToolTip(
            "Resample the data with replacement and rerun K selection "
            "B times. The chip then shows the fraction of bootstraps "
            "that picked the same K — high = stable choice.")
        tl.addWidget(self.bs_btn)

        self.stab_btn = self._make_btn("↻ Stability", self._run_stability)
        self.stab_btn.setEnabled(False)
        self.stab_btn.setToolTip(
            "Refit the selected algorithm on B bootstrap resamples and "
            "score how reproducible each cluster and each particle "
            "assignment is (cluster-wise Jaccard, Hennig 2007).")
        tl.addWidget(self.stab_btn)

        self.optimal_label = QToolButton()
        self.optimal_label.setObjectName("kPicker")
        self.optimal_label.setText("Optimal K: —")
        self.optimal_label.setPopupMode(QToolButton.InstantPopup)
        self.optimal_label.setToolTip("K used by ② Cluster. Click to choose another K.")
        self._k_menu = QMenu(self.optimal_label)
        self._k_menu.aboutToShow.connect(self._fill_k_menu)
        self.optimal_label.setMenu(self._k_menu)
        tl.addWidget(self.optimal_label)

        self.metric_picks_widget = QWidget()
        self.metric_picks_widget.setAttribute(Qt.WA_StyledBackground, True)
        self.metric_picks_widget.setStyleSheet("background: transparent;")
        self.metric_picks_layout = QHBoxLayout(self.metric_picks_widget)
        self.metric_picks_layout.setContentsMargins(0, 0, 8, 0)
        self.metric_picks_layout.setSpacing(4)
        tl.addWidget(self.metric_picks_widget)

        k_title = QLabel("K:")
        k_title.setVisible(False)
        tl.addWidget(k_title)
        start_k = int((getattr(self.node, 'config', {}) or {}).get('live_k', 4))
        start_k = max(DEFAULT_K_RANGE[0], min(DEFAULT_K_RANGE[-1], start_k))
        self.k_combo = QComboBox()
        self.k_combo.setFixedWidth(60)
        self.k_combo.blockSignals(True)
        for k in DEFAULT_K_RANGE:
            self.k_combo.addItem(str(k))
        self.k_combo.setCurrentText(str(start_k))
        self.k_combo.blockSignals(False)
        self.k_combo.currentTextChanged.connect(self._on_k_combo_changed)
        self.k_combo.currentTextChanged.connect(lambda *_: self._update_optimal_label())
        self.k_combo.currentTextChanged.connect(lambda *_: self._refresh_eval_plot_later())
        self.k_combo.setVisible(False)
        tl.addWidget(self.k_combo)

        self.k_slider = QSlider(Qt.Horizontal)
        self.k_slider.setFixedWidth(120)
        self.k_slider.blockSignals(True)
        self.k_slider.setRange(DEFAULT_K_RANGE[0], DEFAULT_K_RANGE[-1])
        self.k_slider.setValue(start_k)
        self.k_slider.blockSignals(False)
        self.k_slider.setToolTip(
            "Drag to change K live (Hierarchical / K-Means only)")
        self.k_slider.valueChanged.connect(self._on_k_slider_changed)
        self.k_slider.setVisible(False)
        tl.addWidget(self.k_slider)

        self.live_k_check = QCheckBox("Live")
        self.live_k_check.setToolTip(
            "Re-cluster live as you drag K.\n"
            "Hierarchical recuts its tree instantly; K-Means refits fast.\n"
            "Other algorithms stay on the Cluster button.")
        self.live_k_check.setEnabled(False)
        self.live_k_check.setVisible(False)
        tl.addWidget(self.live_k_check)

        self.color_by_label = QLabel("Color by")
        tl.addWidget(self.color_by_label)
        self.color_by_combo = QComboBox()
        self.color_by_combo.addItems(['Cluster', 'Sample'])
        self.color_by_combo.setFixedWidth(90)
        self.color_by_combo.setCurrentText(
            self.node.config.get('cluster_color_by', 'Cluster'))
        self.color_by_combo.currentTextChanged.connect(self._on_color_by_changed)
        tl.addWidget(self.color_by_combo)

        self.cluster_btn = self._make_btn("② Cluster", self._run_clustering)
        self.cluster_btn.setObjectName("primaryBtn")
        tl.addWidget(self.cluster_btn)
        self._update_optimal_label()

        tl.addStretch()

        self.export_btn = self._make_btn("Export", self._export_results)
        self.export_btn.setEnabled(False)
        tl.addWidget(self.export_btn)

        self.methods_btn = self._make_btn("Methods", self._export_methods)
        self.methods_btn.setEnabled(False)
        self.methods_btn.setToolTip(
            "Generate a publication-ready methods paragraph and settings "
            "JSON describing this analysis.")
        tl.addWidget(self.methods_btn)

        self._job = None
        self.progress = QProgressBar()
        self.progress.setMinimumWidth(200)
        self.progress.setFixedHeight(24)
        self.progress.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.progress.setRange(0, PROGRESS_RESOLUTION)
        self.progress.setTextVisible(True)
        bl.addWidget(self.progress, 1)
        self.stop_btn = QPushButton("■  Stop")
        self.stop_btn.setObjectName("stopBtn")
        self.stop_btn.setFixedHeight(28)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setToolTip("Stop the clustering work that is running")
        self.stop_btn.clicked.connect(self._stop_current)
        bl.addWidget(self.stop_btn)
        self._bar_timer = QTimer(self)
        self._bar_timer.setInterval(500)
        self._bar_timer.timeout.connect(self._refresh_bar)
        self._bar_timer.start()
        self._refresh_bar()

        layout.addWidget(toolbar)

        self.tabs = QTabWidget()

        self._build_eval_tab()
        self._build_groups_tab()
        self._build_live_tab()
        self._build_stability_tab()

        layout.addWidget(self.tabs)
        self.tabs.currentChanged.connect(self._on_live_tab_shown)

        self.status = QLabel("Ready — connect data and run evaluation")
        self.status.setObjectName("statusbar")
        layout.addWidget(self.status)

        self._update_color_by_visibility()
        self._update_eval_scope_visibility()

    def _make_btn(self, text, slot):
        """Make a toolbar button in the style of the window.

        Args:
            text (str): Button label.
            slot (callable): Called when the button is clicked.

        Returns:
            QPushButton: The button.
        """
        btn = QPushButton(text)
        btn.setObjectName("toolBtn")
        btn.setFixedHeight(30)
        btn.clicked.connect(slot)
        return btn

    def _open_settings(self):
        dlg = ClusteringSettingsDialog(self.node.config, self,
                                       input_data=self.node.input_data,
                                       som_shape=self.fitter.predicted_som_shape())
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.node.config.update(dlg.collect())
            self.fitter.forget_data()
            self._apply_display_settings()
            self._update_live_k_availability()
            try:
                self.node.configuration_changed.emit()
            except Exception:
                _itk_log.exception("Handled exception broadcasting settings")
            self.status.setText("Settings updated — re-run ① Evaluate K if preprocessing changed")

    def _sync_live_tab(self):
        """Push the shared config into the ④ How it works tab.

        Marks it for rebuild and refreshes immediately when it is the visible
        tab; otherwise it updates on next show. Keeps its parameter panel equal
        to the shared configuration at all times.
        """
        lt = getattr(self, '_live_tab', None)
        if lt is None:
            return
        try:
            lt.mark_dirty()
            if self.tabs.currentIndex() == getattr(self, 'live_tab_idx', -1):
                lt.refresh_data()
        except Exception:
            _itk_log.exception("Handled exception syncing live tab")

    def _on_node_changed(self):
        """Prepare the data again next time: the node got other data or settings."""
        self.fitter.forget_data()
        self._update_color_by_visibility()
        self._sync_live_tab()
        try:
            lt = getattr(self, '_live_tab', None)
            if lt is not None:
                lt.mark_dirty()
                if self.tabs.currentIndex() == getattr(self, 'live_tab_idx', -1):
                    lt.refresh_data()
        except Exception:
            _itk_log.exception("Handled exception refreshing live tab on change")

    def _build_live_tab(self):
        """Add the interactive '② Cluster' tab (animated clustering).

        The algorithms can be *watched* building their answer, with
        PCA/t-SNE/UMAP projections and 2-D/3-D views, on the same data the
        other tabs use. The authoritative scikit-learn run (toolbar
        "② Cluster" button) still feeds the strips, heatmap, dendrogram and
        export.

        Fully guarded: if the module fails to import the dialog is completely
        unaffected and simply has no live tab.
        """
        self._live_tab = None
        self.live_tab_idx = -1
        try:
            from results.cluster.live import ClusterLiveTab
        except Exception:
            try:
                from .live import ClusterLiveTab
            except Exception:
                _itk_log.exception("Handled exception importing results.cluster.live")
                return
        try:
            self._live_tab = ClusterLiveTab(self)
            self.live_tab_idx = self.tabs.addTab(self._live_tab, "③ Where is each particle?")
        except Exception:
            _itk_log.exception("Handled exception building live tab")
            self._live_tab = None

    def _on_live_tab_shown(self, idx):
        """Refresh the live view's data when its tab is opened."""
        if (getattr(self, '_live_tab', None) is not None
                and idx == getattr(self, 'live_tab_idx', -1)):
            try:
                self._live_tab.refresh_data()
            except Exception:
                _itk_log.exception("Handled exception refreshing live tab")

    def closeEvent(self, event):
        """Ensure a running clustering worker finishes before teardown.

        Args:
            event (QCloseEvent): The close event forwarded by Qt.
        """
        for attr in ('_cluster_worker', '_eval_worker', '_bootstrap_worker'):
            w = getattr(self, attr, None)
            if w is not None and w.isRunning():
                w.requestInterruption()
                w.quit()
                if not w.wait(5000):
                    w.terminate()
                    w.wait(2000)
        lt = getattr(self, '_live_tab', None)
        backend = getattr(lt, 'backend', None) if lt is not None else None
        if backend is not None:
            try:
                backend.stop()
            except Exception:
                _itk_log.exception("Handled exception stopping the live tab")
        super().closeEvent(event)
