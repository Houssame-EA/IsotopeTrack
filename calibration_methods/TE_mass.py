import json
from pathlib import Path
import numpy as np
from scipy import stats
import pyqtgraph as pg
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QComboBox,
                               QMessageBox, QFileDialog, QTableWidget, QTableWidgetItem, QHeaderView,
                               QCheckBox, QDoubleSpinBox, QGroupBox, QDialog,
                               QMenu, QListView, QAbstractItemView, QTreeView, QSpinBox,
                               QApplication, QScrollArea, QListWidget, QMainWindow, QFrame, QProgressBar, QSplitter, QStackedWidget, QProgressDialog)
from PySide6.QtCore import Qt, Signal
import loading.vitesse_loading
from calibration_methods import calibration_registry
from core.model import Isotope
from ui.busy_lock import busy_until_done, busy_while
from ui.progress import run_in_background
from ui.native_picker import run_native_import
from widget.periodic_table_widget import PeriodicTableWidget
from widget.results_table_view import ResultsTableView
from widget.custom_plot_widget import EnhancedPlotWidget, CalibrationPlotWidget, StyledPlotWidget
from processing.peak_detection import PeakDetection


from save_export.te_store import read_te_channel
from calibration_methods.te_common import (
    section_stylesheet,
    HISTOGRAM_COLORS,
    DETECTION_METHODS, DEFAULT_DETECTION_PARAMS,
    NumericDelegate,
    export_table_to_csv, populate_detection_row,
    read_detection_row, apply_global_method, plot_detection_results,
    plot_raw_signal, set_detection_row_params,
    make_remove_button, style_remove_button, remove_menu_label, remove_menu_icon,
    confirm_remove_samples, mark_project_unsaved, remove_rows_by_name,
    quiet_progress,
    highlight_particle, particle_mass_from_diameter,
    base_stylesheet,
    show_data_source_dialog,
    run_all_fits_on_subset, compute_outlier_indices,
)
from tools.theme import theme
from results.shared_plot_utils import release_window
import logging
_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.TE_mass")
from tools.logging_utils import log_context

class NoWheelDoubleSpinBox(QDoubleSpinBox):
    """QDoubleSpinBox that ignores mouse-wheel to prevent accidental changes."""
    def wheelEvent(self, event): event.ignore()

class NoWheelIntSpinBox(QSpinBox):
    """QSpinBox that ignores mouse-wheel to prevent accidental changes."""
    def wheelEvent(self, event): event.ignore()

class NoWheelComboBox(QComboBox):
    """QComboBox that ignores mouse-wheel to prevent accidental changes."""
    def wheelEvent(self, event): event.ignore()


class CollapsibleSection(QWidget):
    """Themed collapsible panel. Click header to expand/collapse."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self._expanded = True
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 4)
        outer.setSpacing(0)

        self._header = QWidget()
        self._header.setObjectName("collapsibleHeader")
        self._header.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header.mousePressEvent = lambda _e: self.toggle()
        hrow = QHBoxLayout(self._header)
        hrow.setContentsMargins(12, 8, 12, 8)
        hrow.setSpacing(8)
        self._arrow = QLabel("▼")
        self._arrow.setObjectName("collapsibleArrow")
        self._arrow.setFixedWidth(14)
        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("collapsibleTitle")
        self._status_lbl = QLabel("")
        self._status_lbl.setObjectName("collapsibleStatus")
        hrow.addWidget(self._arrow)
        hrow.addWidget(self._title_lbl)
        hrow.addSpacing(16)
        hrow.addWidget(self._status_lbl, 1)
        outer.addWidget(self._header)

        self.content_widget = QWidget()
        self.content_widget.setObjectName("collapsibleContent")
        outer.addWidget(self.content_widget)

    def toggle(self):
        self._expanded = not self._expanded
        self.content_widget.setVisible(self._expanded)
        self._arrow.setText("▼" if self._expanded else "▶")

    def collapse(self, status: str = ""):
        if status: self._status_lbl.setText(status)
        if self._expanded:
            self._expanded = False
            self.content_widget.setVisible(False)
            self._arrow.setText("▶")

    def expand(self):
        if not self._expanded:
            self._expanded = True
            self.content_widget.setVisible(True)
            self._arrow.setText("▼")

    def set_status(self, text: str): self._status_lbl.setText(text)

    @property
    def is_expanded(self): return self._expanded


class MassMethodWidget(QMainWindow):
    calibration_completed = Signal(str, float)
    
    def __init__(self, parent=None):
        """
        Initialize the Mass Method Widget for mass-based calibration.
        
        Args:
            parent: Parent widget for this window
        """
        super().__init__(parent)
        
        self.peak_detector = PeakDetection()
        
        self.particle_folder_paths = []
        self.folder_path = ""
        self.default_diameter = 100
        self.default_density = 0
        self.current_data = {}
        self.detected_particles = {}
        self.detection_params = {}
        self.folder_avg_counts = {}
        self.folder_diameters = {}
        self.folder_densities = {}
        self.calibration_folder_paths = []
        
        self.folder_data = {}  
        self.detection_results = {} 
        self.calibration_data_cache = {}
        self.current_calibration_view = "raw"
        self.sample_name_to_folder = {} 
        self.selected_element = None
        self.all_masses = None
        
        self.current_highlighted_particle = None

        # ── Exclusion regions — particle detection plot ──────────────────
        self._exclusion_regions_by_sample = {}

        # ── Exclusion regions — ionic calibration plot ───────────────────
        self._ionic_cal_exclusions_element = {}
        self._ionic_cal_exclusions_sample  = {}
        self._current_ionic_cal_folder      = None
        self._current_ionic_cal_isotope_key = None

        self.ionic_calibration_result = None
        self.ionic_excluded_folders = set()

        self.default_button_style = ""
        self.modified_button_style = ""
        
        self.initUI()
        self.apply_theme()
        self._theme_cleanup = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_cleanup())
    
    def apply_theme(self, *_):
        """Re-apply themed stylesheet; refresh plots and dynamic labels."""
        p = theme.palette
        self.setStyleSheet(base_stylesheet(p) + section_stylesheet(p))
        for attr in ("remove_particles_btn", "remove_standards_btn"):
            if getattr(self, attr, None) is not None:
                style_remove_button(getattr(self, attr), p)
        for attr in (
            "plot_widget", "regression_plot", "calibration_raw_plot",
            "diameter_distribution_plot",
        ):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    w.setBackground(p.plot_bg)
                except Exception:
                    _itk_log.exception("Handled exception in apply_theme")
        if getattr(self, '_last_regression', None):
            self._draw_regression()
        if getattr(self, '_last_diameters', None):
            self.plot_multiple_diameter_distributions(self._last_diameters)
        for attr in ("folder_status_label", "element_selection_label"):
            lbl = getattr(self, attr, None)
            if lbl is None:
                continue
            if lbl.property("statusOk"):
                lbl.setObjectName("statusOk")
            else:
                lbl.setObjectName("statusMuted")
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)

    def _mark_button_modified(self, button, modified=True):
        """Toggle the 'warning' look on a button to indicate unsaved /
        modified state.  Uses the themed #warningBtn object name so the
        color follows light/dark themes.
        """
        if button is None:
            return
        if modified:
            if button.objectName() != "warningBtn":
                button.setProperty("restingName", button.objectName())
            button.setObjectName("warningBtn")
        else:
            button.setObjectName(button.property("restingName") or "")
        button.style().unpolish(button)
        button.style().polish(button)

    def initUI(self):
        """Single-page collapsible layout replacing the 5-tab structure."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        root = QVBoxLayout(central_widget)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(16, 12, 16, 16)
        page_layout.setSpacing(6)

        self.samples_section = CollapsibleSection("1 ·  Sample Data")
        self._build_samples_content()
        page_layout.addWidget(self.samples_section)

        self.element_section = CollapsibleSection("2 ·  Element Selection")
        self._build_element_content()
        page_layout.addWidget(self.element_section)

        self.detection_section = CollapsibleSection("3 ·  Detection Parameters")
        self._build_detection_content()
        page_layout.addWidget(self.detection_section)

        self._build_plot(page_layout)

        self.results_section = CollapsibleSection("4 ·  Detection Results")
        self._build_detection_results_content()
        page_layout.addWidget(self.results_section)

        self.calibration_section = CollapsibleSection("5 ·  Ionic Calibration")
        self._build_ionic_calibration_content()
        page_layout.addWidget(self.calibration_section)

        self.analysis_section = CollapsibleSection("6 ·  Mass Analysis & Transport Rate")
        self._build_analysis_results_content()
        page_layout.addWidget(self.analysis_section)

        page_layout.addStretch()
        scroll.setWidget(page)
        root.addWidget(scroll)

        self.setWindowTitle("Mass Method Calibration")
        self.setMinimumSize(1200, 900)

        self.periodic_table_widget = None
        self.calibration_folder_paths = []
        self.calibration_results = {}
        self.ignore_concentration_item_changed = False
        
    def _build_samples_content(self):
        """Section 1 — sample folder selection."""
        w = self.samples_section.content_widget
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(8)

        hint = QLabel("Select multiple folders containing particle analysis data. Each folder represents one sample.")
        hint.setWordWrap(True)
        hint.setObjectName("hintLabel")
        layout.addWidget(hint)

        btn_row = QHBoxLayout()
        folder_button = QPushButton("Select Particle Folders")
        folder_button.clicked.connect(self.select_particle_folders)
        folder_button.setMaximumWidth(210)
        self.remove_particles_btn = make_remove_button(
            self.remove_selected_particle_samples,
            "Remove the selected particle samples: their data, detection results and table rows")
        btn_row.addWidget(folder_button)
        btn_row.addStretch()
        btn_row.addWidget(self.remove_particles_btn)
        layout.addLayout(btn_row)

        self.folder_list = QListWidget()
        self.folder_list.setAlternatingRowColors(True)
        self.folder_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.folder_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.folder_list.customContextMenuRequested.connect(self._show_particle_list_menu)
        self.folder_list.itemClicked.connect(self.on_folder_selected)
        self.folder_list.setMinimumHeight(120)
        self.folder_list.setMaximumHeight(180)
        layout.addWidget(self.folder_list)

        self.folder_status_label = QLabel("No folders selected")
        self.folder_status_label.setObjectName("statusMuted")
        self.folder_status_label.setProperty("statusOk", False)
        layout.addWidget(self.folder_status_label)

    def _build_element_content(self):
        """Section 2 — element / isotope selection."""
        w = self.element_section.content_widget
        layout = QHBoxLayout(w)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        self.element_selection_label = QLabel("Selected Element: None")
        self.element_selection_label.setObjectName("statusMuted")
        self.element_selection_label.setProperty("statusOk", False)

        self.element_button = QPushButton("Open Periodic Table")
        self.element_button.clicked.connect(self.show_periodic_table)
        self.element_button.setMaximumWidth(200)
        self.element_button.setEnabled(False)

        hint = QLabel("Right-click an element to select specific isotopes.")
        hint.setObjectName("hintLabel")

        layout.addWidget(QLabel("Element:"))
        layout.addWidget(self.element_button)
        layout.addWidget(self.element_selection_label)
        layout.addSpacing(16)
        layout.addWidget(hint)
        layout.addStretch()
    
    def _build_detection_content(self):
        """Section 3 — 12-column detection parameters + detect button."""
        w = self.detection_section.content_widget
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(8)

        hint = QLabel(
            "Configure detection parameters per sample. "
            "Click a row to preview its signal in the plot below."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hintLabel")
        layout.addWidget(hint)

        global_row = QHBoxLayout()
        global_method_combo = NoWheelComboBox()
        global_method_combo.addItems(DETECTION_METHODS)
        global_method_combo.setCurrentText(DEFAULT_DETECTION_PARAMS["method"])
        apply_global_button = QPushButton("Apply to All Samples")
        apply_global_button.clicked.connect(
            lambda: self.apply_global_detection_params(global_method_combo.currentText())
        )
        global_row.addWidget(QLabel("Global Method:"))
        global_row.addWidget(global_method_combo)
        global_row.addWidget(apply_global_button)
        global_row.addStretch()
        layout.addLayout(global_row)

        self.detection_params_table = QTableWidget()
        self.detection_params_table.setColumnCount(12)
        self.detection_params_table.setHorizontalHeaderLabels([
            'Sample Name', 'Element', 'Detection Method', 'Manual Threshold',
            'Min Points', 'Alpha', 'Sigma', 'Iterative',
            'Window Size', 'Integration Method', 'Split Method', 'Valley Ratio',
        ])
        for col, tip in {
            6:  "Sigma for Compound Poisson LogNormal",
            7:  "Enable iterative background estimation (recommended)",
            8:  "Enable / set rolling-window size for background",
            9:  "Integration baseline: Background / Threshold / Midpoint",
            10: "Peak-splitting algorithm for overlapping particles",
            11: "Valley-to-peak ratio for 1D Watershed (lower = fewer splits); "
                "Auto Watershed (Dev new) sets the split itself",
        }.items():
            item = self.detection_params_table.horizontalHeaderItem(col)
            if item: item.setToolTip(tip)

        for i, w_col in enumerate([150, 120, 130, 120, 100, 100, 75, 75, 175, 140, 130, 105]):
            self.detection_params_table.setColumnWidth(i, w_col)
        self.detection_params_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.detection_params_table.setAlternatingRowColors(True)
        self.detection_params_table.setMinimumHeight(150)
        self.detection_params_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.detection_params_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.detection_params_table.itemSelectionChanged.connect(self.on_detection_params_selection_changed)
        layout.addWidget(self.detection_params_table)

        self.detect_button = QPushButton("Detect Particles for All Samples")
        self.detect_button.setObjectName("fbPrimary")
        self.detect_button.clicked.connect(self.detect_particles_all_samples)
        self.detect_button.setMinimumHeight(40)
        self.detect_button.setEnabled(False)
        layout.addWidget(self.detect_button)

    def _build_plot(self, parent_layout):
        """Always-visible signal visualization plot."""
        plot_group = QGroupBox("Signal Visualization")
        plot_layout = QVBoxLayout(plot_group)
        plot_layout.setSpacing(6)

        controls_row = QHBoxLayout()
        self.sample_combo = NoWheelComboBox()
        self.sample_combo.currentTextChanged.connect(lambda _t: self.update_sample_visualization())
        self.visualization_status_label = QLabel("Click a sample row above to preview its signal")
        self.visualization_status_label.setObjectName("hintLabel")
        controls_row.addWidget(QLabel("Sample:"))
        controls_row.addWidget(self.sample_combo)
        controls_row.addWidget(self.visualization_status_label)
        controls_row.addStretch()
        plot_layout.addLayout(controls_row)

        self.plot_widget = EnhancedPlotWidget()
        self.plot_widget.setBackground(theme.palette.plot_bg)
        self.plot_widget.setMinimumHeight(280)
        plot_layout.addWidget(self.plot_widget)

        try:
            self.plot_widget.exclusionRegionsChanged.connect(
                self._on_exclusion_regions_changed)
        except Exception as e:
            _itk_log.exception("Handled exception in _build_plot")
            _itk_log.error(f"Could not connect plot exclusionRegionsChanged: {e}")
        parent_layout.addWidget(plot_group)

    def _build_detection_results_content(self):
        """Section 4 — results table (left) | file info table (right)."""
        w = self.results_section.content_widget
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.setSpacing(6)
        left_hdr = QLabel("Detection Results")
        left_hdr.setObjectName("panelHeader")
        ll.addWidget(left_hdr)
        ll.addWidget(self._hint("Click a particle row to zoom in on it in the plot above."))
        self.results_table = ResultsTableView()
        self.results_table.set_table(self._RESULT_HEADERS, [])
        self.results_table.horizontalHeader().setStretchLastSection(True)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.selectionModel().selectionChanged.connect(
            lambda *_: self.highlight_selected_particle())
        self.results_table.setMinimumHeight(200)
        ll.addWidget(self.results_table)
        export_btn = QPushButton("Export Data to CSV")
        export_btn.clicked.connect(self.export_to_csv)
        ll.addWidget(export_btn, alignment=Qt.AlignmentFlag.AlignRight)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        rl.setSpacing(6)
        right_hdr = QLabel("File Information")
        right_hdr.setObjectName("panelHeader")
        rl.addWidget(right_hdr)
        self.file_info_table = QTableWidget()
        self.file_info_table.setColumnCount(4)
        self.file_info_table.setHorizontalHeaderLabels([
            'File Name', 'Diameter (nm)', 'Density (g/cm³)', 'Avg Total Count'
        ])
        self.file_info_table.horizontalHeader().setStretchLastSection(True)
        self.file_info_table.setAlternatingRowColors(True)
        self.file_info_table.setMinimumHeight(200)
        self.file_info_table.itemChanged.connect(self._on_file_info_edited)
        rl.addWidget(self._hint(
            "Files with the same diameter are averaged into one point (mean ± SD). "
            "Type -1 as the diameter to leave a file out of the calibration."))
        rl.addWidget(self.file_info_table)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([600, 400])
        layout.addWidget(splitter)

    @staticmethod
    def _hint(text: str) -> QLabel:
        """Convenience: create a styled hint label.
        Args:
            text (str): Text string.
        """
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setObjectName("hintLabel")
        return lbl
    
    def _build_analysis_results_content(self):
        """Section 6 — Mass Analysis regression + Transport Rate + Diameter Distribution."""
        w = self.analysis_section.content_widget
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(10)

        # ── Regression plot ────────────────────────────────────────────
        reg_hdr = QLabel("Particle Mass Analysis")
        reg_hdr.setObjectName("panelHeader")
        layout.addWidget(reg_hdr)

        self.regression_plot = StyledPlotWidget()
        self.regression_plot.setLabel('left', 'Average Counts')
        self.regression_plot.setLabel('bottom', 'Particle Mass', units='fg')
        self.regression_plot.setMinimumHeight(320)
        self.regression_plot.legend.anchor((1, 1), (1, 1), offset=(-20, -60))
        layout.addWidget(self.regression_plot)

        self.calculate_button = QPushButton("Calculate Mass and Regression")
        self.calculate_button.setObjectName("fbPrimary")
        self.calculate_button.clicked.connect(self.calculate_mass_and_regression)
        self.calculate_button.setMinimumHeight(40)
        layout.addWidget(self.calculate_button)

        # ── Transport rate ─────────────────────────────────────────────
        tr_hdr = QLabel("Calibrated Transport Rate")
        tr_hdr.setObjectName("panelHeader")
        layout.addWidget(tr_hdr)

        self.transport_rate_table = QTableWidget()
        self.transport_rate_table.setColumnCount(4)
        self.transport_rate_table.setHorizontalHeaderLabels([
            "Particle Calibration Slope", "Ionic Calibration Slope",
            "Calibrated Transport Rate (μL/s)", "R² (Ionic Calibration)",
        ])
        self.transport_rate_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.transport_rate_table.setAlternatingRowColors(True)
        layout.addWidget(self.transport_rate_table)

        calc_tr_btn = QPushButton("Calculate Transport Rate")
        calc_tr_btn.setObjectName("fbPrimary")
        calc_tr_btn.clicked.connect(self.calculate_transport_rate)
        calc_tr_btn.setMinimumHeight(40)
        layout.addWidget(calc_tr_btn)

        # ── Diameter distribution ──────────────────────────────────────
        diam_hdr = QLabel("Particle Size Distribution")
        diam_hdr.setObjectName("panelHeader")
        layout.addWidget(diam_hdr)

        self.diameter_distribution_plot = StyledPlotWidget()
        self.diameter_distribution_plot.setLabel('left', 'Particles')
        self.diameter_distribution_plot.setLabel('bottom', 'Diameter', units='nm')
        self.diameter_distribution_plot.setMinimumHeight(320)
        layout.addWidget(self.diameter_distribution_plot)
    
    def _build_ionic_calibration_content(self):
        """Section 5 — Ionic calibration setup + visualization."""
        w = self.calibration_section.content_widget
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(8)

        # ── Setup controls ─────────────────────────────────────────────
        setup_hdr = QLabel("Ionic Calibration Setup")
        setup_hdr.setObjectName("panelHeader")
        layout.addWidget(setup_hdr)

        folder_controls = QHBoxLayout()
        folder_button = QPushButton("Select Calibration Folders")
        folder_button.clicked.connect(self.select_calibration_folders)
        folder_button.setMaximumWidth(250)
        folder_controls.addWidget(folder_button)
        auto_fill_btn = QPushButton("Auto-Fill Concentrations")
        auto_fill_btn.clicked.connect(self.auto_fill_concentrations)
        auto_fill_btn.setToolTip("Auto-detect concentrations from sample names")
        folder_controls.addWidget(auto_fill_btn)
        fill_m1_btn = QPushButton("Fill Selected with -1")
        fill_m1_btn.clicked.connect(self.set_selected_cells_to_minus_one)
        fill_m1_btn.setToolTip("Fill selected cells with -1 to exclude from calibration")
        folder_controls.addWidget(fill_m1_btn)
        folder_controls.addStretch()
        self.remove_standards_btn = make_remove_button(
            self.remove_selected_standards,
            "Remove every standard that has a selected cell: its data, concentration and points in the fit")
        folder_controls.addWidget(self.remove_standards_btn)
        layout.addLayout(folder_controls)

        layout.addWidget(self._hint(
            "Select folders containing ionic standard solutions. "
            "Enter concentrations or use auto-fill. Set to -1 to exclude."
        ))

        self.concentration_table = QTableWidget()
        self.concentration_table.setColumnCount(3)
        self.concentration_table.setHorizontalHeaderLabels(["Sample", "Concentration [ppb]", "Unit"])
        self.concentration_table.setMinimumHeight(200)
        self.concentration_table.setAlternatingRowColors(True)
        self.concentration_table.setColumnWidth(0, 200)
        self.concentration_table.setColumnWidth(1, 150)
        self.concentration_table.setColumnWidth(2, 100)
        self.concentration_table.horizontalHeader().setStretchLastSection(True)
        self.concentration_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.concentration_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.concentration_table.customContextMenuRequested.connect(self.show_concentration_context_menu)
        self.concentration_table.cellClicked.connect(self.on_concentration_table_clicked)
        layout.addWidget(self.concentration_table)

        method_row = QHBoxLayout()
        method_row.addWidget(QLabel("Calibration Method:"))
        self.calibration_method_combo = QComboBox()
        self.calibration_method_combo.addItems(['Force through zero', 'Simple linear', 'Weighted'])
        self.calibration_method_combo.setCurrentText('Force through zero')
        method_row.addWidget(self.calibration_method_combo)
        method_row.addStretch()
        layout.addLayout(method_row)

        calibrate_btn = QPushButton("Calculate Calibration")
        calibrate_btn.setObjectName("fbPrimary")
        calibrate_btn.clicked.connect(self.calculate_calibration)
        calibrate_btn.setMinimumHeight(40)
        layout.addWidget(calibrate_btn)

        # ── Visualization ──────────────────────────────────────────────
        vis_hdr = QLabel("Sample Data Visualization")
        vis_hdr.setObjectName("panelHeader")
        layout.addWidget(vis_hdr)

        vis_controls = QHBoxLayout()
        vis_controls.addWidget(QLabel("Selected Sample:"))
        self.calibration_sample_label = QLabel("Click a sample row above to view its data")
        self.calibration_sample_label.setObjectName("hintLabel")
        vis_controls.addWidget(self.calibration_sample_label)
        vis_controls.addStretch()
        self.view_toggle_button = QPushButton("📈 Show Calibration")
        self.view_toggle_button.clicked.connect(self.toggle_calibration_view)
        self.view_toggle_button.setMaximumWidth(150)
        self.view_toggle_button.setEnabled(False)
        vis_controls.addWidget(self.view_toggle_button)
        layout.addLayout(vis_controls)

        self.ionic_exclusion_status_label = QLabel("")
        self.ionic_exclusion_status_label.setObjectName("hintLabel")
        layout.addWidget(self.ionic_exclusion_status_label)

        self.calibration_raw_plot = EnhancedPlotWidget()
        self.calibration_raw_plot.setBackground(theme.palette.plot_bg)
        self.calibration_raw_plot.setLabel('left', 'Counts')
        self.calibration_raw_plot.setLabel('bottom', 'Time (s)')
        self.calibration_raw_plot.showGrid(x=True, y=True, alpha=0.3)
        self.calibration_raw_plot.setMinimumHeight(250)

        self.calibration_widget = CalibrationPlotWidget()
        self.calibration_widget.setMinimumHeight(250)
        self.calibration_widget.point_exclusion_toggled.connect(
            self.on_calibration_point_exclusion_toggled)

        self._calibration_plot_stack = QStackedWidget()
        self._calibration_plot_stack.addWidget(self.calibration_raw_plot)
        self._calibration_plot_stack.addWidget(self.calibration_widget)
        layout.addWidget(self._calibration_plot_stack)

        try:
            self.calibration_raw_plot.exclusionRegionsChanged.connect(
                self._on_ionic_calibration_exclusion_changed)
        except Exception as e:
            _itk_log.exception("Handled exception in _build_ionic_calibration_content")
            _itk_log.error(f"Could not connect calibration_raw_plot exclusionRegionsChanged: {e}")
        

    def show_periodic_table(self):
     
        if not self.periodic_table_widget:
            self.periodic_table_widget = PeriodicTableWidget()
            self.periodic_table_widget.selection_confirmed.connect(
                self._handle_selection_confirmed
            )
            if self.all_masses:
                self.periodic_table_widget.update_available_masses(self.all_masses)

        self.periodic_table_widget.show()
        self.periodic_table_widget.raise_()
        
    def _handle_selection_confirmed(self, selected_data):
        if not selected_data:
            return
        element_symbol = next(iter(selected_data.keys()))
        isotope_masses = selected_data[element_symbol]
        element = next((e for e in self.periodic_table_widget.get_elements()
                        if e['symbol'] == element_symbol), None)
        if element and isotope_masses:
            element['selected_isotope'] = isotope_masses[0]
            self.on_element_selected(element)
    
    def update_folder_list(self):
        """
        Update the folder list widget with selected folders - supports folders, CSV, and TOFWERK.
        
        Populates the list with sample names and status, updates the status label
        with count of valid samples, with appropriate icons for different data sources.
        """
        self.folder_list.clear()
        valid_count = 0
        csv_count = 0
        tofwerk_count = 0
        folder_count = 0
        
        for folder in self.particle_folder_paths:
            sample_name = self.folder_data[folder].get('sample_name', Path(folder).name)
            status = self.folder_data[folder].get('status', 'Unknown')
            
            if str(folder).lower().endswith(('.csv', '.txt', '.xls', '.xlsx', '.xlsm', '.xlsb')):
                icon = "📄"
                if status == 'Loaded':
                    csv_count += 1
            elif self.folder_data[folder].get('is_tofwerk'):
                icon = "⚗️"
                if status == 'Loaded':
                    tofwerk_count += 1
            else:
                icon = "📁"
                if status == 'Loaded':
                    folder_count += 1
                
            if status == 'Loaded':
                valid_count += 1
                    
            self.folder_list.addItem(f"{icon} {sample_name} - {status}")
        
        status_parts = []
        if folder_count > 0:
            status_parts.append(f"{folder_count} folders")
        if csv_count > 0:
            status_parts.append(f"{csv_count} CSV files")
        if tofwerk_count > 0:
            status_parts.append(f"{tofwerk_count} TOFWERK files")
        
        status_text = f"{valid_count} valid samples loaded"
        if status_parts:
            status_text += f" ({', '.join(status_parts)})"
        
        self.folder_status_label.setText(status_text)
        self.folder_status_label.setObjectName("statusOk")
        self.folder_status_label.setProperty("statusOk", True)
        self.folder_status_label.style().unpolish(self.folder_status_label)
        self.folder_status_label.style().polish(self.folder_status_label)

        if valid_count > 0 and hasattr(self, 'samples_section'):
            names = [
                self.folder_data[f].get('sample_name', Path(f).name)
                for f in self.particle_folder_paths
                if self.folder_data[f].get('status') == 'Loaded'
            ]
            preview = ', '.join(names[:3])
            if len(names) > 3:
                preview += f'  +{len(names) - 3} more'
            self.samples_section.collapse(f"{valid_count} samples  —  {preview}")

    def enable_ui_elements(self):
        """
        Enable UI elements after successful folder loading.
        
        Enables element selection button and populates sample combo box with
        loaded sample data.
        """
        self.element_button.setEnabled(True)
        
        self.sample_combo.clear()
        for folder_path in self.particle_folder_paths:
            if self.folder_data[folder_path].get('status') == 'Loaded':
                sample_name = self.folder_data[folder_path].get('sample_name', Path(folder_path).name)
                self.sample_combo.addItem(sample_name, folder_path)

    def on_element_selected(self, element):
        """
        Handle element selection from periodic table.
        
        Args:
            element: Dictionary containing element data with isotope information
            
        Stores selected element, updates default density, loads element data for all samples,
        and updates detection parameters table.
        """
        self.selected_element = element
        
        if 'density' in element and element['density'] > 0:
            self.default_density = element['density']
        
        if 'selected_isotope' in element:
            selected_mass = element['selected_isotope']
            isotope_data = next((iso for iso in element['isotopes'] 
                            if isinstance(iso, dict) and iso['mass'] == selected_mass), None)
            abundance = isotope_data.get('abundance', 0) if isotope_data else 0
            
            self.element_selection_label.setText(
                f"Selected Element: {element['symbol']} - {Isotope(selected_mass, element['symbol']).name} ({abundance:.1f}%)"
            )
            self.element_selection_label.setObjectName("statusOk")
            self.element_selection_label.setProperty("statusOk", True)
            self.element_selection_label.style().unpolish(self.element_selection_label)
            self.element_selection_label.style().polish(self.element_selection_label)
            
            self.load_element_data_for_all_samples()
            self.update_detection_parameters_table()
            self._show_raw_signal_for_new_element()

            if hasattr(self, 'element_section'):
                sym  = element['symbol']
                mass = int(round(element.get('selected_isotope', 0)))
                abun = abundance if 'abundance' in dir() else 0
                self.element_section.collapse(
                    f"{sym}  —  {mass}{sym}"
                    + (f"  ({abun:.1f}%)" if abun else "")
                )
        else:
            if element['isotopes']:
                if isinstance(element['isotopes'][0], dict):
                    self.selected_element['selected_isotope'] = element['isotopes'][0]['mass']
                else:
                    self.selected_element['selected_isotope'] = element['isotopes'][0]
                self.load_element_data_for_all_samples()

    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def load_element_data_for_all_samples(self):
        """
        Load element data for all samples - supports NU folders, CSV files, and TOFWERK files.
        
        Extracts isotope signal data for the selected element from all valid sample folders,
        calculates time arrays, and stores processed data for detection.
        """
        if not self.selected_element or 'selected_isotope' not in self.selected_element:
            return
            
        selected_mass = self.selected_element['selected_isotope']
        
        progress = QProgressDialog("Loading element data for all samples...", "Cancel", 
                                0, len(self.particle_folder_paths), self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(500)
        quiet_progress(self, progress)
        n_folders = len(self.particle_folder_paths)

        for i, folder_path in enumerate(self.particle_folder_paths):
            progress.setValue(i)
            sample_name = self.folder_data[folder_path].get('sample_name', Path(folder_path).name)
            progress.setLabelText(
                f"Processing {sample_name} ({i + 1}/{n_folders})...")
            QApplication.processEvents()
            
            if progress.wasCanceled():
                break
                
            if self.folder_data[folder_path].get('status') != 'Loaded':
                continue
                
            try:
                stored = self._project_info_for(folder_path)
                from_project = None
                if stored is not None:
                    try:
                        from_project = read_te_channel(self._project_store[0], stored, selected_mass)
                    except (ValueError, KeyError, OSError):
                        from_project = None
                if from_project is not None:
                    isotope_signal, closest_mass, mass_index = from_project
                    dwell_time = float(stored.get('dwell') or 0.0)
                    time_array = np.arange(len(isotope_signal)) * dwell_time
                    self.folder_data[folder_path].update({
                        'isotope_signal': isotope_signal,
                        'time_array': time_array,
                        'dwell_time': dwell_time,
                        'mass_index': mass_index,
                        'selected_mass': closest_mass,
                        'total_acquisition_time': time_array[-1] + dwell_time if len(time_array) > 0 else 0
                    })
                elif self.folder_data[folder_path].get('source_type') == 'csv':
                    entry = self.folder_data[folder_path]
                    masses = np.asarray(entry['masses'], dtype=float)
                    mass_index = int(np.argmin(np.abs(masses - selected_mass)))
                    closest_mass = masses[mass_index]
                    if abs(closest_mass - selected_mass) > 1.0:
                        raise ValueError(
                            f"No suitable isotope found for mass {selected_mass:.4f}. "
                            f"Closest available: {closest_mass:.4f}")
                    isotope_signal = np.asarray(entry['signals'])[:, mass_index]
                    time_array = np.asarray(entry.get('time_array'), dtype=float)
                    if time_array.ndim == 0 or len(time_array) != len(isotope_signal):
                        time_array = np.arange(len(isotope_signal), dtype=float)
                    dwell_time = float(np.median(np.diff(time_array))) if len(time_array) > 1 else 0.0
                    entry.update({
                        'full_masses': masses,
                        'isotope_signal': isotope_signal,
                        'time_array': time_array,
                        'dwell_time': dwell_time,
                        'mass_index': mass_index,
                        'selected_mass': closest_mass,
                        'total_acquisition_time': time_array[-1] + dwell_time if len(time_array) > 0 else 0
                    })
                elif self.folder_data[folder_path].get('is_tofwerk'):
                    try:
                        h5_path = Path(folder_path)
                        
                        data, info, dwell_time = loading.tofwerk_loading.read_tofwerk_file(h5_path)
                        
                        if 'mass' in info.dtype.names:
                            masses = info['mass']
                        else:
                            masses = np.array([float(label.decode() if isinstance(label, bytes) else label) 
                                            for label in info['label']])
                        mass_index = np.argmin(np.abs(masses - selected_mass))
                        closest_mass = masses[mass_index]
                        
                        if abs(closest_mass - selected_mass) > 1.0:
                            raise ValueError(f"No suitable isotope found for mass {selected_mass:.4f}. Closest available: {closest_mass:.4f}")
                        
                        if hasattr(data.dtype, 'names') and data.dtype.names:
                            field_name = data.dtype.names[mass_index]
                            isotope_signal = data[field_name]
                        else:
                            isotope_signal = data[:, mass_index]
                        
                        time_array = np.arange(len(isotope_signal)) * dwell_time
                        
                        self.folder_data[folder_path].update({
                            'full_masses': masses,
                            'isotope_signal': isotope_signal,
                            'time_array': time_array,
                            'dwell_time': dwell_time,
                            'mass_index': mass_index,
                            'total_acquisition_time': time_array[-1] + dwell_time if len(time_array) > 0 else 0
                        })
                        
                    except Exception as load_error:
                        raise ValueError(f"Error loading TOFWERK data: {load_error!s}")
                
                else:
                    masses, signals, run_info = run_in_background(
                        loading.vitesse_loading.read_nu_directory,
                        path=folder_path,
                        autoblank=True,
                        raw=False
                    )
                    
                    mass_index = np.argmin(np.abs(masses - selected_mass))
                    
                    isotope_signal = signals[:, mass_index]
                    
                    acqtime = run_info["SegmentInfo"][0]["AcquisitionPeriodNs"] * 1e-9
                    accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
                    dwell_time = acqtime * accumulations
                    time_array = np.arange(len(isotope_signal)) * dwell_time
                    
                    self.folder_data[folder_path].update({
                        'full_masses': masses,
                        'full_signals': signals,
                        'isotope_signal': isotope_signal,
                        'time_array': time_array,
                        'dwell_time': dwell_time,
                        'mass_index': mass_index,
                        'total_acquisition_time': time_array[-1] + dwell_time if len(time_array) > 0 else 0
                    })
                    
            except Exception as e:
                QMessageBox.warning(self, "Data Loading Error", 
                                f"Error loading data for {sample_name}: {e!s}")
        
        progress.setValue(len(self.particle_folder_paths))
        
    
    def update_detection_parameters_table(self):
        """Update detection parameters table with all samples.

        Populates table with default detection parameters for each valid sample including
        method selection, thresholds and statistical parameters.
        """
        if not self.selected_element:
            return
            
        valid_samples = [f for f in self.particle_folder_paths if self.folder_data[f].get('status') == 'Loaded']
        self.detection_params_table.setRowCount(len(valid_samples))
        
        element = self.selected_element
        isotope = self.selected_element['selected_isotope']
        display_label = Isotope(isotope, element['symbol']).name
        
        for i, folder_path in enumerate(valid_samples):
            sample_name = self.folder_data[folder_path].get('sample_name', Path(folder_path).name)
            populate_detection_row(self.detection_params_table, i, sample_name, display_label)

            # ── Col 6: Sigma ───────────────────────────────────────────
            sigma_spin = NoWheelDoubleSpinBox()
            sigma_spin.setRange(0.01, 2.0); sigma_spin.setDecimals(3)
            sigma_spin.setSingleStep(0.01); sigma_spin.setValue(0.55)
            sigma_spin.setToolTip("Sigma for Compound Poisson LogNormal threshold")
            self.detection_params_table.setCellWidget(i, 6, sigma_spin)

            # ── Col 7: Iterative ───────────────────────────────────────
            iter_cb = QCheckBox(); iter_cb.setChecked(True)
            iter_cb.setToolTip("Enable iterative background estimation (recommended)")
            self.detection_params_table.setCellWidget(i, 7, iter_cb)

            # ── Col 8: Window Size ─────────────────────────────────────
            ws_container = QWidget()
            ws_layout = QHBoxLayout(ws_container)
            ws_layout.setContentsMargins(2, 2, 2, 2); ws_layout.setSpacing(3)
            ws_cb = QCheckBox(); ws_cb.setChecked(False)
            ws_cb.setToolTip("Enable custom rolling-window for background")
            ws_sb = NoWheelIntSpinBox()
            ws_sb.setRange(500, 100_000); ws_sb.setValue(5000)
            ws_sb.setSingleStep(100); ws_sb.setEnabled(False)
            ws_cb.stateChanged.connect(ws_sb.setEnabled)
            ws_layout.addWidget(ws_cb); ws_layout.addWidget(ws_sb)
            self.detection_params_table.setCellWidget(i, 8, ws_container)

            # ── Col 9: Integration Method ──────────────────────────────
            int_combo = NoWheelComboBox()
            int_combo.addItems(["Background", "Threshold", "Midpoint"])
            self.detection_params_table.setCellWidget(i, 9, int_combo)

            # ── Col 10: Split Method ───────────────────────────────────
            split_combo = NoWheelComboBox()
            split_combo.addItems(["No Splitting", "1D Watershed", "Auto Watershed (Dev new)"])
            split_combo.setCurrentText("1D Watershed")
            split_combo.setToolTip(
                "Algorithm used to split overlapping peaks:\n"
                "  No Splitting – keep merged peaks as-is\n"
                "  1D Watershed – split at valleys between peaks\n"
                "  Auto Watershed (Dev new) – split when the valley dip is larger than\n"
                "    the counting noise, then share the counts with fitted peak shapes"
            )
            self.detection_params_table.setCellWidget(i, 10, split_combo)

            # ── Col 11: Valley Ratio ───────────────────────────────────
            valley_spin = NoWheelDoubleSpinBox()
            valley_spin.setRange(0.01, 0.99); valley_spin.setDecimals(2)
            valley_spin.setSingleStep(0.05); valley_spin.setValue(0.50)
            valley_spin.setToolTip("Valley-to-peak ratio for 1D Watershed splitting")
            valley_spin.setEnabled(split_combo.currentText() == "1D Watershed")
            split_combo.currentTextChanged.connect(
                lambda text, vs=valley_spin: vs.setEnabled(text == "1D Watershed")
            )
            self.detection_params_table.setCellWidget(i, 11, valley_spin)
        
        self.detect_button.setEnabled(True)

    def apply_global_detection_params(self, method):
        """Apply global detection method to all samples.

        Args:
            method (str): Detection method name to apply to all sample rows.
        """
        apply_global_method(self.detection_params_table, method)

    # ── Exclusion region helpers — particle detection plot ───────────────

    def _visible_exclusion_entries_for(self, sample_name):
        """Return stored exclusion entries for *sample_name* (empty list if none)."""
        return self._exclusion_regions_by_sample.get(sample_name, [])

    def _on_exclusion_regions_changed(self):
        """Sync particle-detection plot bands into the bookkeeping store."""
        sample_name = self.sample_combo.currentText()
        if not sample_name:
            return
        try:
            plot_regions = self.plot_widget.get_exclusion_regions()
        except Exception as e:
            _itk_log.exception("Handled exception in _on_exclusion_regions_changed")
            _itk_log.error(f"get_exclusion_regions failed: {e}")
            return
        self._exclusion_regions_by_sample[sample_name] = [
            {'bounds': (float(lo), float(hi)), 'scope': 'sample', 'element_key': None}
            for lo, hi, _sc in plot_regions
        ]

    def _rebuild_plot_exclusion_regions(self):
        """Redraw particle-detection exclusion bands when switching sample."""
        sample_name = self.sample_combo.currentText()
        if not sample_name:
            return
        entries = self._exclusion_regions_by_sample.get(sample_name, [])
        regions = [{'x0': e['bounds'][0], 'x1': e['bounds'][1]} for e in entries]
        try:
            try:
                self.plot_widget.exclusionRegionsChanged.disconnect(
                    self._on_exclusion_regions_changed)
            except Exception:
                _itk_log.exception("Handled exception in _rebuild_plot_exclusion_regions")
            self.plot_widget.set_exclusion_regions(regions)
        finally:
            try:
                self.plot_widget.exclusionRegionsChanged.connect(
                    self._on_exclusion_regions_changed)
            except Exception:
                _itk_log.exception("Handled exception in _rebuild_plot_exclusion_regions")

    # ── Exclusion region helpers — ionic calibration plot ────────────────

    def _on_ionic_calibration_exclusion_changed(self):
        """Persist ionic-calibration plot bands into the time-exclusion dicts."""
        folder      = self._current_ionic_cal_folder
        isotope_key = self._current_ionic_cal_isotope_key
        if not folder or not isotope_key:
            return
        try:
            regions = self.calibration_raw_plot.get_exclusion_regions()
        except Exception as e:
            _itk_log.exception("Handled exception in _on_ionic_calibration_exclusion_changed")
            _itk_log.error(f"calibration_raw_plot.get_exclusion_regions failed: {e}")
            return

        elem_regions   = [(float(lo), float(hi)) for lo, hi, sc in regions if sc == 'element']
        sample_regions = [(float(lo), float(hi)) for lo, hi, sc in regions if sc == 'sample']

        key = (folder, isotope_key)
        if elem_regions:
            self._ionic_cal_exclusions_element[key] = elem_regions
        else:
            self._ionic_cal_exclusions_element.pop(key, None)

        if sample_regions:
            self._ionic_cal_exclusions_sample[folder] = sample_regions
        else:
            self._ionic_cal_exclusions_sample.pop(folder, None)

    def _restore_ionic_calibration_exclusions(self, folder_path, isotope_key):
        """Reload stored ionic-calibration exclusion bands onto the plot."""
        key = (folder_path, isotope_key)
        elem_regions   = self._ionic_cal_exclusions_element.get(key, [])
        sample_regions = self._ionic_cal_exclusions_sample.get(folder_path, [])
        combined = ([(lo, hi, 'element') for lo, hi in elem_regions] +
                    [(lo, hi, 'sample')  for lo, hi in sample_regions])
        try:
            self.calibration_raw_plot.set_exclusion_regions(combined)
        except Exception as e:
            _itk_log.exception("Handled exception in _restore_ionic_calibration_exclusions")
            _itk_log.error(f"set_exclusion_regions failed: {e}")

    def on_detection_params_selection_changed(self):
        """
        Handle selection change in detection parameters table to show sample preview.
        
        Updates sample combo box and displays either raw signal or detection results
        for the selected sample in the visualization plot.
        """
        current_row = self.detection_params_table.currentRow()
        
        if current_row < 0:
            self.visualization_status_label.setText("Click on any sample row above to preview its signal")
            return
            
        sample_item = self.detection_params_table.item(current_row, 0)
        if not sample_item:
            return
            
        sample_name = sample_item.text()
        
        folder_path = self.sample_name_to_folder.get(sample_name)
        
        if folder_path and folder_path in self.folder_data and 'isotope_signal' in self.folder_data[folder_path]:
            for i in range(self.sample_combo.count()):
                if self.sample_combo.itemData(i) == folder_path:
                    self.sample_combo.setCurrentIndex(i)
                    break
            
            if folder_path in self.detection_results:
                results = self.detection_results[folder_path]
                self.plot_sample_results(
                    results['sample_name'],
                    results['signal'],
                    results['particles'],
                    results['lambda_bkgd'],
                    results['threshold'],
                    results['time_array']
                )
                self.visualization_status_label.setText(f"Showing detection results for: {sample_name}")
            else:
                self.plot_raw_signal_preview(folder_path, sample_name)
                self.visualization_status_label.setText(f"Showing raw signal preview for: {sample_name}")
            try:
                self._rebuild_plot_exclusion_regions()
            except Exception:
                _itk_log.exception("Handled exception in on_detection_params_selection_changed")
        else:
            self.visualization_status_label.setText(f"No signal data available for: {sample_name}")

    def _show_raw_signal_for_new_element(self):
        """Show the raw signal of the newly selected element right away.

        Detection results of the previous element no longer apply, so they are
        cleared; the plot shows the raw signal of the sample selected in the
        sample list (or the first loaded sample) until Detect is clicked.
        """
        self.detection_results.clear()
        self.detected_particles.clear()
        self.folder_avg_counts.clear()
        self.results_table.clear_rows()
        if hasattr(self, 'results_section'):
            self.results_section.set_status("")

        folder_path = self.sample_combo.currentData()
        if folder_path not in self.folder_data or 'isotope_signal' not in self.folder_data[folder_path]:
            folder_path = next(
                (f for f in self.particle_folder_paths
                 if 'isotope_signal' in self.folder_data.get(f, {})),
                None,
            )
            if folder_path is not None:
                for i in range(self.sample_combo.count()):
                    if self.sample_combo.itemData(i) == folder_path:
                        self.sample_combo.blockSignals(True)
                        self.sample_combo.setCurrentIndex(i)
                        self.sample_combo.blockSignals(False)
                        break
        if folder_path is None:
            return

        sample_name = self.folder_data[folder_path].get('sample_name', Path(folder_path).name)
        self.plot_raw_signal_preview(folder_path, sample_name)
        self.visualization_status_label.setText(f"Showing raw signal preview for: {sample_name}")
        try:
            self._rebuild_plot_exclusion_regions()
        except Exception:
            _itk_log.exception("Handled exception in _show_raw_signal_for_new_element")

    def plot_raw_signal_preview(self, folder_path, sample_name):
        """
        Plot raw signal preview for a sample.
        
        Args:
            folder_path: Path to the sample folder
            sample_name: Display name of the sample
        """
        self.plot_widget.clear()
        
        if 'isotope_signal' not in self.folder_data[folder_path]:
            self.visualization_status_label.setText(f"No isotope signal data available for: {sample_name}")
            return
            
        signal = self.folder_data[folder_path]['isotope_signal']
        time_array = self.folder_data[folder_path]['time_array']

        plot_raw_signal(self.plot_widget, sample_name, signal, time_array)

    @busy_while("Detecting particles", own_progress=True, delay=0.4)
    def detect_particles_all_samples(self):
        """
        Detect particles for all samples using PeakDetection class.
        
        Processes each valid sample with configured detection parameters, stores results
        in both new and legacy formats, and updates results and file info tables.
        """
        if not self.selected_element:
            QMessageBox.warning(self, "Detection Error", "Please select an element first.")
            return
            
        valid_samples = [f for f in self.particle_folder_paths if self.folder_data[f].get('status') == 'Loaded']
        if not valid_samples:
            QMessageBox.warning(self, "Detection Error", "No valid samples available.")
            return
        
        self.detection_results.clear()
        self.detected_particles.clear()
        self.folder_avg_counts.clear()
        
        self.results_table.clear_rows()
        
        progress = QProgressDialog("Detecting particles...", "Cancel", 0, len(valid_samples), self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(500)
        quiet_progress(self, progress)
        
        for i, folder_path in enumerate(valid_samples):
            progress.setValue(i)
            sample_name = self.folder_data[folder_path].get('sample_name', Path(folder_path).name)
                
            progress.setLabelText(f"Processing {sample_name}...")
            QApplication.processEvents()
            
            if progress.wasCanceled():
                break
            
            try:
                params = self.get_sample_detection_parameters(i)
                
                signal = self.folder_data[folder_path]['isotope_signal']
                time_array = self.folder_data[folder_path]['time_array']

                threshold_signal = self.peak_detector.optimize_data_types(
                    np.asarray(signal))

                _, lambda_bkgd, threshold, mean_signal, threshold_data = self.peak_detector.detect_peaks_with_poisson(
                    threshold_signal,
                    alpha=params['alpha'],
                    method=params['method'],
                    manual_threshold=params['manual_threshold'],
                    element_thresholds={},
                    current_sample=None,
                    sigma=params.get('sigma', 0.55),
                    iterative=params.get('iterative', True),
                    use_window_size=params.get('use_window_size', False),
                    window_size=params.get('window_size', 5000),
                )
                
                particles = self.peak_detector.find_particles(
                    time_array,
                    signal,
                    lambda_bkgd,
                    threshold,
                    min_continuous_points=params['min_continuous'],
                    integration_method=params.get('integration_method', "Background"),
                    split_method=params.get('split_method', "1D Watershed"),
                    sigma=params.get('sigma', 0.55),
                    min_valley_ratio=params.get('valley_ratio', 0.50),
                )
                
                self.detection_results[folder_path] = {
                    'sample_name': sample_name,
                    'particles': particles,
                    'signal': signal,
                    'time_array': time_array,
                    'lambda_bkgd': lambda_bkgd,
                    'threshold': threshold,
                    'mean_signal': mean_signal,
                    'params': params,
                    'particle_count': len(particles) if particles else 0
                }
                
                self.detected_particles[folder_path] = particles
                if particles:
                    total_counts = [p['total_counts'] for p in particles if p and 'total_counts' in p and p['total_counts'] > 0]
                    if total_counts:
                        self.folder_avg_counts[folder_path] = np.mean(total_counts)
                    else:
                        self.folder_avg_counts[folder_path] = 0
                else:
                    self.folder_avg_counts[folder_path] = 0
                
            except Exception as e:
                QMessageBox.warning(self, "Detection Error", 
                                  f"Error processing {sample_name}: {e!s}")
                continue
        
        progress.setValue(len(valid_samples))

        self._show_detected_sample()
        self.update_file_info_table()

    def _show_detected_sample(self):
        """After detection, show a sample that has results in both the plot and the table.

        Keeps the selected sample when it was detected; otherwise switches to the
        first detected sample.
        """
        if self.detection_results and self.sample_combo.currentData() not in self.detection_results:
            for i in range(self.sample_combo.count()):
                if self.sample_combo.itemData(i) in self.detection_results:
                    self.sample_combo.blockSignals(True)
                    self.sample_combo.setCurrentIndex(i)
                    self.sample_combo.blockSignals(False)
                    break
        if self.sample_combo.currentData() in self.detection_results:
            self.update_sample_visualization()
        else:
            self.update_results_table()

    def toggle_calibration_view(self):
        """
        Toggle between raw data view and calibration view.
        
        Switches the calibration plot display between showing individual sample raw data
        and the overall calibration curve with statistics.
        """
        try:
            if self.current_calibration_view == "raw":
                self.current_calibration_view = "calibration"
                if hasattr(self, 'view_toggle_button') and self.view_toggle_button is not None:
                    self.view_toggle_button.setText("📊 Show Raw Data")
                self.show_calibration_plot_in_raw_area()
            else:
                self.current_calibration_view = "raw"
                if hasattr(self, 'view_toggle_button') and self.view_toggle_button is not None:
                    self.view_toggle_button.setText("📈 Show Calibration")
                self.refresh_current_raw_data_view()
        except RuntimeError as e:
            _itk_log.exception("Handled exception in toggle_calibration_view")
            _itk_log.error(f"Warning: Widget access error in toggle: {e}")
            self.current_calibration_view = "raw"

    def show_calibration_plot_in_raw_area(self):
        """
        Show the ionic calibration curve in the visualization area.

        Renders the stored calibration record with the shared
        :class:`CalibrationPlotWidget` — error bars, fit line, equation box,
        orange outlier rings and grey crosses for excluded points — exactly as
        the Ionic Calibration window does. Clicking a point toggles its
        exclusion.
        """
        record = self.ionic_calibration_result
        if not record:
            QMessageBox.warning(self, "No Calibration", "Please calculate calibration first.")
            self.current_calibration_view = "raw"
            self.view_toggle_button.setText("📈 Show Calibration")
            return

        method = self.calibration_method_combo.currentText()
        method_data = record.get(self.IONIC_METHOD_KEYS.get(method, 'zero'), {})

        folders = record.get('folders', [])
        excluded_indices = {
            i for i, f in enumerate(folders)
            if f in self.ionic_excluded_folders
        }
        included_mask = [i not in excluded_indices for i in range(len(folders))]
        outlier_indices = compute_outlier_indices(
            record.get('y', []), method_data.get('y_fit', []), included_mask)

        self.calibration_widget.update_plot(
            x_data=record.get('x', []),
            y_data=record.get('y', []),
            y_std=record.get('y_std', []),
            method=self.IONIC_METHOD_KEYS.get(method, 'zero'),
            y_fit=method_data.get('y_fit', []),
            key="Ionic calibration",
            excluded_indices=excluded_indices,
            folder_names=record.get('sample_names', []),
            fit_stats={
                'slope': method_data.get('slope', 0.0),
                'intercept': method_data.get('intercept', 0.0),
                'r_squared': method_data.get('r_squared', 0.0),
            },
            outlier_indices=outlier_indices,
            unit_label='ppb',
        )
        self.calibration_widget.setLabel('bottom', "Concentration [ppb]")
        self.calibration_widget.setLabel('left', "Signal [cps]")
        self.calibration_widget.setTitle(f"Ionic Calibration Results ({method})")

        total = len(folders)
        n_excluded = len(excluded_indices)
        self.ionic_exclusion_status_label.setText(
            f"{total} points  (click a point to exclude it)" if n_excluded == 0
            else f"{n_excluded}/{total} excluded  (click to toggle)"
        )
        self._calibration_plot_stack.setCurrentWidget(self.calibration_widget)

    def on_calibration_point_exclusion_toggled(self, index):
        """
        Toggle exclusion of the clicked calibration point, refit and redraw.

        Args:
            index (int): Index of the clicked point in the stored record.
        """
        record = self.ionic_calibration_result
        if not record:
            return
        folders = record.get('folders', [])
        if index < 0 or index >= len(folders):
            return

        folder_path = folders[index]
        if folder_path in self.ionic_excluded_folders:
            self.ionic_excluded_folders.discard(folder_path)
        else:
            remaining = sum(
                1 for f in folders
                if f not in self.ionic_excluded_folders and f != folder_path
            )
            if remaining < 2:
                self.ionic_exclusion_status_label.setText(
                    "Cannot exclude: a fit needs at least 2 included points.")
                return
            self.ionic_excluded_folders.add(folder_path)

        results = self.perform_ionic_calibration(
            np.asarray(record.get('x', []), dtype=float),
            np.asarray(record.get('y', []), dtype=float),
            self.calibration_method_combo.currentText(),
            y_std=np.asarray(record.get('y_std', []), dtype=float),
            folders=folders,
            sample_names=record.get('sample_names', []),
        )
        if results is None:
            self.ionic_excluded_folders.discard(folder_path)
            self.ionic_exclusion_status_label.setText(
                "Refit failed; exclusion not applied.")
            return

        self.ionic_calibration_slope = results['slope']
        self.ionic_calibration_intercept = results['intercept']
        self.ionic_calibration_r_squared = results['r_squared']
        self.show_calibration_plot_in_raw_area()

    def refresh_current_raw_data_view(self):
        """
        Refresh the current raw data view for the last selected sample.

        Redisplays raw data for the currently selected row in the concentration table.
        """
        self._calibration_plot_stack.setCurrentWidget(self.calibration_raw_plot)
        current_row = self.concentration_table.currentRow()
        if current_row >= 0:
            self.on_concentration_table_clicked(current_row, 0)
        else:
            self.calibration_raw_plot.clear()
            self.calibration_raw_plot.setLabel('left', 'Counts')
            self.calibration_raw_plot.setLabel('bottom', 'Time (s)')
            self.calibration_raw_plot.setTitle("Raw Data")

    def get_sample_detection_parameters(self, row):
        """
        Get detection parameters for a specific sample row.

        Args:
            row (int): Row index in the detection parameters table.

        Returns:
            dict: Keys include 'method', 'manual_threshold', 'min_continuous',
                  'alpha', 'sigma', 'iterative', 'use_window_size', 'window_size',
                  'integration_method', 'split_method', 'valley_ratio'.
        """
        params = read_detection_row(self.detection_params_table, row)

        sigma_w = self.detection_params_table.cellWidget(row, 6)
        iter_w  = self.detection_params_table.cellWidget(row, 7)
        ws_cont = self.detection_params_table.cellWidget(row, 8)
        int_w   = self.detection_params_table.cellWidget(row, 9)
        split_w = self.detection_params_table.cellWidget(row, 10)
        val_w   = self.detection_params_table.cellWidget(row, 11)

        params['sigma']             = sigma_w.value()        if sigma_w  is not None else 0.55
        params['iterative']         = iter_w.isChecked()     if iter_w   is not None else True

        ws_cb = ws_cont.findChild(QCheckBox) if ws_cont is not None else None
        ws_sb = ws_cont.findChild(QSpinBox)  if ws_cont is not None else None
        params['use_window_size']   = ws_cb.isChecked() if ws_cb is not None else False
        params['window_size']       = ws_sb.value()     if ws_sb is not None else 5000

        params['integration_method']= int_w.currentText()   if int_w   is not None else "Background"
        params['split_method']      = split_w.currentText()  if split_w is not None else "1D Watershed"
        params['valley_ratio']      = val_w.value()          if val_w   is not None else 0.50

        return params

    _RESULT_HEADERS = ['Sample Name', 'Peak Start (s)', 'Peak End (s)',
                       'Total Counts', 'Peak Height (counts)']
    _RESULT_FORMATS = [None, '.4f', '.4f', '.0f', '.0f']

    def update_results_table(self):
        """
        Fill the Detection Results table with the particles of the selected sample.

        The section header shows that sample's count and the total over all samples.
        """
        current = self.sample_combo.currentData()
        rows = self._result_rows(current)
        self.results_table.set_table(self._RESULT_HEADERS, rows, self._RESULT_FORMATS)
        if self.results_table.horizontalHeader().sortIndicatorSection() < 0:
            self.results_table.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        if hasattr(self, 'results_section'):
            n = self.results_table.rowCount()
            total = sum(len([p for p in r['particles'] if p is not None])
                        for r in self.detection_results.values() if r.get('particles'))
            self.results_section.expand()
            if current is not None and len(self.detection_results) > 1:
                self.results_section.set_status(
                    f"{n} particle{'s' if n != 1 else ''} in this sample · {total} in all samples")
            else:
                self.results_section.set_status(f"{n} particle{'s' if n != 1 else ''} detected")

    def _result_rows(self, folder=None):
        """Build Detection Results rows for one sample, or for all samples.

        Args:
            folder (str | None): Sample folder to keep; None keeps every sample.

        Returns:
            list[list]: Rows of visible values followed by the particle payload
            used when a row is clicked.
        """
        rows = []
        for folder_path, results in self.detection_results.items():
            if folder is not None and folder_path != folder:
                continue
            particles = results['particles']
            if not particles:
                continue
            time_array = results['time_array']
            for particle in particles:
                if particle is None:
                    continue
                rows.append([
                    str(results['sample_name']),
                    float(time_array[particle['left_idx']]),
                    float(time_array[particle['right_idx']]),
                    float(particle['total_counts']),
                    float(particle['max_height']),
                    {'folder_path': folder_path, 'particle': particle},
                ])
        return rows

    def highlight_selected_particle(self):
        """
        Zoom in on selected particle in plot.
        
        Retrieves particle data from selected table row, switches to appropriate sample,
        zooms plot to particle location, and highlights the particle.
        """
        row = self.results_table.selected_row()
        if row is None:
            return

        item_data = self.results_table.cell_value(row, 5)
        if not item_data:
            return

        folder_path = item_data['folder_path']
        particle = item_data['particle']

        if self.sample_combo.currentData() != folder_path:
            for i in range(self.sample_combo.count()):
                if self.sample_combo.itemData(i) == folder_path:
                    self.sample_combo.setCurrentIndex(i)
                    break

        self.update_sample_visualization(refresh_table=False)
        
        if folder_path in self.detection_results:
            results = self.detection_results[folder_path]
            time_array = results['time_array']
            
            start_time = time_array[particle['left_idx']]
            end_time = time_array[particle['right_idx']]
            duration = end_time - start_time
            padding = max(duration * 2, 5.0)
            
            zoom_start = max(0, start_time - padding)
            zoom_end = min(time_array[-1], end_time + padding)
            
            self.plot_widget.setXRange(zoom_start, zoom_end, padding=0)
            
            self.highlight_particle_in_plot(particle, results)

    def highlight_particle_in_plot(self, particle, results):
        """Add highlighting to a specific particle in the plot.

        Args:
            particle (dict): Particle dictionary containing detection information.
            results (dict): Detection results dictionary for the sample.
        """
        self.current_highlighted_particle = highlight_particle(
            self.plot_widget, particle,
            results['time_array'], results['signal'],
            self.current_highlighted_particle
        )

    def update_sample_visualization(self, refresh_table=True):
        """
        Update visualization for selected sample.

        Displays detection results for the currently selected sample in the combo
        box, and limits the Detection Results table to that sample.

        Args:
            refresh_table (bool): Refill the table; False when called from a
                table click, so the selection is not reset.
        """
        if not self.detection_results:
            return
            
        current_data = self.sample_combo.currentData()
        if not current_data or current_data not in self.detection_results:
            return

        if refresh_table:
            self.update_results_table()
        results = self.detection_results[current_data]

        self.plot_sample_results(
            results['sample_name'],
            results['signal'],
            results['particles'],
            results['lambda_bkgd'],
            results['threshold'],
            results['time_array']
        )

    def plot_sample_results(self, sample_name, signal, particles, lambda_bkgd, threshold, time_array):
        """Plot results for a specific sample.

        Args:
            sample_name (str): Display name of the sample.
            signal (np.ndarray): Raw signal array.
            particles (list[dict]): List of detected particle dictionaries.
            lambda_bkgd (float): Background level value.
            threshold (float): Detection threshold value.
            time_array (np.ndarray): Time array corresponding to signal data.
        """
        self.current_highlighted_particle = None
        plot_detection_results(
            self.plot_widget, sample_name, signal,
            particles, lambda_bkgd, threshold, time_array,
            peak_detector=self.peak_detector
        )

    def update_file_info_table(self):
        """
        Update file info table with improved average count display.
        
        Populates table with sample names, particle diameters, densities, and average counts
        for all processed samples.
        """
        self.file_info_table.blockSignals(True)
        try:
            self.file_info_table.setRowCount(len(self.particle_folder_paths))
            self.file_info_table.setColumnCount(4)
            self.file_info_table.setHorizontalHeaderLabels([
                'File Name', 'Diameter (nm)', 'Density (g/cm³)', 'Avg Total Count'
            ])
            
            for row, folder_path in enumerate(self.particle_folder_paths):
                folder_name = self.folder_data[folder_path].get('sample_name', Path(folder_path).name)
                self.file_info_table.setItem(row, 0, QTableWidgetItem(folder_name))
                
                diameter = self.folder_diameters.get(folder_path, self.default_diameter)
                density = self.folder_densities.get(folder_path, self.default_density)
                self.file_info_table.setItem(row, 1, QTableWidgetItem(str(diameter)))
                self.file_info_table.setItem(row, 2, QTableWidgetItem(str(density)))
                
                avg_count = self.folder_avg_counts.get(folder_path, 0)
                if avg_count > 0:
                    count_item = QTableWidgetItem(f"{avg_count:.2f}")
                else:
                    count_item = QTableWidgetItem("N/A")
                self.file_info_table.setItem(row, 3, count_item)
            
            self.file_info_table.resizeColumnsToContents()
            self.file_info_table.setAlternatingRowColors(True)
            
        except Exception as e:
            _itk_log.exception("Handled exception in update_file_info_table")
            _itk_log.error(f"Error updating file info table: {e!s}")
        finally:
            self.file_info_table.blockSignals(False)

    def _on_file_info_edited(self, item):
        """Keep edited diameters and densities, so -1 (excluded) survives a re-detection."""
        row, col = item.row(), item.column()
        if col not in (1, 2) or row >= len(self.particle_folder_paths):
            return
        try:
            value = float(item.text())
        except ValueError:
            return
        folder_path = self.particle_folder_paths[row]
        if col == 1:
            self.folder_diameters[folder_path] = value
        else:
            self.folder_densities[folder_path] = value

    def on_folder_selected(self, item):
        """
        Handle folder selection from the list.
        
        Args:
            item: Selected list widget item
            
        Shows periodic table if no element selected, otherwise updates detection
        parameters table and switches to Detection tab.
        """
        if not self.particle_folder_paths:
            return
            
        selected_index = self.folder_list.row(item)
        if selected_index < len(self.particle_folder_paths):
            self.folder_path = self.particle_folder_paths[selected_index]
            
            if not hasattr(self, 'selected_element'):
                self.show_periodic_table()
            else:
                sample_name = self.folder_data[self.folder_path].get('sample_name', Path(self.folder_path).name)
                for row in range(self.detection_params_table.rowCount()):
                    item = self.detection_params_table.item(row, 0)
                    if item and item.text() == sample_name:
                        self.detection_params_table.selectRow(row)
                        break

                if hasattr(self, 'detection_section'):
                    self.detection_section.expand()

    def calculate_particle_mass(self, diameter, density):
        """
        Calculate the mass of a spherical particle in femtograms.
        
        Args:
            diameter (float): Particle diameter in nanometers.
            density (float): Particle density in g/cm³.
            
        Returns:
            float: Particle mass in femtograms.
        """
        return particle_mass_from_diameter(diameter, density)['mass_fg']
    
    def calculate_mass_and_regression(self):
        """
        Calculate mass and perform regression analysis.
        
        Processes particle data to calculate masses, performs linear regression analysis,
        and displays results in the regression plot. Handles both single-folder and
        multi-folder regression scenarios.
        """
        if self.file_info_table.rowCount() == 0:
            QMessageBox.warning(self, "No Data", "Please detect particles first.")
            return

        progress_dialog = QDialog(self)
        progress_dialog.setAttribute(Qt.WA_DeleteOnClose)
        progress_dialog.setWindowTitle("Calculating Regression")
        progress_layout = QVBoxLayout(progress_dialog)
        progress_label = QLabel("Processing folder data...")
        progress_layout.addWidget(progress_label)
        progress_bar = QProgressBar()
        progress_bar.setRange(0, self.file_info_table.rowCount())
        progress_layout.addWidget(progress_bar)
        progress_dialog.setModal(True)
        progress_dialog.show()
        QApplication.processEvents()

        try:
            groups = {}
            for row in range(self.file_info_table.rowCount()):
                progress_bar.setValue(row + 1)
                QApplication.processEvents()
                try:
                    diameter = float(self.file_info_table.item(row, 1).text())
                    density = float(self.file_info_table.item(row, 2).text())
                except (AttributeError, ValueError):
                    continue
                if diameter <= 0 or density <= 0:
                    continue
                count_item = self.file_info_table.item(row, 3)
                if not count_item or count_item.text() in ("", "N/A"):
                    continue
                avg_total_count = float(count_item.text())
                if avg_total_count <= 0:
                    continue
                key = (diameter, density)
                groups.setdefault(key, []).append(avg_total_count)

            progress_dialog.close()
            if not groups:
                QMessageBox.warning(self, "Insufficient Data", "No valid data points for regression.")
                return

            points = []
            for (diameter, density), values in sorted(groups.items()):
                arr = np.asarray(values, dtype=float)
                points.append({
                    'diameter': diameter,
                    'mass': self.calculate_particle_mass(diameter, density),
                    'mean': float(arr.mean()),
                    'sd': float(arr.std(ddof=1)) if arr.size > 1 else 0.0,
                    'n': int(arr.size),
                })

            masses = np.array([0.0] + [pt['mass'] for pt in points])
            means = np.array([0.0] + [pt['mean'] for pt in points])
            if len(points) == 1:
                slope = points[0]['mean'] / points[0]['mass']
                intercept = 0.0
                r2 = None
            else:
                slope, intercept, r_value, _, _ = stats.linregress(masses, means)
                r2 = r_value ** 2

            self.particle_calibration_slope = slope
            self._last_regression = {'points': points, 'slope': slope,
                                     'intercept': intercept, 'r2': r2}
            if hasattr(self, 'analysis_section'):
                self.analysis_section.expand()
            self._draw_regression()
            if r2 is None:
                QMessageBox.information(self, "Regression Results", f"Slope: {slope:.2e}")

        except Exception as e:
            progress_dialog.close()
            QMessageBox.critical(self, "Regression Error", f"Error during regression calculation: {e!s}")

    def _draw_regression(self):
        """Draw the mass calibration: one mean ± SD point per diameter and the fit line."""
        data = getattr(self, '_last_regression', None)
        if not data:
            return
        p = theme.palette
        plot = self.regression_plot
        plot.clear()
        points = data['points']
        slope, intercept, r2 = data['slope'], data['intercept'], data['r2']

        x = np.array([pt['mass'] for pt in points])
        y = np.array([pt['mean'] for pt in points])
        sd = np.array([pt['sd'] for pt in points])
        x_max = float(x.max()) if x.size else 1.0
        y_max = float((y + sd).max()) if y.size else 1.0

        fit_x = np.array([0.0, x_max * 1.05])
        plot.plot(fit_x, slope * fit_x + intercept,
                  pen=pg.mkPen(p.danger, width=2), name="Linear fit")
        if np.any(sd > 0):
            beam = x_max * 0.015
            plot.addItem(pg.ErrorBarItem(x=x, y=y, top=sd, bottom=sd, beam=beam,
                                         pen=pg.mkPen(p.plot_fg, width=1.5)))
        plot.addItem(pg.ScatterPlotItem(x=x, y=y, size=11, brush=pg.mkBrush(p.accent),
                                        pen=pg.mkPen(p.plot_fg, width=1), name="Mean ± SD"))

        lines = [f"Slope: {slope:.3e} counts/fg"]
        if r2 is not None:
            lines.append(f"R²: {r2:.4f}")
        for pt in points:
            sd_txt = f" ± {pt['sd']:.1f}" if pt['n'] > 1 else ""
            lines.append(f"{pt['diameter']:g} nm (n={pt['n']}): {pt['mean']:.1f}{sd_txt}")
        box = pg.TextItem(
            html=(f"<div style='background:{p.bg_secondary}; color:{p.text_primary};"
                  f" border:1px solid {p.border}; padding:6px 9px; font-size:11pt;'>"
                  + "<br>".join(lines) + "</div>"),
            anchor=(0, 0))
        box.setPos(x_max * 0.02, y_max * 1.08)
        plot.addItem(box)

        plot.setXRange(-x_max * 0.05, x_max * 1.08, padding=0)
        plot.setYRange(-y_max * 0.05, y_max * 1.12, padding=0)
        plot.setLabel('left', 'Average Counts')
        plot.setLabel('bottom', 'Particle Mass', units='fg')
        plot.apply_theme()

    def select_calibration_folders(self):
        """
        Enhanced calibration folder selection dialog matching particle folder approach.
        
        Opens dialog allowing selection of NU folders, data files, or TOFWERK files for 
        ionic calibration, with multi-selection support and validation. On macOS
        the native Open panel takes folders and files together.
        """
        if run_native_import(
                self,
                {'nu': self.process_calibration_folder_selection,
                 'csv': self.process_calibration_csv_selection,
                 'tofwerk': self.handle_calibration_tofwerk_import},
                title="Load Calibration Standards"):
            return
        choice = show_data_source_dialog(self)
        if choice == "folder":
            self.select_calibration_nu_folders()
        elif choice == "csv":
            self.select_calibration_data_files()
        elif choice == "tofwerk":
            self.select_calibration_tofwerk_files()
                
    def select_calibration_nu_folders(self):
        """
        Handle NU folder selection for ionic calibration.
        
        Opens file dialog with multi-selection enabled for choosing multiple
        NU instrument folders containing run.info files.
        """
        try:
            file_dialog = QFileDialog(self)
            file_dialog.setFileMode(QFileDialog.FileMode.Directory)
            file_dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
            file_dialog.setWindowTitle("Select Calibration Data Folders")
            
            list_view = file_dialog.findChild(QListView)
            tree_view = file_dialog.findChild(QTreeView)
            
            if list_view:
                list_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            if tree_view:
                tree_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            
            result = file_dialog.exec()
            release_window(file_dialog)
            if result == QDialog.DialogCode.Accepted:
                selected_paths = file_dialog.selectedFiles()
                
                if not selected_paths:
                    return

                selected_paths = loading.vitesse_loading.expand_nu_run_folders(selected_paths)
                valid_paths = []
                for path in selected_paths:
                    run_info_path = Path(path) / "run.info"
                    if run_info_path.exists():
                        valid_paths.append(path)
                    else:
                        QMessageBox.warning(self, "Invalid Folder", 
                                        f"Folder '{Path(path).name}' does not contain run.info file.")
                
                if valid_paths:
                    self.process_calibration_folder_selection(valid_paths)
                        
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting folders: {e!s}")
            
    def select_calibration_data_files(self):
        """
        Handle data file selection for ionic calibration.
        
        Opens file dialog for selecting multiple data files (CSV, TXT, Excel formats)
        and initiates CSV import process with calibration-specific configuration.
        """
        try:
            file_paths, _ = QFileDialog.getOpenFileNames(
                self,
                "Select Calibration Data Files",
                "",
                "Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb);;CSV Files (*.csv);;Text Files (*.txt);;Excel Files (*.xls *.xlsx *.xlsm *.xlsb);;All Files (*)"
            )
            
            if file_paths:
                self.process_calibration_csv_selection(file_paths)
                    
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting data files: {e!s}")

    def select_calibration_tofwerk_files(self):
        """
        Handle TOFWERK .h5 file selection for ionic calibration.
        
        Opens file dialog for selecting multiple TOFWERK files and initiates
        TOFWERK calibration import process.
        """
        try:
            h5_files, _ = QFileDialog.getOpenFileNames(
                self,
                "Select TOFWERK .h5 Files for Calibration",
                "",
                "TOFWERK Files (*.h5);;All Files (*)"
            )
            
            if h5_files:
                self.handle_calibration_tofwerk_import(h5_files)
                    
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting TOFWERK files: {e!s}")

    def _calibration_snapshot(self):
        """The loaded calibration standards, so a load adds to them and an error puts them back.

        Returns:
            tuple: (calibration_folder_paths, calibration_data_cache).
        """
        return list(self.calibration_folder_paths), dict(self.calibration_data_cache)

    def _restore_calibration(self, snapshot):
        """Put back the standards recorded by :meth:`_calibration_snapshot`."""
        if snapshot is None:
            return
        self.calibration_folder_paths, self.calibration_data_cache = list(snapshot[0]), dict(snapshot[1])

    def _calibration_has_sample(self, sample_name, source_type):
        """Whether a standard of this name and source is already loaded."""
        return any(entry.get('sample_name') == sample_name and entry.get('source_type') == source_type
                   for entry in self.calibration_data_cache.values())

    def _particle_snapshot(self):
        """The loaded particle samples, so a load adds to them and an error puts them back.

        Returns:
            tuple: (particle_folder_paths, folder_data, sample_name_to_folder, all_masses).
        """
        return (list(self.particle_folder_paths), dict(self.folder_data),
                dict(self.sample_name_to_folder), list(self.all_masses or []))

    def _restore_particles(self, snapshot):
        """Put back the particle samples recorded by :meth:`_particle_snapshot`."""
        if snapshot is None:
            return
        paths, data, names, masses = snapshot
        self.particle_folder_paths = list(paths)
        self.folder_data = dict(data)
        self.sample_name_to_folder = dict(names)
        self.all_masses = list(masses) or None

    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def handle_calibration_tofwerk_import(self, h5_file_paths):
        """
        Handle TOFWERK .h5 file import for ionic calibration.
        
        Args:
            h5_file_paths: List of .h5 file paths to import for calibration
            
        Processes TOFWERK calibration files, caches data, and updates concentration table.
        """
        try:
            progress = QProgressDialog("Processing TOFWERK calibration files...", "Cancel", 0, 100, self)
            progress.setAttribute(Qt.WA_DeleteOnClose)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()
            QApplication.processEvents()
            
            cal_snapshot = self._calibration_snapshot()
            base = len(self.calibration_folder_paths)

            total_files = len(h5_file_paths)

            for i, h5_path in enumerate(h5_file_paths):
                if progress.wasCanceled():
                    break
                if self._calibration_has_sample(Path(h5_path).stem, 'tofwerk'):
                    continue
                    
                file_progress = 10 + int((i / total_files) * 70)
                progress.setValue(file_progress)
                h5_file = Path(h5_path)
                progress.setLabelText(f"Processing {h5_file.name} ({i+1}/{total_files})...")
                QApplication.processEvents()
                
                try:
                    if not loading.tofwerk_loading.is_tofwerk_file(h5_file):
                        raise ValueError(f"Not a valid TOFWERK file: {h5_file.name}")
                    
                    sample_name = h5_file.stem
                    
                    data, info, dwell_time = loading.tofwerk_loading.read_tofwerk_file(h5_path)
                    
                    if 'mass' in info.dtype.names:
                        masses = info['mass']
                    else:
                        masses = np.array([float(label.decode() if isinstance(label, bytes) else label) 
                                        for label in info['label']])
                    
                    virtual_path = f"tofwerk_calibration_{base + i}_{sample_name}"
                    self.calibration_folder_paths.append(virtual_path)
                    
                    run_info = {
                        'SampleName': sample_name,
                        'AnalysisDateTime': 'TOFWERK Import',
                        'source_type': 'tofwerk',
                        'SegmentInfo': [{
                            'AcquisitionPeriodNs': dwell_time * 1e9
                        }],
                        'NumAccumulations1': 1,
                        'NumAccumulations2': 1
                    }
                    
                    self.calibration_data_cache[virtual_path] = {
                        'masses': masses,
                        'signals': data,
                        'run_info': run_info,
                        'sample_name': sample_name,
                        'status': 'Loaded',
                        'source_type': 'tofwerk',
                        'dwell_time': dwell_time,
                        'is_tofwerk': True
                    }
                    
                except Exception as e:
                    sample_name = h5_file.stem
                    virtual_path = f"tofwerk_calibration_{base + i}_{sample_name}"
                    self.calibration_folder_paths.append(virtual_path)
                    
                    self.calibration_data_cache[virtual_path] = {
                        'status': f'Error: {e!s}',
                        'sample_name': sample_name,
                        'source_type': 'tofwerk',
                        'is_tofwerk': True
                    }
                    QMessageBox.warning(self, "TOFWERK Loading Error", 
                                    f"Error loading {h5_file.name}: {e!s}")
            
            progress.setValue(90)
            progress.setLabelText("Updating concentration table...")
            QApplication.processEvents()
            
            self.update_concentration_table()
            
            progress.setValue(100)
            progress.close()
            
        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(self, "TOFWERK Import Error", 
                            f"Error importing TOFWERK calibration files: {e!s}")
            self._restore_calibration(locals().get('cal_snapshot'))

    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def process_calibration_folder_selection(self, selected_paths):
        """
        Process selected calibration folders.
        
        Args:
            selected_paths: List of folder paths to process
            
        Validates folders, loads data, caches it for later use, and updates
        the concentration table.
        """
        try:
            if self.all_masses is not None:
                valid_folders = self.validate_calibration_folders(selected_paths)
                if not valid_folders:
                    QMessageBox.warning(self, "Validation Error", 
                                    "No valid calibration folders found. Please ensure folders have compatible mass ranges.")
                    return
                selected_paths = valid_folders

            progress = QProgressDialog("Processing calibration data folders...", "Cancel", 0, 100, self)
            progress.setAttribute(Qt.WA_DeleteOnClose)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()

            cal_snapshot = self._calibration_snapshot()
            selected_paths = [p for p in selected_paths if p not in self.calibration_folder_paths]
            if not selected_paths:
                progress.close()
                return
            self.calibration_folder_paths = list(self.calibration_folder_paths) + list(selected_paths)

            total_paths = len(selected_paths)

            for i, path in enumerate(selected_paths):
                progress.setValue(int((i / total_paths) * 90))
                folder_name = Path(path).name
                progress.setLabelText(
                    f"Loading {folder_name} ({i+1}/{total_paths})...")
                QApplication.processEvents()
                
                if progress.wasCanceled():
                    break
                    
                try:
                    run_info_path = Path(path) / "run.info"
                    if run_info_path.exists():
                        with open(run_info_path, "r", encoding="utf-8", errors="replace") as fp:
                            run_info = json.load(fp)
                        sample_name = run_info.get("SampleName", Path(path).name)
                    else:
                        sample_name = Path(path).name
                        
                    masses, signals, run_info = run_in_background(
                        loading.vitesse_loading.read_nu_directory, path)

                    self.calibration_data_cache[path] = {
                        'masses': masses,
                        'signals': signals,
                        'run_info': run_info,
                        'sample_name': sample_name,
                        'status': 'Loaded',
                        'source_type': 'folder'
                    }
                    
                except Exception as e:
                    sample_name = Path(path).name
                    self.calibration_data_cache[path] = {
                        'status': f'Error: {e!s}',
                        'sample_name': sample_name,
                        'source_type': 'folder'
                    }
                    QMessageBox.warning(self, "Loading Error", 
                                    f"Error loading {folder_name}: {e!s}")

            progress.setValue(90)
            progress.setLabelText("Updating concentration table...")
            QApplication.processEvents()

            self.update_concentration_table()

            progress.setValue(100)
            progress.close()

        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(self, "Error", f"Error processing calibration folders: {e!s}")
            self._restore_calibration(locals().get('cal_snapshot'))

    def process_calibration_csv_selection(self, file_paths):
        """
        Process selected calibration CSV files.
        
        Args:
            file_paths: List of CSV file paths to process
            
        Shows CSV calibration dialog and processes files with configuration.
        """
        from loading.csv import show_csv_calibration_dialog
        
        config = show_csv_calibration_dialog(file_paths, self)
        
        if config:
            self.process_calibration_csv_import(config)

    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def process_calibration_csv_import(self, config):
        """
        Process calibration CSV import with given configuration.

        Args:
            config: Configuration from the data-file dialog (``config['files']``).

        Reads the files with the shared data-file loader, as the Sensitivity
        window does, caches each standard and updates the concentration table.
        Standards already loaded are kept and new ones are added after them.
        """
        try:
            progress = QProgressDialog("Importing calibration CSV data...", "Cancel", 0, 100, self)
            progress.setAttribute(Qt.WA_DeleteOnClose)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.show()
            QApplication.processEvents()

            cal_snapshot = self._calibration_snapshot()
            base = len(self.calibration_folder_paths)

            from loading.csv import DataProcessThread

            results, errors = [], []
            thread = DataProcessThread(config)
            thread.progress.connect(progress.setValue)
            thread.error.connect(errors.append)
            thread.finished.connect(
                lambda signals, run_info, time_array, sample_name, _dt:
                results.append((signals, run_info, time_array, sample_name)))
            thread.run()

            for i, (signals, run_info, time_array, sample_name) in enumerate(results):
                if progress.wasCanceled():
                    break
                if self._calibration_has_sample(sample_name, 'csv'):
                    continue
                masses = list(signals.keys())
                run_info = dict(run_info or {})
                run_info.setdefault('SampleName', sample_name)
                run_info['source_type'] = 'csv'
                virtual_path = f"csv_calibration_{base + i}_{sample_name}"
                self.calibration_folder_paths.append(virtual_path)
                self.calibration_data_cache[virtual_path] = {
                    'masses': np.array(masses, dtype=float),
                    'signals': np.column_stack([signals[m] for m in masses]),
                    'run_info': run_info,
                    'sample_name': sample_name,
                    'status': 'Loaded',
                    'source_type': 'csv',
                    'time_array': np.asarray(time_array, dtype=float),
                    'concentration': -1,
                }

            for message in errors:
                QMessageBox.warning(self, "CSV Loading Error", message)

            progress.setValue(90)
            progress.setLabelText("Updating concentration table...")
            QApplication.processEvents()

            self.update_concentration_table()

            progress.setValue(100)
            progress.close()

        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(self, "CSV Import Error", f"Error importing calibration CSV: {e!s}")
            self._restore_calibration(locals().get('cal_snapshot'))

    def select_particle_folders(self):
        """
        Enhanced folder/file selection matching number method structure.
        
        Displays a dialog allowing user to choose between NU folders with run.info files,
        data files in various formats (CSV, TXT, Excel), or TOFWERK .h5 files. On
        macOS the native Open panel takes folders and files together.
        """
        if run_native_import(
                self,
                {'nu': self.process_folder_selection,
                 'csv': self.process_csv_selection,
                 'tofwerk': self.handle_tofwerk_import},
                title="Load Particle Samples"):
            return
        choice = show_data_source_dialog(self)
        if choice == "folder":
            self.select_nu_folders()
        elif choice == "csv":
            self.select_data_files()
        elif choice == "tofwerk":
            self.select_tofwerk_files()
                
    def select_nu_folders(self):
        """
        Handle NU folder selection for particle analysis.
        
        Opens file dialog with multi-selection enabled for choosing multiple
        NU instrument folders containing run.info files.
        """
        try:
            file_dialog = QFileDialog(self)
            file_dialog.setFileMode(QFileDialog.FileMode.Directory)
            file_dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
            file_dialog.setWindowTitle("Select Particle Data Folders")
            
            list_view = file_dialog.findChild(QListView)
            tree_view = file_dialog.findChild(QTreeView)
            
            if list_view:
                list_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            if tree_view:
                tree_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            
            result = file_dialog.exec()
            release_window(file_dialog)
            if result == QDialog.DialogCode.Accepted:
                selected_paths = file_dialog.selectedFiles()
                
                if not selected_paths:
                    return

                selected_paths = loading.vitesse_loading.expand_nu_run_folders(selected_paths)
                self.process_folder_selection(selected_paths)
                    
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting folders: {e!s}")
            
    def select_tofwerk_files(self):
        """
        Handle TOFWERK .h5 file selection for particle analysis.
        
        Opens file dialog for selecting multiple TOFWERK files and initiates
        TOFWERK import process.
        """
        try:
            h5_files, _ = QFileDialog.getOpenFileNames(
                self,
                "Select TOFWERK .h5 Files for Particle Analysis",
                "",
                "TOFWERK Files (*.h5);;All Files (*)"
            )
            
            if h5_files:
                self.handle_tofwerk_import(h5_files)
                    
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting TOFWERK files: {e!s}")
            
    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def handle_tofwerk_import(self, h5_file_paths):
        """
        Handle TOFWERK .h5 file import for particle analysis.
        
        Args:
            h5_file_paths: List of .h5 file paths to import
            
        Processes TOFWERK files and updates UI accordingly.
        """
        try:
            progress = QProgressDialog("Processing TOFWERK files...", "Cancel", 0, 100, self)
            progress.setAttribute(Qt.WA_DeleteOnClose)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()
            QApplication.processEvents()
            
            valid_files = []
            all_masses_from_files = []
            h5_file_paths = [p for p in h5_file_paths if p not in self.particle_folder_paths]

            total_files = len(h5_file_paths)

            for i, h5_path in enumerate(h5_file_paths):
                if progress.wasCanceled():
                    return
                    
                file_progress = 10 + int((i / total_files) * 70)
                progress.setValue(file_progress)
                h5_file = Path(h5_path)
                progress.setLabelText(f"Checking {h5_file.name}...")
                QApplication.processEvents()
                
                try:
                    if not loading.tofwerk_loading.is_tofwerk_file(h5_file):
                        raise ValueError(f"Not a valid TOFWERK file: {h5_file.name}")
                    
                    sample_name = h5_file.stem
                    
                    try:
                        from loading.sample_reader import SampleReader
                        masses = SampleReader.get_masses_only(str(h5_path))
                        all_masses_from_files.extend(masses)
                    except Exception as mass_error:
                        _itk_log.exception("Handled exception in handle_tofwerk_import")
                        _itk_log.error(f"Warning: Could not get masses from {h5_path}: {mass_error}")
                        masses = []
                    
                    self.folder_data[h5_path] = {
                        'masses': masses,
                        'status': 'Loaded',
                        'sample_name': sample_name,
                        'data_loaded': False,
                        'is_tofwerk': True
                    }
                    
                    self.sample_name_to_folder[sample_name] = h5_path
                    valid_files.append(h5_path)
                    
                except Exception as e:
                    _itk_log.exception("Handled exception in handle_tofwerk_import")
                    sample_name = h5_file.stem
                    self.folder_data[h5_path] = {
                        'status': f'Error: {e!s}',
                        'sample_name': sample_name,
                        'data_loaded': False,
                        'is_tofwerk': True
                    }
                    self.sample_name_to_folder[sample_name] = h5_path
                    
                    _itk_log.error(f"Warning: Error loading {sample_name}: {e!s}")
                    continue
            
            progress.setValue(80)
            progress.setLabelText("Finalizing setup...")
            QApplication.processEvents()
            
            if not valid_files:
                raise ValueError("No valid TOFWERK files were found.")
            
            self.particle_folder_paths.extend(valid_files)
            
            if all_masses_from_files:
                if self.all_masses:
                    self.all_masses = sorted(list(set(self.all_masses + all_masses_from_files)))
                else:
                    self.all_masses = sorted(list(set(all_masses_from_files)))
            
            progress.setValue(90)
            progress.setLabelText("Updating interface...")
            QApplication.processEvents()
            
            self.update_folder_list()
            self.enable_ui_elements()
            
            progress.setValue(100)
            progress.close()
            
        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(
                self,
                "Import Error",
                f"Error importing TOFWERK files: {e!s}"
            )

    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def process_folder_selection(self, selected_paths):
        """
        Process selected folders.
        
        Args:
            selected_paths: List of folder paths to process
            
        Validates folders, loads data, checks mass consistency, and updates UI.
        """
        try:
            progress = QProgressDialog("Processing particle data folders...", "Cancel", 0, 100, self)
            progress.setAttribute(Qt.WA_DeleteOnClose)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()
            
            snapshot = self._particle_snapshot()
            selected_paths = [p for p in selected_paths if p not in self.particle_folder_paths]
            if not selected_paths:
                progress.close()
                return

            total_paths = len(selected_paths)
            valid_folders = []
            all_masses_sets = []

            for i, path in enumerate(selected_paths):
                progress.setValue(int((i / total_paths) * 90))
                folder_name = Path(path).name
                progress.setLabelText(
                    f"Processing {folder_name} ({i+1}/{total_paths})...")
                QApplication.processEvents()
                
                if progress.wasCanceled():
                    break
                    
                try:
                    masses, signals, run_info = run_in_background(
                        loading.vitesse_loading.read_nu_directory,
                        path=path,
                        max_integ_files=1,
                        autoblank=False,
                        raw=False
                    )
                    
                    all_masses_sets.append(set(masses))
                    
                    sample_name = run_info.get("SampleName", Path(path).name)
                    
                    self.folder_data[path] = {
                        'masses': masses,
                        'signals': signals,
                        'run_info': run_info,
                        'status': 'Loaded',
                        'sample_name': sample_name
                    }
                    
                    self.sample_name_to_folder[sample_name] = path
                    valid_folders.append(path)
                    
                except Exception as e:
                    sample_name = Path(path).name
                    self.folder_data[path] = {
                        'status': f'Error: {e!s}',
                        'sample_name': sample_name
                    }
                    self.sample_name_to_folder[sample_name] = path
                    QMessageBox.warning(self, "Loading Error", 
                                    f"Error loading {folder_name}: {e!s}")

            progress.setValue(90)
            progress.setLabelText("Validating mass consistency...")
            QApplication.processEvents()

            compared = ([set(snapshot[3])] if snapshot[3] else []) + all_masses_sets
            if len(compared) > 1:
                first_masses = compared[0]
                if not all(masses_set == first_masses for masses_set in compared):
                    QMessageBox.warning(
                        self, 
                        "Mass Inconsistency", 
                        "Selected folders have different mass ranges. "
                        "All folders must have identical mass configurations for proper analysis."
                    )

            if all_masses_sets and not snapshot[3]:
                self.all_masses = sorted(list(all_masses_sets[0]))
            self.particle_folder_paths = list(snapshot[0]) + valid_folders

            progress.setValue(100)
            progress.close()

            self.update_folder_list()
            self.enable_ui_elements()

        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(self, "Error", f"Error processing folders: {e!s}")
            self._restore_particles(locals().get('snapshot'))

    def select_data_files(self):
        """
        Handle data file selection for the particle samples.

        Opens a file dialog for selecting data files (CSV, TXT, Excel formats)
        and starts the CSV import with its column configuration.
        """
        try:
            file_paths, _ = QFileDialog.getOpenFileNames(
                self,
                "Select Data Files for Particle Analysis",
                "",
                "Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb);;CSV Files (*.csv);;Text Files (*.txt);;Excel Files (*.xls *.xlsx *.xlsm *.xlsb);;All Files (*)"
            )

            if file_paths:
                self.process_csv_selection(file_paths)

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting data files: {e!s}")

    def process_csv_selection(self, file_paths):
        """
        Process selected CSV files.
        
        Args:
            file_paths: List of CSV file paths to process
            
        Shows CSV structure configuration dialog and initiates import.
        """
        from loading.csv import show_csv_structure_dialog
        
        config = show_csv_structure_dialog(file_paths, self)
        
        if config:
            self.process_csv_import(config)

    def process_csv_import(self, config):
        """
        Process CSV import with given configuration.
        
        Args:
            config: CSV configuration dictionary
            
        Starts background thread to process CSV files and handle results.
        """
        try:
            previous = getattr(self, '_csv_progress', None)
            if previous is not None:
                previous.deleteLater()
            progress = QProgressDialog("Importing CSV data...", "Cancel", 0, 100, self)
            self._csv_progress = progress
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.show()
            
            from loading.csv import CSVDataProcessThread
            
            self.csv_thread = CSVDataProcessThread(config)
            self.csv_thread.progress.connect(progress.setValue)
            self.csv_thread.finished.connect(self.handle_csv_import_finished)
            self.csv_thread.error.connect(self.handle_error)
            self.csv_thread.start()
            busy_until_done(self, "Reading calibration files", self.csv_thread,
                            own_progress=True, delay=0.4)
            
        except Exception as e:
            progress.setVisible(False)
            QMessageBox.critical(self, "Import Error", f"Error importing CSV: {e!s}")

    def handle_csv_import_finished(self, data, run_info, time_array, sample_name, analysis_datetime):
        """
        Handle completion of CSV import.
        
        Args:
            data: Dictionary mapping masses to signal arrays
            run_info: Run information dictionary
            time_array: Time array for the data
            sample_name: Name of the sample
            analysis_datetime: Analysis datetime string
            
        Converts CSV data to folder-compatible structure and updates UI.
        """
        try:
            folder_path = f"csv_{sample_name}"
            
            self.folder_data[folder_path] = {
                'masses': list(data.keys()),
                'signals': np.column_stack([data[mass] for mass in data.keys()]),
                'run_info': run_info,
                'status': 'Loaded',
                'sample_name': sample_name,
                'source_type': 'csv',
                'isotope_signal': None,
                'time_array': time_array
            }
            
            self.sample_name_to_folder[sample_name] = folder_path
            if folder_path not in self.particle_folder_paths:
                self.particle_folder_paths.append(folder_path)
            
            if self.all_masses is None:
                self.all_masses = sorted(list(data.keys()))
            
            self.update_folder_list()
            self.enable_ui_elements()
            
            self.folder_status_label.setText(f"Successfully imported CSV data for {sample_name}")
            
        except Exception as e:
            QMessageBox.critical(self, "CSV Import Error", f"Error processing CSV import: {e!s}")

    def handle_error(self, error_message):
        """
        Handle errors from data processing threads.
        
        Args:
            error_message: Error message string
        """
        QMessageBox.critical(self, "Error", f"An error occurred: {error_message}")
                            
    def auto_fill_concentrations(self):
        """
        Automatically fill concentration values based on sample names.
        
        Attempts to extract concentration values from sample names using pattern
        matching for common formats and units.
        """
        if self.concentration_table.rowCount() == 0:
            QMessageBox.information(self, "Auto-Fill", "No samples available to auto-fill.")
            return
            
        self.ignore_concentration_item_changed = True
        filled_count = 0
        
        try:
            for row in range(self.concentration_table.rowCount()):
                sample_item = self.concentration_table.item(row, 0)
                if sample_item:
                    sample_name = sample_item.text()
                    concentration = self.extract_concentration_from_sample_name(sample_name)
                    
                    if concentration != "-1":
                        concentration_item = self.concentration_table.item(row, 1)
                        if not concentration_item or concentration_item.text() in ["-1", ""]:
                            self.concentration_table.setItem(row, 1, QTableWidgetItem(concentration))
                            filled_count += 1
        finally:
            self.ignore_concentration_item_changed = False

    def show_concentration_context_menu(self, position):
        """
        Show context menu for concentration table operations.
        
        Args:
            position: Position where context menu was requested
            
        Displays menu with options to set common concentration values or exclude cells.
        """
        menu = QMenu()
        
        set_minus_one_action = menu.addAction("Set to -1 (Exclude from Calibration)")
        set_zero_action = menu.addAction("Set to 0 (Blank)")
        
        menu.addSeparator()
        concentrations_menu = menu.addMenu("Set Concentration")
        
        common_concentrations = [0.1, 0.5, 1, 2, 5, 10, 20, 50, 100]
        conc_actions = {}
        
        for conc in common_concentrations:
            action = concentrations_menu.addAction(f"{conc} ppb")
            conc_actions[action] = conc

        remove_action = None
        rows = sorted({index.row() for index in self.concentration_table.selectedIndexes()})
        if rows:
            menu.addSeparator()
            remove_action = menu.addAction(remove_menu_icon(), remove_menu_label(len(rows)))

        action = menu.exec(self.concentration_table.viewport().mapToGlobal(position))

        if remove_action is not None and action == remove_action:
            self.remove_selected_standards()
        elif action == set_minus_one_action:
            self.set_selected_cells_to_minus_one()
        elif action == set_zero_action:
            self.set_selected_concentration_cells_to_value(0)
        elif action in conc_actions:
            self.set_selected_concentration_cells_to_value(conc_actions[action])

    def set_selected_cells_to_minus_one(self):
        """Set selected concentration cells to -1."""
        self.set_selected_concentration_cells_to_value(-1)

    def set_selected_concentration_cells_to_value(self, value):
        """
        Set selected concentration cells to a specific value.
        
        Args:
            value: Value to set in selected cells
        """
        selected_ranges = self.concentration_table.selectedRanges()
        if not selected_ranges:
            return
            
        self.ignore_concentration_item_changed = True
        try:
            for range_obj in selected_ranges:
                for row in range(range_obj.topRow(), range_obj.bottomRow() + 1):
                    for col in range(range_obj.leftColumn(), range_obj.rightColumn() + 1):
                        if col == 1:
                            self.concentration_table.setItem(row, col, QTableWidgetItem(f"{value}"))
        finally:
            self.ignore_concentration_item_changed = False

    def on_concentration_data_changed(self, item):
        """
        Handle data changes in the concentration table.
        
        Args:
            item: Table item that was changed
        """
        if not self.ignore_concentration_item_changed:
            pass

    def on_concentration_table_clicked(self, row, col):
        """
        Handle clicks on concentration table to show raw data.
        
        Args:
            row: Row index that was clicked
            col: Column index that was clicked
        """
        if row < 0 or row >= len(self.calibration_folder_paths):
            return

        folder_path = self.calibration_folder_paths[row]
        sample_item = self.concentration_table.item(row, 0)
        sample_name = sample_item.text() if sample_item else Path(folder_path).name

        if self.current_calibration_view == "calibration":
            self.current_calibration_view = "raw"
            if getattr(self, 'view_toggle_button', None) is not None:
                self.view_toggle_button.setText("📈 Show Calibration")
        self._calibration_plot_stack.setCurrentWidget(self.calibration_raw_plot)
        self.show_calibration_sample_raw_data(folder_path, sample_name)

    def show_calibration_sample_raw_data(self, folder_path, sample_name):
        """
        Show raw data for a calibration sample using cached data.
        Supports NU folders, CSV files, and TOFWERK files.
        Uses EnhancedPlotWidget so the user can draw time-exclusion bands
        that will be respected by calculate_calibration (mirrors ionic_CAL.py).
        
        Args:
            folder_path: Path to the sample folder or virtual path
            sample_name: Display name of the sample
        """
        if not hasattr(self, 'selected_element') or not self.selected_element:
            self.calibration_sample_label.setText("Please select an element first")
            return
            
        if folder_path not in self.calibration_data_cache:
            self.calibration_sample_label.setText("Data not cached. Please reload calibration folders.")
            return
            
        cached_data = self.calibration_data_cache[folder_path]
        
        if cached_data.get('status') != 'Loaded':
            self.calibration_sample_label.setText(f"Error: {cached_data.get('status', 'Unknown error')}")
            return
        
        try:
            masses = cached_data['masses']
            signals = cached_data['signals']
            is_tofwerk = cached_data.get('is_tofwerk', False)
            
            if 'selected_isotope' in self.selected_element:
                element_mass = self.selected_element['selected_isotope']
            else:
                element_mass = self.selected_element['isotopes'][0]
            
            element_symbol = self.selected_element['symbol']
            isotope_key = f"{element_symbol}-{element_mass}"
            
            mass_index = np.argmin(np.abs(masses - element_mass))
            
            if is_tofwerk:
                dwell_time = cached_data['dwell_time']
                
                if hasattr(signals.dtype, 'names') and signals.dtype.names:
                    field_name = signals.dtype.names[mass_index]
                    isotope_signal = signals[field_name]
                else:
                    isotope_signal = signals[:, mass_index]
                
                time_array = np.arange(len(isotope_signal)) * dwell_time
                
            else:
                run_info = cached_data['run_info']
                isotope_signal = signals[:, mass_index]
                
                acqtime = run_info["SegmentInfo"][0]["AcquisitionPeriodNs"] * 1e-9
                accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
                dwell_time = acqtime * accumulations
                time_array = np.arange(len(isotope_signal)) * dwell_time
            
            self.calibration_raw_plot.clear()
            self.calibration_raw_plot.plot(
                x=time_array, 
                y=isotope_signal, 
                pen=pg.mkPen(color=(30, 144, 255), width=1), 
                name='Raw Signal'
            )
            
            isotope_label = Isotope(element_mass, element_symbol).name
            self.calibration_raw_plot.setLabel('left', 'Counts')
            self.calibration_raw_plot.setLabel('bottom', 'Time (s)')
            
            source_type = "TOFWERK" if is_tofwerk else cached_data.get('source_type', 'NU').upper()
            self.calibration_raw_plot.setTitle(f"Raw Data - {sample_name} ({isotope_label}) [{source_type}]")

            self._current_ionic_cal_folder      = folder_path
            self._current_ionic_cal_isotope_key = isotope_key

            self._restore_ionic_calibration_exclusions(folder_path, isotope_key)

            avg_signal = np.mean(isotope_signal)
            self.calibration_sample_label.setText(f"{sample_name} - Avg: {avg_signal:.1f} counts [{source_type}]")
            
        except Exception as e:
            _itk_log.exception("Handled exception in show_calibration_sample_raw_data")
            self.calibration_sample_label.setText(f"Error displaying data: {e!s}")
            import traceback
            traceback.print_exc()
                                
    def extract_concentration_from_sample_name(self, sample_name):
        """
        Extract concentration value from sample name using flexible pattern matching.
        
        Args:
            sample_name: Sample name string to parse
            
        Returns:
            Concentration value as string, or "-1" if not found
        """
        import re
        
        sample_name_lower = sample_name.lower().strip()
        
        blank_patterns = ['blank', 'blanc', 'blk', 'background', 'bkg', 'zero']
        if any(pattern in sample_name_lower for pattern in blank_patterns):
            return "0"

        concentration_patterns = [
            (r'(\d+(?:\.\d+)?)\s*ppb', 'ppb'),
            (r'(\d+(?:\.\d+)?)\s*μg/l', 'ppb'),  
            (r'(\d+(?:\.\d+)?)\s*ug/l', 'ppb'),  
            (r'(\d+(?:\.\d+)?)\s*ppm', 'ppm'),
            (r'(\d+(?:\.\d+)?)\s*mg/l', 'ppm'), 
            (r'(\d+(?:\.\d+)?)\s*ppt', 'ppt'),
            (r'(\d+(?:\.\d+)?)\s*ng/l', 'ppt'),  
            (r'(\d+(?:\.\d+)?)\s*$', 'ppb'),
            (r'^(\d+(?:\.\d+)?)(?:\D|$)', 'ppb'),  
        ]
        
        for pattern, unit in concentration_patterns:
            matches = re.findall(pattern, sample_name_lower)
            if matches:
                try:
                    concentration_value = float(matches[0])
                    return str(concentration_value)
                except ValueError:
                    continue
        
        number_matches = re.findall(r'\b(\d+(?:\.\d+)?)\b', sample_name_lower)
        if number_matches:
            common_concentrations = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000]
            
            for match in number_matches:
                try:
                    value = float(match)
                    if value in common_concentrations or (0.01 <= value <= 10000):
                        return str(value)
                except ValueError:
                    continue
        
        return "-1"
                    
    def update_concentration_table(self):
        """
        Update the concentration table with selected folders.
        
        Populates table with sample names, empty concentration fields, and unit selectors.
        Standards that were already in the table keep their concentration and unit.
        """
        previous = {}
        for row in range(self.concentration_table.rowCount()):
            name_item = self.concentration_table.item(row, 0)
            conc_item = self.concentration_table.item(row, 1)
            unit_combo = self.concentration_table.cellWidget(row, 2)
            if name_item is not None:
                previous[name_item.data(Qt.ItemDataRole.UserRole)] = (
                    conc_item.text() if conc_item else "-1",
                    unit_combo.currentText() if unit_combo else "ppb")

        self.concentration_table.setRowCount(len(self.calibration_folder_paths))
        
        numeric_delegate = NumericDelegate(self.concentration_table)
        self.concentration_table.setItemDelegateForColumn(1, numeric_delegate)
        
        for i, folder_path in enumerate(self.calibration_folder_paths):
            cached_name = (self.calibration_data_cache.get(folder_path) or {}).get('sample_name')
            try:
                run_info_path = Path(folder_path) / "run.info"
                if cached_name:
                    sample_name = cached_name
                elif run_info_path.exists():
                    with open(run_info_path, "r", encoding="utf-8", errors="replace") as fp:
                        run_info = json.load(fp)
                    sample_name = run_info.get("SampleName", Path(folder_path).name)
                else:
                    sample_name = Path(folder_path).name
            except (OSError, ValueError, KeyError):
                _itk_log.exception("Handled exception in update_concentration_table")
                sample_name = Path(folder_path).name
            
            sample_item = QTableWidgetItem(sample_name)
            sample_item.setFlags(sample_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            sample_item.setData(Qt.ItemDataRole.UserRole, folder_path)
            self.concentration_table.setItem(i, 0, sample_item)
            
            kept_conc, kept_unit = previous.get(folder_path, ("-1", "ppb"))
            self.concentration_table.setItem(i, 1, QTableWidgetItem(kept_conc))

            unit_combo = QComboBox()
            unit_combo.addItems(["ppb", "ppm", "ppt", "ng/L", "µg/L", "mg/L"])
            unit_combo.setCurrentText(kept_unit)
            self.concentration_table.setCellWidget(i, 2, unit_combo)
        
        self.concentration_table.itemChanged.connect(self.on_concentration_data_changed)

    def validate_calibration_folders(self, folders):
        """Validate that calibration folders have compatible mass ranges.

        Args:
            folders: List of folder paths to validate
        """
        valid_folders = []
        mass_tolerance = 0.1
        
        for folder in folders:
            try:
                masses, _, _ = loading.vitesse_loading.read_nu_directory(folder, max_integ_files=1)
                
                if len(masses) == len(self.all_masses):
                    mass_differences = np.abs(masses - self.all_masses)
                    if np.all(mass_differences <= mass_tolerance):
                        valid_folders.append(folder)
                    else:
                        _itk_log.warning(f"Warning: Folder {Path(folder).name} has incompatible masses")
                else:
                    _itk_log.warning(f"Warning: Folder {Path(folder).name} has different number of masses")
                    
            except Exception as e:
                _itk_log.exception("Handled exception in validate_calibration_folders")
                _itk_log.error(f"Error validating folder {folder}: {e}")
                
        return valid_folders

    def _transport_rate_text(self, transport_rate):
        """Transport rate for the results table, with the efficiency when a flow rate is set.

        Args:
            transport_rate (float): Transport rate in µL/s.

        Returns:
            str: e.g. ``"0.2258 · efficiency 67.7 %"``.
        """
        provider = getattr(self, 'flow_rate_ul_s', None)
        eff = calibration_registry.transport_efficiency_percent(
            transport_rate, provider() if callable(provider) else None)
        text = f"{transport_rate:.4f}"
        return text + (f" · efficiency {eff:.1f} %" if eff is not None else "")

    def refresh_efficiency(self):
        """Rewrite the transport rate cell after the sample flow rate changed."""
        rate = getattr(self, '_last_transport_rate', None)
        if rate is None or self.transport_rate_table.rowCount() == 0:
            return
        self.transport_rate_table.setItem(0, 2, QTableWidgetItem(self._transport_rate_text(rate)))

    @busy_while("Calculating the calibration", own_progress=True, delay=0.4)
    def calculate_calibration(self):
        """
        Calculate ionic calibration with multiple regression methods using cached data.
        Supports NU folders, CSV files, and TOFWERK files.
        
        Processes cached calibration data, performs selected regression method,
        and enables calibration visualization toggle.
        """
        if not hasattr(self, 'selected_element') or not self.selected_element:
            QMessageBox.warning(self, "Error", "Please select an element first.")
            return
            
        if self.concentration_table.rowCount() == 0:
            QMessageBox.warning(self, "Error", "Please select calibration folders first.")
            return

        progress = QProgressDialog("Calculating calibration...", None, 0, 100, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(500)
        quiet_progress(self, progress)
        progress.setValue(10)
        QApplication.processEvents()

        try:
            concentrations = []
            signals = []
            signal_stds = []
            calibration_folders = []
            valid_samples = []

            if 'selected_isotope' in self.selected_element:
                element_mass = self.selected_element['selected_isotope']
            else:
                element_mass = self.selected_element['isotopes'][0]

            progress.setValue(30)
            progress.setLabelText("Processing cached calibration data...")
            QApplication.processEvents()

            for i in range(self.concentration_table.rowCount()):
                folder_path = self.calibration_folder_paths[i]
                concentration_item = self.concentration_table.item(i, 1)
                unit_combo = self.concentration_table.cellWidget(i, 2)
                
                if not concentration_item or not unit_combo:
                    continue
                    
                try:
                    conc = float(concentration_item.text())
                    unit = unit_combo.currentText()
                    
                    if conc == -1:
                        continue
                    
                    conc_ppb = self.convert_concentration_to_ppb(conc, unit)

                    if folder_path not in self.calibration_data_cache:
                        progress.close()
                        QMessageBox.warning(self, "Error", f"Data not cached for row {i+1}. Please reload calibration folders.")
                        return
                        
                    cached_data = self.calibration_data_cache[folder_path]
                    if cached_data.get('status') != 'Loaded':
                        progress.close()
                        QMessageBox.warning(self, "Error", f"Invalid cached data for row {i+1}: {cached_data.get('status')}")
                        return
                    
                    masses = cached_data['masses']
                    folder_signals = cached_data['signals']
                    sample_name = cached_data['sample_name']
                    is_tofwerk = cached_data.get('is_tofwerk', False)

                    mass_index = np.argmin(np.abs(masses - element_mass))

                    element_symbol = self.selected_element.get('symbol', '')
                    isotope_key = f"{element_symbol}-{element_mass}"

                    if abs(float(np.asarray(masses)[mass_index]) - float(element_mass)) > 1.0:
                        progress.close()
                        QMessageBox.warning(
                            self, "Error",
                            f"'{sample_name}' was saved in the project with another element only.\n\n"
                            f"Load the calibration folders again to use {element_symbol}.")
                        return
                    
                    if is_tofwerk:
                        dwell_time = cached_data['dwell_time']
                        
                        if hasattr(folder_signals.dtype, 'names') and folder_signals.dtype.names:
                            field_name = folder_signals.dtype.names[mass_index]
                            isotope_signal = folder_signals[field_name]
                        else:
                            isotope_signal = folder_signals[:, mass_index]
                        
                    else:
                        run_info = cached_data['run_info']
                        acqtime = run_info["SegmentInfo"][0]["AcquisitionPeriodNs"] * 1e-9
                        accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
                        dwell_time = acqtime * accumulations
                        isotope_signal = folder_signals[:, mass_index]

                    time_values = np.arange(len(isotope_signal)) * dwell_time
                    time_mask = np.ones(len(time_values), dtype=bool)
                    for lo, hi in self._ionic_cal_exclusions_element.get(
                            (folder_path, isotope_key), []):
                        time_mask &= ~((time_values >= lo) & (time_values <= hi))
                    for lo, hi in self._ionic_cal_exclusions_sample.get(folder_path, []):
                        time_mask &= ~((time_values >= lo) & (time_values <= hi))
                    if not time_mask.any():
                        continue

                    cps_for_stats = isotope_signal[time_mask] / dwell_time

                    concentrations.append(conc_ppb)
                    signals.append(float(np.mean(cps_for_stats)))
                    signal_stds.append(float(np.std(cps_for_stats)))
                    calibration_folders.append(folder_path)
                    valid_samples.append(sample_name)

                except ValueError as e:
                    progress.close()
                    QMessageBox.warning(self, "Error", f"Invalid concentration for row {i+1}: {e!s}")
                    return
                except Exception as e:
                    progress.close()
                    QMessageBox.warning(self, "Error", f"Failed to process cached data from row {i+1}: {e!s}")
                    import traceback
                    traceback.print_exc()
                    return

            if len(concentrations) < 2:
                progress.close()
                QMessageBox.warning(self, "Insufficient Data", "Need at least 2 valid calibration points.")
                return

            progress.setValue(80)
            progress.setLabelText("Performing calibration calculation...")
            QApplication.processEvents()

            concentrations = np.array(concentrations)
            signals = np.array(signals)
            signal_stds = np.array(signal_stds)

            self.ionic_excluded_folders = {
                f for f in self.ionic_excluded_folders
                if f in calibration_folders
            }

            method = self.calibration_method_combo.currentText()
            results = self.perform_ionic_calibration(
                concentrations, signals, method,
                y_std=signal_stds,
                folders=calibration_folders,
                sample_names=valid_samples,
            )
            if results is None:
                progress.close()
                QMessageBox.warning(self, "Insufficient Data",
                                    "Need at least 2 included calibration points.")
                return

            self.ionic_calibration_slope = results['slope']
            self.ionic_calibration_intercept = results['intercept']
            self.ionic_calibration_r_squared = results['r_squared']

            progress.setValue(90)
            progress.setLabelText("Updating plots...")
            QApplication.processEvents()
            
            progress.setValue(100)
            
            progress.close()
            
            if hasattr(self, 'view_toggle_button') and self.view_toggle_button is not None:
                try:
                    self.view_toggle_button.setEnabled(True)
                except RuntimeError:
                    _itk_log.exception("Handled exception in calculate_calibration")
                    _itk_log.error("Warning: Toggle button was deleted, skipping enable")
            
        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(self, "Calibration Error", f"Error during calibration: {e!s}")
            import traceback
            _itk_log.error("Full error traceback:")
            traceback.print_exc()

    def convert_concentration_to_ppb(self, value, unit):
        """Convert concentration to ppb.

        Args:
            value: Concentration value
            unit: Unit string (ppb, ppm, ppt, etc.)
        """
        conversion_factors = {
            "ppt": 0.001,
            "ng/L": 0.001, 
            "ppb": 1.0,
            "µg/L": 1.0,
            "ppm": 1000.0,
            "mg/L": 1000.0
        }
        return value * conversion_factors.get(unit, 1.0)

    IONIC_METHOD_KEYS = {
        'Force through zero': 'zero',
        'Simple linear': 'simple',
        'Weighted': 'weighted',
    }

    def perform_ionic_calibration(self, x, y, method, y_std=None, folders=None,
                                  sample_names=None):
        """
        Perform the ionic calibration with the shared regression helpers.

        Runs the same three fits as the Ionic Calibration window
        (``te_common.run_all_fits_on_subset``: force-through-zero, OLS and
        weighted least squares, plus LOD / LOQ / BEC) on the points that are
        not excluded, stores the full record in ``self.ionic_calibration_result``
        and returns the fit selected by *method*.

        Args:
            x (np.ndarray): Concentration values in ppb.
            y (np.ndarray): Mean signal values in cps.
            method (str): 'Force through zero', 'Simple linear' or 'Weighted'.
            y_std (np.ndarray | None): Signal standard deviations; zeros when
                not supplied (the weighted fit then falls back to OLS).
            folders (list | None): Folder path per point, used as the identity
                for point exclusion.
            sample_names (list | None): Display names per point, used in the
                plot tooltips.

        Returns:
            dict | None: 'slope', 'intercept', 'r_squared', 'y_fit', 'lod',
            'loq', 'bec' and 'method', or None when fewer than 2 points remain.
        """
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        if y_std is None or len(y_std) != len(y):
            y_std = np.zeros_like(y)
        else:
            y_std = np.asarray(y_std, dtype=float)
        if folders is None or len(folders) != len(y):
            folders = [f"Point {i + 1}" for i in range(len(y))]
        if sample_names is None or len(sample_names) != len(y):
            sample_names = [Path(str(f)).name for f in folders]

        included_mask = np.array(
            [f not in self.ionic_excluded_folders for f in folders])

        record = run_all_fits_on_subset(x, y, y_std, included_mask, 'N/A')
        if record is None:
            return None

        record['folders'] = list(folders)
        record['sample_names'] = list(sample_names)
        record['excluded_folders'] = sorted(self.ionic_excluded_folders)
        self.ionic_calibration_result = record

        selected = dict(record[self.IONIC_METHOD_KEYS.get(method, 'zero')])
        selected['method'] = method
        return selected


    def calculate_transport_rate(self):
        """
        Calculate transport rate based on particle and ionic calibrations.
        
        Combines particle and ionic calibration slopes to determine transport rate,
        calculates particle size distributions, and updates results displays.
        """
        if not hasattr(self, 'particle_calibration_slope') or not hasattr(self, 'ionic_calibration_slope'):
            QMessageBox.warning(self, "Error", "Please perform both particle and ionic calibrations first.")
            return

        progress_dialog = QDialog(self)
        progress_dialog.setAttribute(Qt.WA_DeleteOnClose)
        progress_dialog.setWindowTitle("Calculating Transport Rate")
        progress_layout = QVBoxLayout(progress_dialog)
        
        progress_label = QLabel("Calculating transport rate...")
        progress_layout.addWidget(progress_label)
        
        progress_bar = QProgressBar()
        progress_bar.setRange(0, 100)
        progress_bar.setValue(20)
        progress_layout.addWidget(progress_bar)
        
        progress_dialog.setModal(True)
        progress_dialog.show()
        QApplication.processEvents()

        try:
            ionic_calibration_unit = self.concentration_table.cellWidget(0, 2).currentText()

            adjusted_ionic_slope = self.ionic_calibration_slope
            if ionic_calibration_unit in ["ppb", "µg/L"]:
                adjusted_ionic_slope /= 1000

            transport_rate = adjusted_ionic_slope / self.particle_calibration_slope

            conversion_factor = adjusted_ionic_slope / transport_rate
            
            self.calibration_completed.emit("Mass Method", transport_rate)

            self.transport_rate_table.setRowCount(0)

            self.transport_rate_table.insertRow(0)
            self.transport_rate_table.setItem(0, 0, QTableWidgetItem(f"{self.particle_calibration_slope:.2e} counts/fg"))
            self.transport_rate_table.setItem(0, 1, QTableWidgetItem(f"{self.ionic_calibration_slope:.2e} counts/s per {ionic_calibration_unit}"))
            self._last_transport_rate = transport_rate
            self.transport_rate_table.setItem(0, 2, QTableWidgetItem(self._transport_rate_text(transport_rate)))
            self.transport_rate_table.setItem(0, 3, QTableWidgetItem(f"{self.ionic_calibration_r_squared:.4f}"))

            all_diameters = {}
            folder_count = len(self.particle_folder_paths)
            
            progress_label.setText("Calculating particle masses and diameters...")
            progress_bar.setValue(40)
            QApplication.processEvents()
            
            default_element_density = 0
            if hasattr(self, 'selected_element') and self.selected_element:
                default_element_density = self.selected_element.get('density', 0)
            
            for folder_index, folder_path in enumerate(self.particle_folder_paths):
                folder_name = Path(folder_path).name
                with log_context(sample=folder_name, method="transport_rate_mass"):
                    progress_label.setText(f"Processing folder {folder_index+1}/{folder_count}: {folder_name}")
                    progress_bar.setValue(40 + (40 * folder_index // folder_count))
                    QApplication.processEvents()
                
                    if folder_path not in self.detected_particles or not self.detected_particles[folder_path]:
                        continue
                
                    density = self.folder_densities.get(folder_path, self.default_density)
        
                    if density <= 0:
                        density = default_element_density

                    if density <= 0:
                        _itk_log.warning(f"Warning: Skipping folder {folder_name} - no valid density available")
                        continue
                    
                    folder_diameters = []
                    skipped_particles = 0

                    particles = self.detected_particles[folder_path]
                    for particle in particles:
                        if particle is None:
                            continue
                        
                        total_counts = particle['total_counts']
                    
                        if total_counts <= 0:
                            continue
                    
                        try:
                            mass_fg = total_counts / conversion_factor
                        
                            volume_cm3 = (mass_fg * 1e-15) / density
                        
                            if volume_cm3 <= 0:
                                continue
                            
                            diameter_nm = 2 * (3 * volume_cm3 / (4 * np.pi))**(1/3) * 1e7
                        
                            if diameter_nm > 0 and not np.isnan(diameter_nm) and not np.isinf(diameter_nm):
                                folder_diameters.append(diameter_nm)
                        
                        except (ZeroDivisionError, ValueError, OverflowError):
                            skipped_particles += 1
                            continue

                    if skipped_particles:
                        _itk_log.warning(
                            f"{folder_name}: skipped {skipped_particles} particle(s) "
                            f"with invalid diameter (zero/negative/overflow)."
                        )

                    if folder_diameters:
                        all_diameters[folder_name] = folder_diameters
            
            progress_label.setText("Generating diameter distribution plot...")
            progress_bar.setValue(90)
            QApplication.processEvents()
            
            self.plot_multiple_diameter_distributions(all_diameters)
            
            progress_dialog.close()
            
            valid_folders = len(all_diameters)
            total_particles = sum(len(diameters) for diameters in all_diameters.values())
            
        except Exception as e:
            progress_dialog.close()
            QMessageBox.critical(self, "Transport Rate Error", f"Error calculating transport rate: {e!s}")

    def plot_multiple_diameter_distributions(self, all_diameters):
        """
        Plot one histogram of particle diameters per file, in the IsotopeTrack plot style.

        The statistics box lists each file, then, for diameters measured in several
        files, the mean ± SD of the file means.

        Args:
            all_diameters (dict): Folder name -> list of particle diameters (nm).
        """
        self._last_diameters = all_diameters
        plot = self.diameter_distribution_plot
        plot.clear()
        p = theme.palette

        if not all_diameters:
            plot.setTitle("No particle data available")
            return
        plot.setTitle(None)

        nominal = {}
        for folder_path in self.particle_folder_paths:
            nominal[Path(folder_path).name] = self.folder_diameters.get(folder_path, self.default_diameter)

        colors = HISTOGRAM_COLORS
        global_min = float('inf')
        global_max = float('-inf')
        y_top = 0
        file_lines = []
        by_size = {}

        for folder_idx, (folder_name, diameters) in enumerate(all_diameters.items()):
            if not diameters:
                continue
            color = colors[folder_idx % len(colors)]
            global_min = min(global_min, min(diameters))
            global_max = max(global_max, max(diameters))

            y, edges = np.histogram(diameters, bins=30)
            x = (edges[:-1] + edges[1:]) / 2
            y_top = max(y_top, int(y.max()))
            plot.addItem(pg.BarGraphItem(x=x, height=y, width=(x[1] - x[0]) * 0.8,
                                         brush=pg.mkBrush(*color), pen=pg.mkPen(None),
                                         name=folder_name))

            mean = float(np.mean(diameters))
            file_lines.append(
                f"<b>{folder_name}</b>: {mean:.1f} nm (median {np.median(diameters):.1f}, "
                f"n={len(diameters)})")
            size = nominal.get(folder_name)
            if size is not None and size > 0:
                by_size.setdefault(size, []).append(mean)

        size_lines = []
        for size, means in sorted(by_size.items()):
            if len(means) > 1:
                arr = np.asarray(means)
                size_lines.append(f"<b>{size:g} nm</b> ({len(means)} files): "
                                  f"{arr.mean():.1f} ± {arr.std(ddof=1):.1f} nm")

        lines = file_lines + ([""] + size_lines if size_lines else [])
        box = pg.TextItem(
            html=(f"<div style='background:{p.bg_secondary}; color:{p.text_primary};"
                  f" border:1px solid {p.border}; padding:6px 9px; font-size:10pt;'>"
                  + "<br>".join(lines) + "</div>"),
            anchor=(0, 0))
        x_padding = (global_max - global_min) * 0.1 or 1.0
        box.setPos(global_min - x_padding * 0.9, y_top * 1.25)
        plot.addItem(box)

        plot.setXRange(global_min - x_padding, global_max + x_padding, padding=0)
        plot.setYRange(0, y_top * 1.3 if y_top else 1, padding=0)
        plot.setLabel('left', 'Particles')
        plot.setLabel('bottom', 'Diameter', units='nm')
        plot.apply_theme()

    def _show_particle_list_menu(self, position):
        """Offer to remove the selected particle samples from the list's context menu.

        Args:
            position (QPoint): Click position in the list viewport.
        """
        rows = sorted({index.row() for index in self.folder_list.selectedIndexes()})
        if not rows:
            return
        menu = QMenu(self)
        action = menu.addAction(remove_menu_icon(), remove_menu_label(len(rows)))
        if menu.exec(self.folder_list.viewport().mapToGlobal(position)) == action:
            self.remove_selected_particle_samples()

    def _clear_transport_results(self):
        """Clear the regression and transport rate results that no longer apply."""
        self._last_regression = None
        if hasattr(self, 'particle_calibration_slope'):
            del self.particle_calibration_slope
        if getattr(self, 'regression_plot', None) is not None:
            self.regression_plot.clear()
        self.transport_rate_table.setRowCount(0)

    def remove_selected_particle_samples(self):
        """Remove the particle samples selected in the list, after confirmation.

        Their data, detection results, diameters, densities, exclusions and
        detection rows are dropped. The regression and transport rate are
        cleared so the user calculates again.
        """
        rows = sorted({index.row() for index in self.folder_list.selectedIndexes()})
        folders = [self.particle_folder_paths[r] for r in rows if r < len(self.particle_folder_paths)]
        if not folders:
            QMessageBox.information(self, "Remove Samples",
                                    "Select the particle samples you want to remove in the list.")
            return
        names = [self.folder_data.get(f, {}).get('sample_name', Path(f).name) for f in folders]
        if not confirm_remove_samples(
                self, names, "The regression and transport rate are cleared — calculate again."):
            return

        for folder_path, name in zip(folders, names):
            self.particle_folder_paths.remove(folder_path)
            self.folder_data.pop(folder_path, None)
            self.sample_name_to_folder.pop(name, None)
            for store in (self.detection_results, self.detected_particles, self.folder_avg_counts,
                          self.folder_diameters, self.folder_densities):
                store.pop(folder_path, None)
            self._exclusion_regions_by_sample.pop(name, None)
        remove_rows_by_name(self.detection_params_table, set(names))
        self._clear_transport_results()

        self.update_folder_list()
        self.enable_ui_elements()
        self.update_file_info_table()
        if self.detection_results:
            self._show_detected_sample()
        else:
            self.results_table.clear_rows()
            self.plot_widget.clear()
        mark_project_unsaved(self)

    def remove_selected_standards(self):
        """Remove every ionic standard that has a selected cell, after confirmation.

        The standard's data, concentration row and exclusions are dropped. The
        ionic fit and transport rate are cleared so the user calculates again.
        """
        rows = sorted({index.row() for index in self.concentration_table.selectedIndexes()})
        rows = [r for r in rows if r < len(self.calibration_folder_paths)]
        if not rows:
            QMessageBox.information(self, "Remove Standards",
                                    "Select a cell in the rows of the standards you want to remove.")
            return
        names = []
        for row in rows:
            item = self.concentration_table.item(row, 0)
            names.append(item.text() if item else f"Row {row + 1}")
        if not confirm_remove_samples(
                self, names, "The ionic calibration and transport rate are cleared — calculate again."):
            return

        self.concentration_table.blockSignals(True)
        try:
            for row in reversed(rows):
                folder_path = self.calibration_folder_paths.pop(row)
                self.calibration_data_cache.pop(folder_path, None)
                self._ionic_cal_exclusions_sample.pop(folder_path, None)
                for key in [k for k in self._ionic_cal_exclusions_element
                            if isinstance(k, tuple) and k and k[0] == folder_path]:
                    self._ionic_cal_exclusions_element.pop(key, None)
                self.ionic_excluded_folders.discard(folder_path)
                self.concentration_table.removeRow(row)
        finally:
            self.concentration_table.blockSignals(False)

        for attr in ('ionic_calibration_slope', 'ionic_calibration_intercept',
                     'ionic_calibration_r_squared'):
            if hasattr(self, attr):
                delattr(self, attr)
        self.ionic_calibration_result = None
        self.transport_rate_table.setRowCount(0)
        self.concentration_table.clearSelection()
        mark_project_unsaved(self)

    def _project_info_for(self, folder_path):
        """Return where a particle sample is stored in the project file, or None.

        Args:
            folder_path (str): Sample source.

        Returns:
            dict | None: Entry of the TE index for this sample.
        """
        store = getattr(self, '_project_store', None)
        if not store or not store[0]:
            return None
        return store[1].get(folder_path)

    def attach_project_store(self, project_path, index, ionic_index=None):
        """Read the samples stored in a project file from now on.

        Args:
            project_path (str): Project file path.
            index (dict): Particle sample source -> stored entry.
            ionic_index (dict | None): Ionic standard source -> stored entry.
        """
        self._project_store = (project_path, dict(index or {}))
        self._project_ionic_index = dict(ionic_index or {})

    def _standard_element_signal(self, cached, element_mass):
        """Return the selected element signal of one cached ionic standard.

        Args:
            cached (dict): Entry of ``calibration_data_cache``.
            element_mass (float): Selected isotope mass.

        Returns:
            tuple | None: (signal, stored mass, dwell time), or None.
        """
        if cached.get('status') != 'Loaded' or cached.get('signals') is None:
            return None
        masses = np.asarray(cached['masses'], dtype=np.float64)
        idx = int(np.argmin(np.abs(masses - float(element_mass))))
        if abs(masses[idx] - float(element_mass)) > 1.0:
            return None
        signals = cached['signals']
        if hasattr(signals.dtype, 'names') and signals.dtype.names:
            signal = np.asarray(signals[signals.dtype.names[idx]])
        else:
            signal = np.asarray(signals)[:, idx]
        dwell = cached.get('dwell_time')
        if dwell is None and cached.get('run_info'):
            try:
                run_info = cached['run_info']
                acqtime = run_info["SegmentInfo"][0]["AcquisitionPeriodNs"] * 1e-9
                dwell = acqtime * run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
            except (KeyError, IndexError, TypeError):
                dwell = None
        if dwell is None and cached.get('time_array') is not None and len(cached['time_array']) > 1:
            dwell = float(np.mean(np.diff(cached['time_array'])))
        if dwell is None:
            return None
        return signal, float(masses[idx]), float(dwell)

    def export_memory_arrays(self):
        """Return the selected element signal of every loaded sample and standard.

        Only the element used for the calibration is kept in the project.

        Returns:
            tuple[dict, dict]: (particle samples, ionic standards), each
            source -> {'channels': {mass: array}, 'time_array': array}.
        """
        particles = {}
        standards = {}
        if not self.selected_element or self.selected_element.get('selected_isotope') is None:
            return particles, standards
        element_mass = self.selected_element['selected_isotope']
        for folder_path in self.particle_folder_paths:
            data = self.folder_data.get(folder_path, {})
            signal = data.get('isotope_signal')
            time_array = data.get('time_array')
            if signal is None or time_array is None:
                continue
            mass = data.get('selected_mass', element_mass)
            particles[folder_path] = {'channels': {float(mass): signal}, 'time_array': time_array}
        for folder_path in self.calibration_folder_paths:
            found = self._standard_element_signal(self.calibration_data_cache.get(folder_path) or {}, element_mass)
            if found is None:
                continue
            signal, mass, dwell = found
            standards[folder_path] = {
                'channels': {mass: signal},
                'time_array': np.arange(len(signal)) * dwell,
            }
        return particles, standards

    def export_project_state(self):
        """Return the window state stored inside a project file.

        Detected particles and the ionic fit are not stored: they are computed
        again on restore from the same signals and settings. Must be called on
        the GUI thread.

        Returns:
            dict: Session state.
        """
        from save_export.te_store import picklable_dict

        folder_meta = {}
        for folder_path in self.particle_folder_paths:
            data = self.folder_data.get(folder_path, {})
            folder_meta[folder_path] = {
                'sample_name': data.get('sample_name', Path(folder_path).name),
                'status': data.get('status', 'Unknown'),
                'is_tofwerk': bool(data.get('is_tofwerk')),
            }

        calibration_meta = {}
        for folder_path in self.calibration_folder_paths:
            cached = self.calibration_data_cache.get(folder_path) or {}
            calibration_meta[folder_path] = picklable_dict({
                key: cached.get(key) for key in
                ('sample_name', 'status', 'source_type', 'is_tofwerk', 'run_info')
            })

        detection_params = []
        for row in range(self.detection_params_table.rowCount()):
            item = self.detection_params_table.item(row, 0)
            detection_params.append({
                'sample_name': item.text() if item else '',
                'params': self.get_sample_detection_parameters(row),
            })

        concentration_rows = []
        for row in range(self.concentration_table.rowCount()):
            item = self.concentration_table.item(row, 1)
            unit = self.concentration_table.cellWidget(row, 2)
            concentration_rows.append({
                'conc': item.text() if item else '-1',
                'unit': unit.currentText() if unit is not None else 'ppb',
            })

        transport_rows = []
        for row in range(self.transport_rate_table.rowCount()):
            values = []
            for col in range(self.transport_rate_table.columnCount()):
                item = self.transport_rate_table.item(row, col)
                values.append(item.text() if item else '')
            transport_rows.append(values)

        return {
            'particle_folder_paths': list(self.particle_folder_paths),
            'folder_meta': folder_meta,
            'sample_name_to_folder': dict(self.sample_name_to_folder),
            'all_masses': [float(m) for m in (self.all_masses or [])],
            'selected_element': picklable_dict(self.selected_element),
            'default_diameter': self.default_diameter,
            'default_density': self.default_density,
            'folder_diameters': dict(self.folder_diameters),
            'folder_densities': dict(self.folder_densities),
            'detection_params': detection_params,
            'detected': bool(self.detection_results),
            'exclusions': dict(self._exclusion_regions_by_sample),
            'regression': getattr(self, '_last_regression', None),
            'particle_slope': getattr(self, 'particle_calibration_slope', None),
            'calibration_folder_paths': list(self.calibration_folder_paths),
            'calibration_meta': calibration_meta,
            'concentration_rows': concentration_rows,
            'ionic_method': self.calibration_method_combo.currentText(),
            'ionic_calibrated': hasattr(self, 'ionic_calibration_slope'),
            'ionic_excl_element': dict(self._ionic_cal_exclusions_element),
            'ionic_excl_sample': dict(self._ionic_cal_exclusions_sample),
            'ionic_excluded_folders': list(self.ionic_excluded_folders),
            'transport_rows': transport_rows,
        }

    def restore_project_state(self, state, project_path, index, ionic_index, progress=None):
        """Restore the window from a session stored in a project file.

        Samples and standards are read from the project; detection, the ionic
        fit and the regression are computed again, then the saved tables are
        put back.

        Args:
            state (dict): State from ``export_project_state``.
            project_path (str | None): Project file holding the signals.
            index (dict): Particle sample source -> stored entry.
            ionic_index (dict): Ionic standard source -> stored entry.
            progress (callable | None): Called with (fraction 0–1, message)
                as the restore advances.
        """
        self._restoring = True
        self._restore_progress = progress
        try:
            self._restore_project_state(state, project_path, index, ionic_index)
        finally:
            self._restoring = False
            self._restore_progress = None

    def _report_restore(self, fraction, message):
        """Report restore progress to the caller, when it asked for it.

        Args:
            fraction (float): Progress of this widget's restore, 0–1.
            message (str): Step description.
        """
        callback = getattr(self, '_restore_progress', None)
        if callback is not None:
            callback(fraction, message)

    def _restore_project_state(self, state, project_path, index, ionic_index):
        """Do the work of ``restore_project_state`` with progress windows hidden.

        Args:
            state (dict): State from ``export_project_state``.
            project_path (str | None): Project file holding the signals.
            index (dict): Particle sample source -> stored entry.
            ionic_index (dict): Ionic standard source -> stored entry.
        """
        self._report_restore(0.05, "Mass method: restoring samples and standards")
        self.attach_project_store(project_path, index, ionic_index)

        self.particle_folder_paths = list(state.get('particle_folder_paths') or [])
        self.folder_data = {}
        for folder_path in self.particle_folder_paths:
            meta = dict((state.get('folder_meta') or {}).get(folder_path) or {})
            meta['data_loaded'] = False
            self.folder_data[folder_path] = meta
        self.sample_name_to_folder = dict(state.get('sample_name_to_folder') or {})
        self.all_masses = list(state.get('all_masses') or []) or None
        self.folder_diameters = dict(state.get('folder_diameters') or {})
        self.folder_densities = dict(state.get('folder_densities') or {})
        self._exclusion_regions_by_sample = dict(state.get('exclusions') or {})
        self._ionic_cal_exclusions_element = dict(state.get('ionic_excl_element') or {})
        self._ionic_cal_exclusions_sample = dict(state.get('ionic_excl_sample') or {})
        self.ionic_excluded_folders = set(state.get('ionic_excluded_folders') or [])

        if self.particle_folder_paths:
            self.update_folder_list()
            self.enable_ui_elements()

        element = state.get('selected_element')
        has_element = bool(element) and element.get('selected_isotope') is not None

        self.calibration_folder_paths = list(state.get('calibration_folder_paths') or [])
        self.calibration_data_cache = {}
        for folder_path in self.calibration_folder_paths:
            meta = dict((state.get('calibration_meta') or {}).get(folder_path) or {})
            info = (ionic_index or {}).get(folder_path)
            entry = dict(meta)
            if has_element and info is not None and project_path:
                try:
                    signal, mass, _idx = read_te_channel(project_path, info, element['selected_isotope'])
                    dwell = float(info.get('dwell') or 0.0)
                    entry.update({
                        'masses': np.array([mass]),
                        'signals': np.asarray(signal).reshape(-1, 1),
                        'dwell_time': dwell,
                        'time_array': np.arange(len(signal)) * dwell,
                        'status': 'Loaded',
                    })
                except (ValueError, KeyError, OSError):
                    entry['status'] = 'Not in project: load the calibration folders again'
            else:
                entry['status'] = 'Not in project: load the calibration folders again'
            self.calibration_data_cache[folder_path] = entry
        if self.calibration_folder_paths:
            self.update_concentration_table()
            self.concentration_table.blockSignals(True)
            try:
                for row, saved in enumerate(state.get('concentration_rows') or []):
                    if row >= self.concentration_table.rowCount():
                        break
                    self.concentration_table.setItem(row, 1, QTableWidgetItem(str(saved.get('conc', '-1'))))
                    unit = self.concentration_table.cellWidget(row, 2)
                    if unit is not None and saved.get('unit'):
                        unit.setCurrentText(saved['unit'])
            finally:
                self.concentration_table.blockSignals(False)
        if state.get('ionic_method'):
            self.calibration_method_combo.setCurrentText(state['ionic_method'])

        if not has_element:
            return

        self._report_restore(0.2, "Mass method: loading signals")
        self.on_element_selected(dict(element))
        self.default_diameter = state.get('default_diameter', self.default_diameter)
        self.default_density = state.get('default_density', self.default_density)
        for row, saved in enumerate(state.get('detection_params') or []):
            if row < self.detection_params_table.rowCount():
                set_detection_row_params(self.detection_params_table, row, saved.get('params') or {})

        if state.get('detected'):
            self._report_restore(0.45, "Mass method: detecting particles")
            self.detect_particles_all_samples()

        if state.get('ionic_calibrated') and self.calibration_folder_paths:
            self._report_restore(0.75, "Mass method: recalculating the ionic calibration")
            self.calculate_calibration()

        self._report_restore(0.9, "Mass method: restoring results")

        regression = state.get('regression')
        if regression and state.get('particle_slope') is not None:
            self._last_regression = regression
            self.particle_calibration_slope = state['particle_slope']
            if hasattr(self, 'analysis_section'):
                self.analysis_section.expand()
            self._draw_regression()

        transport_rows = state.get('transport_rows') or []
        if transport_rows:
            self.transport_rate_table.setRowCount(len(transport_rows))
            for row, values in enumerate(transport_rows):
                for col, value in enumerate(values):
                    self.transport_rate_table.setItem(row, col, QTableWidgetItem(value))
        self._report_restore(1.0, "Mass method restored")

    def export_to_csv(self):
        """Export detection results to CSV file."""
        table = ResultsTableView()
        table.set_table(self._RESULT_HEADERS, self._result_rows(), self._RESULT_FORMATS)
        table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        export_table_to_csv(table, self)
        table.deleteLater()
    

if __name__ == '__main__':
    app = QApplication([])
    window = MassMethodWidget()
    window.showMaximized()
    app.exec()