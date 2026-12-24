import sys
import json
import numpy as np
from pathlib import Path
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                               QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
                               QFileDialog, QMessageBox, QDialog, QListView, QAbstractItemView,
                               QTreeView, QComboBox, QLabel, QSplitter, QGroupBox,
                               QMenu, QTabWidget, QToolButton, QStatusBar, QMainWindow,
                               QFrame, QRadioButton, QDoubleSpinBox, QCheckBox, QProgressDialog)
from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QKeySequence, QFont, QColor, QBrush, QAction, QShortcut
import loading.vitesse_loading
from widget.periodic_table_widget import PeriodicTableWidget, named_element_lists
from widget.frozen_column import FrozenColumns
from widget.custom_plot_widget import CalibrationPlotWidget, EnhancedPlotWidget
import os
import qtawesome as qta
import loading.tofwerk_loading

from calibration_methods.te_common import (
    elements_in_sample_name, standards_in_sample_name,
    NumericDelegate, return_button_style, return_button_icon_color, base_stylesheet,
    fit_zero, compute_figures_of_merit, run_all_fits_on_subset,
    compute_outlier_indices,
)


from tools.theme import theme
from calibration_methods import sensitivity_checks
from results.shared_plot_utils import release_window
import logging
_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.ionic_CAL")
from tools.logging_utils import log_context
from ui.busy_lock import busy_while
from ui.progress import run_in_background
from ui.native_picker import run_native_import

# ── user-action logging ──────────────────────────────────────────────────────
def _ual():
    """Return the UserActionLogger, or None if logging isn't ready."""
    try:
        from tools.logging_utils import logging_manager
        return logging_manager.get_user_action_logger()
    except (ImportError, AttributeError):
        _itk_log.exception("Handled exception in _ual")
        return None


def _r2_text(value, digits):
    """R² for display; '—' when there is none (a manual slope is not a fit)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "—"
    return f"{value:.{digits}f}" if np.isfinite(value) else "—"


def _build_ionic_status_colors(p) -> dict:
    """Row-highlight colors used to indicate calibration method status in
    the results table.  Keeps the orange/green/blue semantics across light
    and dark themes — in dark mode they're muted so they don't blind the
    user while still being distinguishable at a glance.

    Keys:
        manual    — manual override (was #ffe6cc orange)
        auto      — auto-selected / best R² (was #e8f5e8 green)
        selected  — manually selected by user (was #e6f3ff blue)
        base      — neutral background for unhighlighted cells
        text      — foreground color that reads on all three backgrounds
    """
    if p.name == "dark":
        return {
            "manual":   QColor("#5a3a2a"),
            "auto":     QColor("#2a4a2a"),
            "selected": QColor("#1f3a52"),
            "base":     QColor(p.bg_tertiary),
            "text":     QColor(p.text_primary),
        }
    return {
        "manual":   QColor("#ffe6cc"),
        "auto":     QColor("#e8f5e8"),
        "selected": QColor("#e6f3ff"),
        "base":     QColor("#f8f9fa"),
        "text":     QColor(p.text_primary),
    }


class IonicCalibrationWindow(QMainWindow):
    calibration_completed = Signal(str, dict)
    method_preference_changed = Signal(dict)
    isotopes_selection_changed = Signal(dict)
    
    def __init__(self, parent=None):
        """
        Initialize the Ionic Calibration Window.
        
        Args:
            parent: Parent widget, typically the main application window
        """
        super().__init__(parent)
        self.setWindowTitle("Ionic Calibration Analysis")
        
        self.parent_window = parent
        self.selected_isotopes = {}
        if parent and hasattr(parent, 'selected_isotopes'):
            self.selected_isotopes = parent.selected_isotopes.copy()
        
        self.folder_paths = []
        self.data = {}
        self.isotope_method_preferences = {}
        self.concentration_units = {
            'ppb': 1
        }
        self.base_unit = 'ppb'
        self.calibration_results = {}
        self.sensitivity_overrides = {}
        self.all_masses = None
        self.is_compressed_data = False 
        self.data_modified = False 
        self.periodic_table = PeriodicTableWidget()
        self.ignore_item_changed = False
        self.current_unit = 'ppb'
        self.last_selected_row = None
        self.last_selected_col = None


        self.excluded_points = {}

        self._outlier_indices_by_isotope = {}
        self._time_exclusions_element = {}
        self._time_exclusions_sample  = {}
        
        self.initUI()

        ual = _ual()
        if ual:
            ual.log_action('DIALOG_OPEN', 'Opened Ionic Calibration window',
                           {'has_parent': parent is not None,
                            'isotope_count': sum(len(v) for v in self.selected_isotopes.values())})

        if self.selected_isotopes:
            self.update_table_columns()
            self.update_element_isotope_combo()

    def initUI(self):
        """
        Initialize and configure the user interface.
        
        Sets up stylesheets, creates tab widget with three tabs (Data Management,
        Manual Sensitivity, Calibration Results), toolbar, and status bar.
        """

        self.apply_theme()
        self._theme_cleanup = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_cleanup())

        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(8, 8, 8, 4)
        main_layout.setSpacing(6)

        self._tool_icons = []
        self.return_button = QPushButton(" Back to Main")
        self.return_button.setObjectName("returnButton")
        self.return_button.setToolTip("Hide this window and return to the main window")
        def _back_to_main():
            ual = _ual()
            if ual:
                ual.log_action('CLICK', 'Ionic Calibration — Back to Main')
            self.hide()
        self.return_button.clicked.connect(_back_to_main)

        main_layout.addWidget(self.setup_toolbar())

        self.tab_widget = QTabWidget()
        self.tab_widget.setTabPosition(QTabWidget.TabPosition.North)
        self.tab_widget.setTabShape(QTabWidget.TabShape.Rounded)
        self.tab_widget.setDocumentMode(True)
        
        self.data_tab = QWidget()
        self.sensitivity_tab = QWidget()  
        self.calibration_tab = QWidget()
        
        self.setup_data_tab()
        self.setup_sensitivity_tab()
        self.setup_calibration_tab()
        
        self.tab_widget.addTab(self.data_tab, "Data Management")
        self.tab_widget.addTab(self.sensitivity_tab, "Manual Sensitivity")
        self.tab_widget.addTab(self.calibration_tab, "Calibration Results")
        
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage("Ready")
        
        main_layout.addWidget(self.tab_widget)
        self.tab_widget.currentChanged.connect(self._log_tab_switch)

        self.resize(1280, 900)

        self._refresh_tool_icons()
        self._refresh_return_button()
        self.create_shortcuts()

    def apply_theme(self, *_):
        """Re-apply the shared calibration stylesheet from the current palette.

        Called on init and whenever the user toggles light/dark; also
        recolours the toolbar icons and repaints the results-table status
        cells.
        """
        p = theme.palette
        self.setStyleSheet(base_stylesheet(p))
        self._status_colors = _build_ionic_status_colors(p)
        self._refresh_tool_icons()
        self._refresh_plot_label_colors()
        self._refresh_results_table_colors()
        self._refresh_return_button()
        self._refresh_remove_button()

    def _refresh_tool_icons(self):
        """Recolour the toolbar icons for the current theme."""
        p = theme.palette
        for widget, name, inverse in getattr(self, "_tool_icons", []):
            try:
                widget.setIcon(qta.icon(name, color=p.text_inverse if inverse else p.text_secondary))
            except RuntimeError:
                pass

    def _refresh_return_button(self):
        """Apply the theme's 'Back to Main' style and icon colour, if the
        button exists yet.
        """
        btn = getattr(self, "return_button", None)
        if btn is None:
            return
        p = theme.palette
        btn.setStyleSheet(return_button_style(p))
        btn.setIcon(qta.icon('fa6s.house', color=return_button_icon_color(p)))

    def _refresh_remove_button(self):
        """Apply the theme's danger colours to the Remove Selected Samples button."""
        btn = getattr(self, "remove_samples_btn", None)
        if btn is None:
            return
        p = theme.palette
        btn.setStyleSheet(
            f"QPushButton {{ color: {p.danger}; background: {p.danger_bg}; "
            f"border: 1px solid {p.danger_border}; border-radius: 6px; "
            f"padding: 4px 10px; font-weight: 600; }}"
            f"QPushButton:disabled {{ color: {p.text_secondary}; "
            f"background: transparent; border-color: {p.text_secondary}; }}"
        )
        btn.setIcon(qta.icon('fa6s.trash-can', color=p.danger))

    def _refresh_plot_label_colors(self):
        """Swap the pyqtgraph axis label color to the current theme's
        plot_fg.  No-op if the plot widget hasn't been created yet.
        """
        widget = getattr(self, "count_vs_time_widget", None)
        if widget is None:
            return
        try:
            fg = theme.palette.plot_fg
            for axis in ("bottom", "left"):
                try:
                    label = widget.getAxis(axis).label.toPlainText()
                except Exception:
                    _itk_log.exception("Handled exception in _refresh_plot_label_colors")
                    label = ""
                widget.setLabel(axis, label, color=fg)
        except Exception:
            _itk_log.exception("Handled exception in _refresh_plot_label_colors")

    def _refresh_results_table_colors(self):
        """When the theme changes, any existing background QBrush() values
        on results-table items are stale.  Re-run update_results_table() to
        re-paint them with the new palette, if the data is available.
        """
        if not hasattr(self, "results_table"):
            return

        try:
            if getattr(self, "calibration_results", None):
                self.update_results_table()
        except Exception:
            _itk_log.exception("Handled exception in _refresh_results_table_colors")

    def _tool(self, action, icon):
        """A flat toolbar button driven by *action*, with a themed icon."""
        button = QToolButton()
        button.setDefaultAction(action)
        button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        button.setAutoRaise(True)
        self._tool_icons.append((button, icon, False))
        return button

    @staticmethod
    def _separator():
        line = QFrame()
        line.setObjectName("fbSep")
        line.setFrameShape(QFrame.Shape.VLine)
        return line

    def setup_toolbar(self):
        """
        Build the toolbar card at the top of the window.

        Holds the way back to the main window, the session and data actions,
        element selection and the concentration unit, and ends with the
        window's one accent button, Calculate. Returns the card widget.
        """
        load_action = QAction("Load Folders", self)
        load_action.setToolTip("Load calibration data folders (Ctrl+O)")
        load_action.setStatusTip("Load data folders")
        load_action.triggered.connect(self.load_folders)

        save_action = QAction("Save", self)
        save_action.setToolTip("Save the session (Ctrl+S)")
        save_action.setStatusTip("Save current session")
        save_action.triggered.connect(self.save_session)

        load_session_action = QAction("Open", self)
        load_session_action.setToolTip("Open a saved session (Ctrl+L)")
        load_session_action.setStatusTip("Load saved session")
        load_session_action.triggered.connect(self.load_session)

        calculate_action = QAction("Calculate", self)
        calculate_action.setToolTip("Fit every isotope (F5)")
        calculate_action.setStatusTip("Calculate calibration")
        calculate_action.triggered.connect(self.calculate_calibration)

        element_select_action = QAction("Elements", self)
        element_select_action.setToolTip("Choose elements and isotopes from the periodic table (Ctrl+E)")
        element_select_action.setStatusTip("Select elements and isotopes")
        element_select_action.triggered.connect(self.show_periodic_table)

        card = QFrame()
        card.setObjectName("fbToolbar")
        bar = QHBoxLayout(card)
        bar.setContentsMargins(6, 4, 6, 4)
        bar.setSpacing(2)

        bar.addWidget(self.return_button)
        bar.addWidget(self._separator())
        title = QLabel("Ionic Calibration")
        title.setObjectName("appTitle")
        bar.addWidget(title)
        bar.addWidget(self._separator())
        bar.addWidget(self._tool(load_action, 'fa6s.folder-open'))
        bar.addWidget(self._tool(element_select_action, 'fa6s.table-cells'))
        bar.addWidget(self._separator())
        bar.addWidget(self._tool(load_session_action, 'fa6s.file-import'))
        bar.addWidget(self._tool(save_action, 'fa6s.floppy-disk'))
        bar.addWidget(self._separator())
        self.checks_action = QAction("Checks", self)
        self.checks_action.setToolTip("Calibration checks: uncertainty, linearity, abundance, drift, blank, history")
        self.checks_action.triggered.connect(self.show_checks)
        bar.addWidget(self._tool(self.checks_action, 'fa6s.stethoscope'))
        self.drift_action = QAction("Drift correction", self)
        self.drift_action.setCheckable(True)
        self.drift_action.setToolTip(
            "Correct the standards for drift using a standard measured more than once\n"
            "(interpolated between its repeats, in the order of the data table)")
        self.drift_action.toggled.connect(self._on_drift_toggled)
        bar.addWidget(self._tool(self.drift_action, 'fa6s.wave-square'))
        bar.addWidget(self._separator())
        bar.addSpacing(6)
        bar.addWidget(QLabel("Unit"))
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(['ppb'])
        self.unit_combo.currentTextChanged.connect(self.update_concentration_unit)
        bar.addWidget(self.unit_combo)
        bar.addStretch()

        self.calculate_button = QPushButton(" Calculate")
        self.calculate_button.setObjectName("fbPrimary")
        self.calculate_button.setToolTip(calculate_action.toolTip())
        self.calculate_button.clicked.connect(calculate_action.trigger)
        calculate_action.enabledChanged.connect(self.calculate_button.setEnabled)
        self._tool_icons.append((self.calculate_button, 'fa6s.calculator', True))
        bar.addWidget(self.calculate_button)

        self.save_action = save_action
        self.calculate_action = calculate_action
        return card

    def setup_data_tab(self):
        """
        Set up the Data Management tab.
        
        Creates table for calibration samples, controls for auto-fill and batch operations,
        and count vs time plot widget with sample selection controls.
        """
        layout = QVBoxLayout(self.data_tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        help_label = QLabel(
            "Load folders containing calibration data, then set concentration values for each sample. "
            "Select elements from the periodic table to add columns. Use right-click for additional options."
        )
        help_label.setWordWrap(True)
        help_label.setObjectName("helpInfo")
        layout.addWidget(help_label)
        
        splitter = QSplitter(Qt.Orientation.Vertical)
        
        data_table_group = QGroupBox("Calibration Samples")
        data_table_layout = QVBoxLayout(data_table_group)
        data_table_layout.setContentsMargins(10, 15, 10, 10)
        
        self.table = QTableWidget()
        self.table.setColumnCount(1)
        self.table.setHorizontalHeaderLabels(["Sample"])
        
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setDefaultSectionSize(50)    
        self.table.setColumnWidth(0, 200)
        
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)
        self.table.keyPressEvent = self.table_key_press_event
        
        numeric_delegate = NumericDelegate(self.table)
        self.table.setItemDelegateForColumn(0, numeric_delegate)
        
        self.table.itemChanged.connect(self.on_data_changed)
        self.table.cellClicked.connect(self.on_table_cell_clicked)
        self.frozen_sample_column = FrozenColumns(self.table, 1)
        
        table_frame = QFrame()
        table_frame.setFrameShape(QFrame.Shape.StyledPanel)
        table_frame.setObjectName("tableFrame")
        table_frame_layout = QVBoxLayout(table_frame)
        table_frame_layout.setContentsMargins(1, 1, 1, 1)
        table_frame_layout.addWidget(self.table)
        data_table_layout.addWidget(table_frame)
        
        table_buttons_layout = QHBoxLayout()
        
        fill_minus_one_btn = QPushButton("Fill Selected with -1")
        fill_minus_one_btn.clicked.connect(self.set_selected_cells_to_minus_one)
        fill_minus_one_btn.setToolTip("Fill selected cells with -1 (exclude from calibration)")
        
        auto_fill_btn = QPushButton("Auto-Fill Concentrations")
        auto_fill_btn.clicked.connect(self.auto_fill_concentrations)
        auto_fill_btn.setToolTip("Attempt to auto-detect concentrations from sample names")
        
        self.remove_samples_btn = QPushButton(" Remove Selected Samples")
        self.remove_samples_btn.clicked.connect(self.remove_selected_samples)
        self.remove_samples_btn.setToolTip(
            "Remove every sample that has a selected cell: its data, its "
            "concentrations and its points in the fits")

        table_buttons_layout.addWidget(fill_minus_one_btn)
        table_buttons_layout.addWidget(auto_fill_btn)
        table_buttons_layout.addStretch()
        table_buttons_layout.addWidget(self.remove_samples_btn)
        data_table_layout.addLayout(table_buttons_layout)
        self._refresh_remove_button()
        
        splitter.addWidget(data_table_group)
        
        count_time_group = QGroupBox("Count vs Time")
        count_time_layout = QVBoxLayout(count_time_group)
        count_time_layout.setContentsMargins(10, 15, 10, 10)
        
        plot_controls = QHBoxLayout()
        self.sample_combo = QComboBox()
        self.sample_combo.currentIndexChanged.connect(self.update_time_plot)
    
        self.plot_isotope_combo = QComboBox()
        self.plot_isotope_combo.currentIndexChanged.connect(self.update_time_plot)
        
        self.normalize_check = QComboBox()
        self.normalize_check.addItems(["Raw Counts", "Normalized (CPS)"])
        self.normalize_check.currentIndexChanged.connect(self.update_time_plot)
        plot_controls.addWidget(self.normalize_check)
        
        plot_controls.addStretch()
        count_time_layout.addLayout(plot_controls)
        
        self.count_vs_time_widget = EnhancedPlotWidget()
        self.count_vs_time_widget.setMinimumHeight(250)
        self.count_vs_time_widget.exclusionRegionsChanged.connect(
            self._on_time_exclusion_changed)
        count_time_layout.addWidget(self.count_vs_time_widget)
        
        splitter.addWidget(count_time_group)
        
        layout.addWidget(splitter)
        
        splitter.setSizes([400, 300])

    def setup_sensitivity_tab(self):
        """
        Set up the Manual Sensitivity tab.
        
        Creates global controls for applying manual slopes, sensitivity table for
        per-element configuration, and export functionality for sensitivity settings.
        """
        layout = QVBoxLayout(self.sensitivity_tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        help_label = QLabel(
            "Tick Override to replace the fitted slope of an isotope by a manual one. "
            "It starts from the Simple-linear fit and can be edited in its row; "
            "LOD and LOQ follow the slope. Untick to return to the best fit."
        )
        help_label.setWordWrap(True)
        help_label.setObjectName("helpWarning")
        layout.addWidget(help_label)
        
        global_controls_group = QGroupBox("Global Controls")
        global_controls_layout = QVBoxLayout(global_controls_group)
        global_controls_layout.setContentsMargins(10, 15, 10, 10)
        
        global_slope_controls = QHBoxLayout()
        
        global_slope_controls.addWidget(QLabel("Global Manual Slope:"))
        self.global_manual_slope_input = QDoubleSpinBox()
        self.global_manual_slope_input.setRange(0.01, 1e15)
        self.global_manual_slope_input.setDecimals(2)
        self.global_manual_slope_input.setValue(10.0)
        self.global_manual_slope_input.setSuffix(" cps/ppb")
        global_slope_controls.addWidget(self.global_manual_slope_input)
        
        apply_all_btn = QPushButton("Override All")
        apply_all_btn.clicked.connect(self.apply_global_slope_to_all)
        apply_all_btn.setToolTip("Override every isotope with this slope")
        global_slope_controls.addWidget(apply_all_btn)
        
        apply_checked_btn = QPushButton("Apply to Overridden")
        apply_checked_btn.clicked.connect(self.apply_global_slope_to_checked)
        apply_checked_btn.setToolTip("Give this slope to the isotopes whose Override is ticked")
        global_slope_controls.addWidget(apply_checked_btn)
        
        global_slope_controls.addStretch()
        global_controls_layout.addLayout(global_slope_controls)
        
        layout.addWidget(global_controls_group)
        
        sensitivity_table_group = QGroupBox("Element Sensitivity Settings")
        sensitivity_table_layout = QVBoxLayout(sensitivity_table_group)
        sensitivity_table_layout.setContentsMargins(10, 15, 10, 10)
        
        self.sensitivity_table = QTableWidget()
        self.sensitivity_table.setColumnCount(4)
        self.sensitivity_table.setHorizontalHeaderLabels([
            "Isotope", "Override", "Manual Slope (cps/ppb)", "Density (g/cm³)"
        ])
        self.sensitivity_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.sensitivity_table.setAlternatingRowColors(True)
        self.sensitivity_table.setMinimumHeight(300)
        
        sensitivity_table_layout.addWidget(self.sensitivity_table)
        
        export_controls = QHBoxLayout()
        export_sensitivity_btn = QPushButton("Export Sensitivity Settings")
        export_sensitivity_btn.clicked.connect(self.export_sensitivity_results)
        export_controls.addStretch()
        export_controls.addWidget(export_sensitivity_btn)
        sensitivity_table_layout.addLayout(export_controls)
        
        layout.addWidget(sensitivity_table_group)

    def setup_calibration_tab(self):
        """
        Set up the Calibration Results tab.
        
        Creates calibration plot widget, method selection controls, results table
        with filtering options, and export functionality.
        """
        layout = QVBoxLayout(self.calibration_tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        splitter = QSplitter(Qt.Orientation.Vertical)
        
        calibration_group = QGroupBox("Calibration Plot")
        calibration_layout = QVBoxLayout(calibration_group)
        calibration_layout.setContentsMargins(10, 15, 10, 10)
        
        # ── Single unified control bar ──────────────────────────────────
        calib_controls = QHBoxLayout()
        calib_controls.setSpacing(6)

        calib_controls.addWidget(QLabel("Isotope"))

        self.prev_isotope_btn = QToolButton()
        self.prev_isotope_btn.setAutoRaise(True)
        self._tool_icons.append((self.prev_isotope_btn, 'fa6s.chevron-left', False))
        self.prev_isotope_btn.setToolTip("Previous isotope")
        self.prev_isotope_btn.clicked.connect(self._go_prev_isotope)
        calib_controls.addWidget(self.prev_isotope_btn)

        self.element_isotope_combo = QComboBox()
        self.element_isotope_combo.setMinimumWidth(90)
        self.element_isotope_combo.setMaximumWidth(120)
        self.element_isotope_combo.currentTextChanged.connect(self.display_selected_calibration)
        calib_controls.addWidget(self.element_isotope_combo)

        self.next_isotope_btn = QToolButton()
        self.next_isotope_btn.setAutoRaise(True)
        self._tool_icons.append((self.next_isotope_btn, 'fa6s.chevron-right', False))
        self.next_isotope_btn.setToolTip("Next isotope")
        self.next_isotope_btn.clicked.connect(self._go_next_isotope)
        calib_controls.addWidget(self.next_isotope_btn)

        calib_controls.addWidget(self._separator())

        calib_controls.addWidget(QLabel("Method"))
        self.calibration_method_combo = QComboBox()
        self.calibration_method_combo.addItems(['Force through zero', 'Simple linear', 'Weighted', 'Manual'])
        self.calibration_method_combo.setMinimumWidth(130)
        self.calibration_method_combo.currentTextChanged.connect(self.update_calibration_display)
        calib_controls.addWidget(self.calibration_method_combo)

        self.manual_slope_label = QLabel("Slope")
        calib_controls.addWidget(self.manual_slope_label)

        self.manual_slope_input = QDoubleSpinBox()
        self.manual_slope_input.setRange(1e-4, 1e15)
        self.manual_slope_input.setDecimals(4)
        self.manual_slope_input.setValue(10.0)
        self.manual_slope_input.setSuffix(" cps/ppb")
        self.manual_slope_input.setGroupSeparatorShown(True)
        self.manual_slope_input.setMinimumWidth(160)
        self.manual_slope_input.setToolTip(
            "Manual calibration slope for the current isotope.\n"
            "Changes are applied live.")
        self.manual_slope_input.editingFinished.connect(self.on_manual_slope_changed)
        calib_controls.addWidget(self.manual_slope_input)

        self.manual_match_btn = QPushButton("Match fit")
        self.manual_match_btn.setMaximumWidth(80)
        self.manual_match_btn.setToolTip("Copy the Simple linear slope into the manual input.")
        self.manual_match_btn.clicked.connect(self.on_manual_match_fit)
        calib_controls.addWidget(self.manual_match_btn)

        self._set_manual_slope_controls_visible(False)

        calib_controls.addWidget(self._separator())

        calib_controls.addWidget(QLabel("Apply to all"))
        self.global_method_combo = QComboBox()
        self.global_method_combo.addItems([
            'Auto (Best R²)',
            'Force through zero',
            'Simple linear',
            'Weighted',
            'Manual'
        ])
        self.global_method_combo.setMinimumWidth(120)
        self.global_method_combo.setToolTip("Set calibration method for all isotopes at once")
        calib_controls.addWidget(self.global_method_combo)

        apply_global_btn = QPushButton("Apply")
        apply_global_btn.setMaximumWidth(70)
        apply_global_btn.clicked.connect(self.apply_global_method)
        apply_global_btn.setToolTip("Apply selected method to all isotopes")
        calib_controls.addWidget(apply_global_btn)

        calib_controls.addWidget(self._separator())

        self.include_all_btn = QPushButton("Include all")
        self.include_all_btn.setToolTip("Clear all exclusions for the current isotope.")
        self.include_all_btn.clicked.connect(self.reset_current_isotope_exclusions)
        calib_controls.addWidget(self.include_all_btn)

        self.exclusion_status_label = QLabel("")
        self.exclusion_status_label.setObjectName("fbHint")
        calib_controls.addWidget(self.exclusion_status_label)

        calib_controls.addStretch()
        calibration_layout.addLayout(calib_controls)

        self.calibration_widget = CalibrationPlotWidget()
        self.calibration_widget.setMinimumHeight(280)

        self.calibration_widget.point_exclusion_toggled.connect(
            self.on_calibration_point_exclusion_toggled)
        calibration_layout.addWidget(self.calibration_widget)
        
        splitter.addWidget(calibration_group)
        
        results_group = QGroupBox("Calibration Results")
        results_layout = QVBoxLayout(results_group)
        results_layout.setContentsMargins(10, 15, 10, 10)
        
        filter_controls = QHBoxLayout()
        filter_controls.addWidget(QLabel("Filter Results:"))
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(['All Results', 'Show Best Method Only'])
        self.filter_combo.currentIndexChanged.connect(self.filter_results_table)
        filter_controls.addWidget(self.filter_combo)
        
        export_btn = QPushButton("Export Results")
        export_btn.clicked.connect(self.export_results)
        filter_controls.addStretch()
        filter_controls.addWidget(export_btn)
        
        results_layout.addLayout(filter_controls)
        
        self.results_table = QTableWidget()
        self.results_table.setColumnCount(9)
        self.results_table.setHorizontalHeaderLabels([
            "Isotope", "Method", "Slope (cps/conc)", "Intercept (cps)", "BEC", "R-squared", 
            "Density (g/cm³)", "LOD", "LOQ"
        ])
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setMinimumHeight(200)
        
        self.results_table.setSortingEnabled(True)
        self.results_table.horizontalHeader().setSectionsClickable(True)
        
        results_layout.addWidget(self.results_table)
        
        splitter.addWidget(results_group)
        
        layout.addWidget(splitter)
        
        splitter.setSizes([500, 300])
        
    def _log_tab_switch(self, index):
        """Log which tab the user switches to."""
        tab_names = ["Data Management", "Manual Sensitivity", "Calibration Results"]
        name = tab_names[index] if index < len(tab_names) else str(index)
        ual = _ual()
        if ual:
            ual.log_action('CLICK', f'Ionic Calibration tab: {name}',
                           {'tab': name, 'index': index})

    def create_shortcuts(self):
        """
        Create keyboard shortcuts for common actions.
        
        Sets up shortcuts for loading (Ctrl+O), saving (Ctrl+S), session loading (Ctrl+L),
        calculation (F5), element selection (Ctrl+E), and tab navigation (Ctrl+Tab).
        """
        load_shortcut = QShortcut(QKeySequence("Ctrl+O"), self)
        load_shortcut.activated.connect(self.load_folders)
        
        save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        save_shortcut.activated.connect(self.save_session)
        
        load_session_shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        load_session_shortcut.activated.connect(self.load_session)
        
        calc_shortcut = QShortcut(QKeySequence("F5"), self)
        calc_shortcut.activated.connect(self.calculate_calibration)
        
        elements_shortcut = QShortcut(QKeySequence("Ctrl+E"), self)
        elements_shortcut.activated.connect(self.show_periodic_table)
        
        next_tab_shortcut = QShortcut(QKeySequence("Ctrl+Tab"), self)
        next_tab_shortcut.activated.connect(self.next_tab)
        
        prev_tab_shortcut = QShortcut(QKeySequence("Ctrl+Shift+Tab"), self)
        prev_tab_shortcut.activated.connect(self.prev_tab)

        prev_iso_shortcut = QShortcut(QKeySequence("Ctrl+Left"), self)
        prev_iso_shortcut.activated.connect(self.prev_isotope)

        next_iso_shortcut = QShortcut(QKeySequence("Ctrl+Right"), self)
        next_iso_shortcut.activated.connect(self.next_isotope)

        left_arrow_shortcut = QShortcut(QKeySequence("Left"), self)
        left_arrow_shortcut.activated.connect(self.prev_isotope)

        right_arrow_shortcut = QShortcut(QKeySequence("Right"), self)
        right_arrow_shortcut.activated.connect(self.next_isotope)
    
    def next_tab(self):
        """Switch to the next tab in the tab widget."""
        current = self.tab_widget.currentIndex()
        self.tab_widget.setCurrentIndex((current + 1) % self.tab_widget.count())
        
    def prev_tab(self):
        """Switch to the previous tab in the tab widget."""
        current = self.tab_widget.currentIndex()
        self.tab_widget.setCurrentIndex((current - 1) % self.tab_widget.count())

    MIN_MANUAL_SLOPE = 1e-6

    def _density_for(self, element, data=None):
        """Density of *element* from the periodic table, else the record's."""
        element_data = None
        if self.periodic_table:
            element_data = next(
                (e for e in self.periodic_table.get_elements() if e['symbol'] == element), None)
        if element_data:
            return element_data['density']
        return (data or {}).get('density', 'N/A')

    def _seed_slope(self, isotope_key):
        """Starting slope for a new manual value: the Simple-linear fit when
        there is one, else the global manual slope.
        """
        data = self.calibration_results.get(isotope_key, {})
        slope = float(data.get('simple', {}).get('slope', 0.0) or 0.0)
        if slope > 0:
            return slope
        return max(self.global_manual_slope_input.value(), self.MIN_MANUAL_SLOPE)

    def _manual_record(self, isotope_key, slope):
        """
        Build the calibration record for a manual slope.

        The line goes through the origin, so the intercept and BEC are 0.
        LOD and LOQ are derived from the noise of the lowest included
        standard, exactly as for the fitted methods. R² is NaN: a slope typed
        by hand is not a fit, and reporting 1.0 would present it as a perfect
        one. Without calibration data yet, LOD and LOQ are NaN as well.

        Args:
            isotope_key: Isotope identifier ("Element-mass.xxxx").
            slope: Manual sensitivity in cps per concentration unit (> 0).

        Returns:
            dict with slope, intercept, r_squared, y_fit, density, lod, loq, bec.
        """
        element = isotope_key.split('-')[0]
        data = self.calibration_results.get(isotope_key, {})
        x = np.asarray(data.get('x', []), dtype=float)
        y_std = np.asarray(data.get('y_std', []), dtype=float)
        folders = data.get('folders', [])

        if len(x) and len(y_std) == len(x):
            excluded = self.excluded_points.get(isotope_key, set())
            included = [i for i, f in enumerate(folders) if f not in excluded] if folders else list(range(len(x)))
            if not included:
                included = list(range(len(x)))
            inc_x = x[included]
            sigma_blank = float(y_std[included][int(np.argmin(inc_x))])
            fom = compute_figures_of_merit(slope, 0.0, sigma_blank)
        else:
            fom = {'lod': float('nan'), 'loq': float('nan'), 'bec': 0.0}

        return {
            'slope': float(slope),
            'intercept': 0.0,
            'r_squared': float('nan'),
            'y_fit': (slope * x).tolist() if len(x) else [],
            'density': self._density_for(element, data),
            **fom,
        }

    def apply_manual_slope(self, isotope_key, slope, refresh=True):
        """
        Make *slope* the manual calibration of one isotope.

        This is the single path every manual slope goes through, whether it
        comes from the Manual Sensitivity tab, the inline slope box on the
        Calibration Results tab, "Apply to all → Manual" or a reloaded
        session, so the stored line, LOD, LOQ and BEC always belong to the
        slope shown.

        Args:
            isotope_key: Isotope identifier ("Element-mass.xxxx").
            slope: Sensitivity in cps per concentration unit; must be > 0.
            refresh: Redraw the tables and the plot afterwards.

        Returns:
            True when applied, False when the slope was rejected.
        """
        if not np.isfinite(slope) or slope <= 0:
            self.statusBar.showMessage("Manual slope must be positive.", 3000)
            return False
        record = self._manual_record(isotope_key, slope)
        self.sensitivity_overrides[isotope_key] = record.copy()
        if isotope_key in self.calibration_results:
            self.calibration_results[isotope_key]['manual'] = record
        self.isotope_method_preferences[isotope_key] = 'Manual'
        self.data_modified = True
        if hasattr(self, 'save_action'):
            self.save_action.setEnabled(True)
        if refresh:
            self._refresh_after_manual_change(isotope_key)
        return True

    def clear_manual_slope(self, isotope_key, refresh=True):
        """Remove the manual calibration of one isotope and fall back to the
        best fitted method.
        """
        self.sensitivity_overrides.pop(isotope_key, None)
        data = self.calibration_results.get(isotope_key)
        if data is not None:
            data.pop('manual', None)
            if self.isotope_method_preferences.get(isotope_key) == 'Manual':
                self.isotope_method_preferences[isotope_key] = self._best_fit_display(data)
        elif self.isotope_method_preferences.get(isotope_key) == 'Manual':
            self.isotope_method_preferences.pop(isotope_key, None)
        self.data_modified = True
        if refresh:
            self._refresh_after_manual_change(isotope_key)

    @staticmethod
    def _best_fit_display(data):
        """Display name of the fitted method with the highest R²."""
        r_squared_values = {
            'zero': data.get('zero', {}).get('r_squared', 0),
            'simple': data.get('simple', {}).get('r_squared', 0),
            'weighted': data.get('weighted', {}).get('r_squared', 0),
        }
        best = max(r_squared_values, key=r_squared_values.get)
        return {'zero': 'Force through zero', 'simple': 'Simple linear', 'weighted': 'Weighted'}[best]

    def _refresh_after_manual_change(self, isotope_key):
        """Bring the sensitivity row, results table and plot up to date."""
        self._sync_sensitivity_row(isotope_key)
        if self.calibration_results:
            self.update_results_table()
            if self.element_isotope_combo.currentText():
                self.display_selected_calibration(self.element_isotope_combo.currentText())
            self.method_preference_changed.emit(self.isotope_method_preferences)

    def _sensitivity_row(self, isotope_key):
        """Row of *isotope_key* in the sensitivity table, or -1."""
        for row in range(self.sensitivity_table.rowCount()):
            item = self.sensitivity_table.item(row, 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == isotope_key:
                return row
        return -1

    def _sync_sensitivity_row(self, isotope_key):
        """Show the stored override state and slope in the isotope's row."""
        row = self._sensitivity_row(isotope_key)
        if row < 0:
            return
        checkbox = self.sensitivity_table.cellWidget(row, 1)
        spinbox = self.sensitivity_table.cellWidget(row, 2)
        override = self.sensitivity_overrides.get(isotope_key)
        if checkbox is not None:
            checkbox.blockSignals(True)
            checkbox.setChecked(override is not None)
            checkbox.blockSignals(False)
        if spinbox is not None:
            spinbox.blockSignals(True)
            spinbox.setValue(override['slope'] if override else self._seed_slope(isotope_key))
            spinbox.setEnabled(override is not None)
            spinbox.blockSignals(False)

    def update_sensitivity_table(self):
        """
        Rebuild the sensitivity table, one row per selected isotope.

        Each row has an Override checkbox and the manual slope. A row without
        an override shows the slope it would start from (the Simple-linear
        fit, when calculated), greyed out until Override is ticked.
        """
        self.sensitivity_table.setRowCount(0)

        if not self.selected_isotopes:
            return

        unit = self.unit_combo.currentText() if hasattr(self, 'unit_combo') else 'ppb'
        self.sensitivity_table.setHorizontalHeaderLabels([
            "Isotope", "Override", f"Manual Slope (cps/{unit})", "Density (g/cm³)"
        ])

        isotope_items = []
        for element, isotopes in self.selected_isotopes.items():
            for isotope in isotopes:
                element_key = f"{element}-{isotope:.4f}"
                label = self.get_isotope_label(element, isotope)
                isotope_items.append((label, element_key, isotope, element))

        isotope_items.sort(key=lambda x: x[2])

        for label, element_key, isotope, element in isotope_items:
            row = self.sensitivity_table.rowCount()
            self.sensitivity_table.insertRow(row)

            element_item = QTableWidgetItem(label)
            element_item.setData(Qt.ItemDataRole.UserRole, element_key)
            element_item.setFlags(element_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.sensitivity_table.setItem(row, 0, element_item)

            override = self.sensitivity_overrides.get(element_key)

            override_checkbox = QCheckBox()
            override_checkbox.setChecked(override is not None)
            override_checkbox.setToolTip("Use the manual slope for this isotope instead of a fitted one")
            override_checkbox.toggled.connect(
                lambda checked, ek=element_key: self.on_override_changed(ek, checked))
            self.sensitivity_table.setCellWidget(row, 1, override_checkbox)

            slope_spinbox = QDoubleSpinBox()
            slope_spinbox.setRange(self.MIN_MANUAL_SLOPE, 1e15)
            slope_spinbox.setDecimals(6)
            slope_spinbox.setGroupSeparatorShown(True)
            slope_spinbox.setKeyboardTracking(False)
            slope_spinbox.setValue(override['slope'] if override else self._seed_slope(element_key))
            slope_spinbox.setSuffix(f" cps/{unit}")
            slope_spinbox.setEnabled(override is not None)
            slope_spinbox.valueChanged.connect(lambda value, ek=element_key: self.on_slope_changed(ek, value))
            self.sensitivity_table.setCellWidget(row, 2, slope_spinbox)

            density = self._density_for(element)
            density_value = f"{density:.4f}" if isinstance(density, (int, float)) else str(density)
            density_item = QTableWidgetItem(density_value)
            density_item.setFlags(density_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.sensitivity_table.setItem(row, 3, density_item)

    def on_override_changed(self, element_key, checked):
        """
        Turn the manual slope of one isotope on or off.

        Ticking Override starts the manual slope at the isotope's
        Simple-linear fit (the global manual slope before any calculation);
        unticking returns the isotope to the best fitted method.

        Args:
            element_key: Isotope identifier ("Element-mass.xxxx").
            checked: New state of the Override checkbox.
        """
        if isinstance(checked, int) and not isinstance(checked, bool):
            checked = Qt.CheckState(checked) == Qt.CheckState.Checked
        if checked:
            if element_key in self.sensitivity_overrides:
                slope = float(self.sensitivity_overrides[element_key]['slope'])
            else:
                slope = self._seed_slope(element_key)
            if not self.apply_manual_slope(element_key, slope):
                self._sync_sensitivity_row(element_key)
        else:
            self.clear_manual_slope(element_key)

        _state_str = 'enabled' if checked else 'disabled'
        ual = _ual()
        if ual:
            ual.log_action('PARAMETER_CHANGE',
                           f'Manual override {_state_str}: {element_key}',
                           {'element': element_key, 'override': _state_str})

    def on_slope_changed(self, element_key, value):
        """
        Apply an edited manual slope from the sensitivity table.

        Args:
            element_key: Isotope identifier.
            value: New slope in cps per concentration unit.
        """
        if element_key in self.sensitivity_overrides:
            self.apply_manual_slope(element_key, value)

    def _set_global_slope(self, keys):
        """Give every isotope in *keys* the global manual slope."""
        global_slope = self.global_manual_slope_input.value()
        for key in keys:
            self.apply_manual_slope(key, global_slope, refresh=False)
            self._sync_sensitivity_row(key)
        if self.calibration_results:
            self.update_results_table()
            if self.element_isotope_combo.currentText():
                self.display_selected_calibration(self.element_isotope_combo.currentText())
            self.method_preference_changed.emit(self.isotope_method_preferences)
        return global_slope

    def _all_isotope_keys(self):
        return [f"{element}-{isotope:.4f}"
                for element, isotopes in self.selected_isotopes.items() for isotope in isotopes]

    def apply_global_slope_to_all(self):
        """Override every isotope with the global manual slope."""
        keys = self._all_isotope_keys()
        slope = self._set_global_slope(keys)
        self.statusBar.showMessage(f"Manual slope {slope:.4g} applied to {len(keys)} isotopes", 3000)

    def apply_global_slope_to_checked(self):
        """Give the global manual slope to the isotopes already overridden."""
        keys = [k for k in self._all_isotope_keys() if k in self.sensitivity_overrides]
        slope = self._set_global_slope(keys)
        self.statusBar.showMessage(f"Manual slope {slope:.4g} applied to {len(keys)} overridden isotopes", 3000)

    def update_calibration_with_overrides(self):
        """
        Rebuild the manual records against the current calibration data.

        Called after every (re)calculation: each override keeps its slope,
        and its line, LOD, LOQ and BEC are recomputed from the new standards.
        """
        if not self.calibration_results:
            return

        for element_key, override_data in list(self.sensitivity_overrides.items()):
            if element_key in self.calibration_results:
                self.apply_manual_slope(element_key, float(override_data['slope']), refresh=False)

        for element_key, data in self.calibration_results.items():
            if element_key not in self.sensitivity_overrides and 'manual' in data:
                self.clear_manual_slope(element_key, refresh=False)

        for element_key in self._all_isotope_keys():
            self._sync_sensitivity_row(element_key)

        self.update_results_table()
        if self.element_isotope_combo.currentText():
            self.display_selected_calibration(self.element_isotope_combo.currentText())

    def extract_concentration_from_sample_name(self, sample_name):
        """
        Extract concentration value from sample name using flexible pattern matching.
        
        Args:
            sample_name: Sample name string to parse
            
        Returns:
            Concentration value as string in current unit, or "-1" if not found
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
            (r'(\d+(?:\.\d+)?)\s*μg\s*l[-/]1', 'ppb'),
            (r'(\d+(?:\.\d+)?)\s*ug\s*l[-/]1', 'ppb'),
            (r'(\d+(?:\.\d+)?)\s*ppm', 'ppm'),
            (r'(\d+(?:\.\d+)?)\s*mg/l', 'ppm'), 
            (r'(\d+(?:\.\d+)?)\s*mg\s*l[-/]1', 'ppm'),
            (r'(\d+(?:\.\d+)?)\s*ppt', 'ppt'),
            (r'(\d+(?:\.\d+)?)\s*ng/l', 'ppt'),  
            (r'(\d+(?:\.\d+)?)\s*ng\s*l[-/]1', 'ppt'),
            (r'(\d+(?:\.\d+)?)\s*$', self.unit_combo.currentText()),  
            (r'^(\d+(?:\.\d+)?)(?:\D|$)', self.unit_combo.currentText()),  
        ]
        
        for pattern, unit in concentration_patterns:
            matches = re.findall(pattern, sample_name_lower)
            if matches:
                try:
                    concentration_value = float(matches[0])
                    
                    current_unit = self.unit_combo.currentText()
                    if unit != current_unit:
                        if unit == 'ppm' and current_unit == 'ppb':
                            concentration_value *= 1000
                        elif unit == 'ppb' and current_unit == 'ppm' or unit == 'ppt' and current_unit == 'ppb':
                            concentration_value /= 1000
                        elif unit == 'ppb' and current_unit == 'ppt':
                            concentration_value *= 1000
                        elif unit == 'ppm' and current_unit == 'ppt':
                            concentration_value *= 1000000
                        elif unit == 'ppt' and current_unit == 'ppm':
                            concentration_value /= 1000000
                    
                    return str(concentration_value)
                    
                except ValueError:
                    _itk_log.exception("Handled exception in extract_concentration_from_sample_name")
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
                    _itk_log.exception("Handled exception in extract_concentration_from_sample_name")
                    continue
        
        return "-1"

    def apply_global_method(self):
        """
        Apply the selected global method to all isotopes.
        
        Handles auto-selection based on R² values, manual method application,
        or specific method application to all isotopes.
        """
        if not self.calibration_results:
            QMessageBox.information(self, "No Data", "No calibration results available. Please calculate calibration first.")
            return
        
        global_method = self.global_method_combo.currentText()
        
        if global_method == 'Auto (Best R²)':
            self.apply_auto_method_selection()
        elif global_method == 'Manual':
            self.apply_manual_to_all_isotopes()
        else:
            self.apply_method_to_all_isotopes(global_method)
        
        self.update_results_table()
        if self.element_isotope_combo.currentText():
            self.display_selected_calibration(self.element_isotope_combo.currentText())
        
        self.method_preference_changed.emit(self.isotope_method_preferences)
        
        ual = _ual()
        if ual:
            ual.log_action('ANALYSIS', f'Applied global method: {global_method}',
                           {'method': global_method,
                            'isotope_count': len(self.calibration_results)})
        self.statusBar.showMessage(f"Applied {global_method} to all isotopes", 3000)

    def _abundance_of(self, element, mass):
        """Natural abundance (%) of an isotope from the periodic table, or None."""
        element_data = next((e for e in self.periodic_table.get_elements()
                             if e['symbol'] == element), None)
        if not element_data:
            return None
        iso = next((i for i in element_data.get('isotopes', [])
                    if isinstance(i, dict) and abs(i.get('mass', 0) - float(mass)) < 0.001), None)
        return iso.get('abundance') if iso else None

    def _method_record(self, key, data):
        """The calibration record of the method in use for *key*."""
        method_map = {'Force through zero': 'zero', 'Simple linear': 'simple',
                      'Weighted': 'weighted', 'Manual': 'manual'}
        method = method_map.get(self.isotope_method_preferences.get(key, ''), 'simple')
        return method, data.get(method) or data.get('simple', {})

    def compute_checks(self):
        """
        Run every calibration check on the current results.

        Returns:
            list of dicts, one per isotope, with the check results and a
            ``warnings`` count.
        """
        history = self._history()
        rows, abundance_inputs = [], {}
        for key, data in sorted(self.calibration_results.items(),
                                key=lambda kv: float(kv[0].split('-')[1])):
            element, mass = key.split('-')
            excluded = self.excluded_points.get(key, set())
            folders = data.get('folders', [])
            x = np.asarray(data.get('x', []), float)
            y = np.asarray(data.get('y', []), float)
            y_std = np.asarray(data.get('y_std', []), float)
            keep = np.array([f not in excluded for f in folders], bool) if len(folders) == len(x) else np.ones(len(x), bool)
            xi, yi, si = x[keep], y[keep], (y_std[keep] if len(y_std) == len(x) else None)
            method, record = self._method_record(key, data)
            slope = float(record.get('slope', float('nan')))
            if method == 'manual':
                unc = {'se': float('nan'), 'ci95': float('nan')}
            else:
                unc = sensitivity_checks.slope_uncertainty(xi, yi, si, method)
            abundance = self._abundance_of(element, float(mass))
            abundance_inputs[key] = (element, slope, abundance)
            rows.append({
                'key': key,
                'label': self.get_isotope_label(element, float(mass)),
                'method': method,
                'slope': slope,
                'ci95': unc['ci95'],
                'linearity': sensitivity_checks.linearity_check(xi, yi),
                'drift': self._drift_check(data, keep),
                'blank': sensitivity_checks.blank_source(xi),
                'history': history.compare(key, slope),
            })
        abundance = sensitivity_checks.abundance_check(abundance_inputs)
        for row in rows:
            row['abundance'] = abundance.get(row['key'])
            row['warnings'] = sum(
                1 for k in ('linearity', 'drift', 'history', 'abundance')
                if row[k] and row[k]['flag']) + (1 if row['blank'] and not row['blank']['is_blank'] else 0)
        return rows

    @staticmethod
    def _drift_check(data, keep):
        """Repeated-standard drift on the uncorrected signals; not flagged
        when drift correction was applied to this isotope.
        """
        y = np.asarray(data.get('y_raw', data.get('y', [])), float)
        x = np.asarray(data.get('x', []), float)
        if len(y) != len(x) or len(keep) != len(x):
            return None
        drift = sensitivity_checks.repeat_standard_drift(x[keep], y[keep])
        if drift and data.get('drift_factors') is not None:
            drift['corrected'] = True
            drift['flag'] = False
        return drift

    def _history(self):
        if getattr(self, '_sensitivity_history', None) is None:
            self._sensitivity_history = sensitivity_checks.SensitivityHistory()
        return self._sensitivity_history

    def run_checks(self, record_history=False):
        """
        Run the checks, show the warning count on the Checks button and,
        after a calculation, add today's slopes to the sensitivity history.
        """
        if not self.calibration_results:
            return []
        rows = self.compute_checks()
        if record_history:
            self._history().record({r['key']: r['slope'] for r in rows if r['method'] != 'manual'})
        warnings = sum(r['warnings'] for r in rows)
        self._check_rows = rows
        self.checks_action.setText(f"Checks ({warnings})" if warnings else "Checks")
        if warnings:
            self.statusBar.showMessage(
                f"Calibration complete — {warnings} check warning(s); open Checks for details", 8000)
        return rows

    def show_checks(self):
        """Open the Checks window: one row per isotope, warnings highlighted."""
        if not self.calibration_results:
            QMessageBox.information(self, "Checks", "Calculate the calibration first.")
            return
        rows = self.run_checks()
        p = theme.palette
        unit = self.unit_combo.currentText()

        dialog = QDialog(self)
        dialog.setWindowTitle("Calibration Checks")
        dialog.resize(1280, 560)
        dialog.setStyleSheet(base_stylesheet(p))
        layout = QVBoxLayout(dialog)
        hint = QLabel(
            f"Flags: top standard more than {sensitivity_checks.LINEARITY_LIMIT_PCT:g}% below the line of the others · "
            f"isotope more than {sensitivity_checks.ABUNDANCE_LIMIT_PCT:g}% off its element's abundance scaling "
            "(oxide or isobaric overlap if high) · "
            f"repeated standard changed more than {sensitivity_checks.DRIFT_LIMIT_PCT:g}% during the run · "
            "no 0-concentration blank for the LOD noise · "
            f"slope changed more than {sensitivity_checks.HISTORY_LIMIT_PCT:g}% since the last day saved.")
        hint.setObjectName("helpInfo")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        headers = ["Isotope", "Method", f"Slope ± 95% CI (cps/{unit})", "vs abundance",
                   "Top standard", "Repeated standards", "LOD noise from", "vs last day"]
        table = QTableWidget(len(rows), len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        warn_bg = QBrush(QColor(p.warning_bg))

        def cell(r, c, text, flag=False, tip=""):
            item = QTableWidgetItem(("⚠ " if flag else "") + text)
            if flag:
                item.setBackground(warn_bg)
            if tip:
                item.setToolTip(tip)
            table.setItem(r, c, item)

        names = {'zero': 'Force through zero', 'simple': 'Simple linear',
                 'weighted': 'Weighted', 'manual': 'Manual'}
        for r, row in enumerate(rows):
            cell(r, 0, row['label'])
            cell(r, 1, names.get(row['method'], row['method']))
            slope_txt = f"{row['slope']:.4g}"
            if np.isfinite(row['ci95']):
                rel = row['ci95'] / row['slope'] * 100 if row['slope'] else float('nan')
                slope_txt += f" ± {row['ci95']:.2g} ({rel:.1f}%)"
            cell(r, 2, slope_txt)
            a = row['abundance']
            cell(r, 3, f"{a['deviation_pct']:+.1f}%" if a else "—", bool(a and a['flag']),
                 "Slope per % abundance relative to the median of this element's isotopes")
            lin = row['linearity']
            cell(r, 4, (f"{lin['top_deviation_pct']:+.1f}% at {lin['top_x']:g} {unit}; "
                        f"slope {lin['slope_change_pct']:+.1f}% with it") if lin else "—",
                 bool(lin and lin['flag']),
                 "Top standard vs the line of the other standards; consider excluding it if flagged")
            d = row['drift']
            cell(r, 5, (f"{d['max_drift_pct']:+.1f}% at {d['at_x']:g} {unit} ({d['repeats']}×)"
                        + (" · corrected" if d.get('corrected') else "")) if d else "none repeated",
                 bool(d and d['flag']), "First to last measurement of a standard run more than once")
            b = row['blank']
            cell(r, 6, ("blank (0)" if b['is_blank'] else f"lowest standard ({b['x']:g} {unit})") if b else "—",
                 bool(b and not b['is_blank']),
                 "Include a 0-concentration standard so LOD and LOQ use the true blank noise")
            h = row['history']
            cell(r, 7, f"{h['change_pct']:+.1f}% vs {h['day']}" if h else "no earlier day",
                 bool(h and h['flag']), "Slope compared with the latest earlier day in the history")

        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table)
        close = QPushButton("Close")
        close.setObjectName("fbPrimary")
        close.clicked.connect(dialog.accept)
        row_layout = QHBoxLayout()
        row_layout.addStretch()
        row_layout.addWidget(close)
        layout.addLayout(row_layout)
        dialog.exec()
        release_window(dialog)

    def _fit_with_drift(self, x, y, y_std, included_mask, density):
        """
        Run the three fits, first correcting the standards for drift when
        "Drift correction" is on and a standard was measured more than once.

        Signals and their standard deviations are divided by the factor of
        :func:`sensitivity_checks.drift_factors` (acquisition order = order
        of the samples in the data table). The uncorrected values are kept
        as ``y_raw`` / ``y_std_raw`` and the factors as ``drift_factors``.
        """
        factors = None
        if getattr(self, 'drift_action', None) is not None and self.drift_action.isChecked():
            factors = sensitivity_checks.drift_factors(x, y, included_mask)
        if factors is None:
            return run_all_fits_on_subset(x, y, y_std, included_mask, density)
        result = run_all_fits_on_subset(x, y / factors, y_std / factors, included_mask, density)
        if result is not None:
            result['y_raw'] = np.asarray(y, float).tolist()
            result['y_std_raw'] = np.asarray(y_std, float).tolist()
            result['drift_factors'] = factors.tolist()
        return result

    def _on_drift_toggled(self, checked):
        """Refit with or without drift correction when the toggle changes."""
        ual = _ual()
        if ual:
            ual.log_action('PARAMETER_CHANGE', f'Drift correction {"on" if checked else "off"}')
        if self.calibration_results:
            self.calculate_calibration()

    def apply_manual_to_all_isotopes(self):
        """
        Switch every selected isotope to a manual slope.

        Isotopes that already have one keep it; the others start from their
        own Simple-linear fit (the global manual slope when not calculated),
        so nothing jumps to an arbitrary value.
        """
        for key in self._all_isotope_keys():
            if key in self.sensitivity_overrides:
                self.isotope_method_preferences[key] = 'Manual'
            else:
                self.apply_manual_slope(key, self._seed_slope(key), refresh=False)

        self.update_sensitivity_table()
        if self.calibration_results:
            self.update_results_table()
            if self.element_isotope_combo.currentText():
                self.display_selected_calibration(self.element_isotope_combo.currentText())

    def apply_auto_method_selection(self):
        """
        Automatically select the best method for each isotope based on highest R².
        
        For isotopes with manual overrides, retains manual method. For others,
        selects the method with the highest R² value.
        """
        self.isotope_method_preferences.clear()
        
        method_map = {
            'zero': 'Force through zero',
            'simple': 'Simple linear', 
            'weighted': 'Weighted'
        }
        
        for isotope_key, data in self.calibration_results.items():
            if isotope_key in self.sensitivity_overrides:
                self.isotope_method_preferences[isotope_key] = 'Manual'
                continue
            
            r_squared_values = {
                'zero': data.get('zero', {}).get('r_squared', 0),
                'simple': data.get('simple', {}).get('r_squared', 0),
                'weighted': data.get('weighted', {}).get('r_squared', 0)
            }
            
            best_method_key = max(r_squared_values, key=r_squared_values.get)
            best_method_display = method_map[best_method_key]
            
            self.isotope_method_preferences[isotope_key] = best_method_display
            
            element, mass = isotope_key.split('-')
            isotope_label = self.get_isotope_label(element, float(mass))
            best_r2 = r_squared_values[best_method_key]
            _itk_log.debug(f"Auto-selected {best_method_display} for {isotope_label} (R² = {best_r2:.4f})")

    def apply_method_to_all_isotopes(self, method_name):
        """
        Apply the specified method to all isotopes.
        
        Args:
            method_name: Method name to apply (e.g., 'Force through zero', 'Simple linear')
        """
        for isotope_key in self.calibration_results.keys():
            if isotope_key in self.sensitivity_overrides and method_name != 'Manual':
                continue
                
            self.isotope_method_preferences[isotope_key] = method_name
        
        _itk_log.debug(f"Applied {method_name} to applicable isotopes")

    def auto_fill_concentrations(self):
        """
        Fill concentrations from the sample names.

        The concentration (or 0 for a blank) is read from each sample name.
        When the name also names elements that are selected, for example
        ``Fe_Ce_10ppb``, ``140Ce 5 ppb``, a preset standard such as
        ``71A_2ppb``, or a list loaded in the periodic table under its file
        name (``68B-A.txt`` for ``68B-A_1ppb``), only the columns of those elements
        (every selected isotope of each) get the concentration and the other
        empty cells get -1, so they are left out of the calibration. A
        recognised preset standard always restricts the fill to its own
        elements; a name naming no element fills every column, as for an
        unnamed multi-element mix. Cells that already hold a value are kept.
        """
        self.ignore_item_changed = True
        filled_count = 0
        matched_samples = 0
        elements = self.periodic_table.get_elements() if self.periodic_table else []
        selected = set(self.selected_isotopes)
        standards = named_element_lists()

        column_elements = {}
        for col in range(1, self.table.columnCount()):
            header = self.table.horizontalHeaderItem(col)
            key = header.data(Qt.ItemDataRole.UserRole) if header else None
            if key:
                column_elements[col] = str(key).split('-')[0]

        try:
            for row in range(self.table.rowCount()):
                file_item = self.table.item(row, 0)
                if not file_item:
                    continue
                sample_name = file_item.text()
                concentration = self.extract_concentration_from_sample_name(sample_name)
                if concentration == "-1":
                    continue

                in_standard = None
                if float(concentration) != 0:
                    named = elements_in_sample_name(sample_name, elements, standards) & selected
                    if named or standards_in_sample_name(sample_name, standards)[0]:
                        in_standard = named
                        matched_samples += 1

                for col in range(1, self.table.columnCount()):
                    current_item = self.table.item(row, col)
                    if current_item and current_item.text() not in ("-1", ""):
                        continue
                    element = column_elements.get(col)
                    if in_standard is None or element in in_standard:
                        value = concentration
                    else:
                        value = "-1"
                    if current_item is None or current_item.text() != value:
                        self.table.setItem(row, col, QTableWidgetItem(value))
                        if value != "-1":
                            filled_count += 1
        finally:
            self.ignore_item_changed = False
            if filled_count > 0:
                self.data_modified = True
                self.save_action.setEnabled(True)

        ual = _ual()
        if ual:
            ual.log_action('DATA_OP',
                           f'Auto-fill concentrations: {filled_count} cells filled',
                           {'filled': filled_count, 'element_matched_samples': matched_samples})
        if filled_count > 0:
            detail = (f" ({matched_samples} sample(s) filled only for the elements in their name)"
                      if matched_samples else "")
            self.statusBar.showMessage(f"Auto-filled {filled_count} concentration values{detail}", 6000)
        else:
            self.statusBar.showMessage("No concentration patterns detected in sample names", 3000)

    def filter_results_table(self):
        """
        Filter the results table based on the selected option.
        
        Shows either all calibration results or only the best method for each isotope.
        """
        if self.filter_combo.currentText() == "All Results":
            self.update_results_table()
        else:
            self.update_results_table_best_methods()
            
    def update_results_table_best_methods(self):
        """
        Update the results table showing only the best method for each isotope.
        
        Displays one row per isotope with the preferred calibration method,
        color-coded to indicate whether it was auto-selected or manually chosen.
        """
        self.results_table.setRowCount(0)
        
        if not self.calibration_results:
            return
            
        unit = self.unit_combo.currentText()
        
        best_methods = {}
        auto_selected_isotopes = set()
        
        for isotope_key, data in self.calibration_results.items():
            if isotope_key in self.isotope_method_preferences:
                method_display = self.isotope_method_preferences[isotope_key]
                method_map = {
                    'Force through zero': 'zero',
                    'Simple linear': 'simple',
                    'Weighted': 'weighted',
                    'Manual': 'manual'
                }
                best_methods[isotope_key] = method_map.get(method_display, 'zero')
                
                if method_display != 'Manual':
                    r_squared_values = {
                        'zero': data.get('zero', {}).get('r_squared', 0),
                        'simple': data.get('simple', {}).get('r_squared', 0),
                        'weighted': data.get('weighted', {}).get('r_squared', 0)
                    }
                    auto_best = max(r_squared_values, key=r_squared_values.get)
                    auto_best_display = {
                        'zero': 'Force through zero',
                        'simple': 'Simple linear',
                        'weighted': 'Weighted'
                    }[auto_best]
                    
                    if method_display == auto_best_display:
                        auto_selected_isotopes.add(isotope_key)
                        
            else:
                r_squared_values = {
                    'zero': data.get('zero', {}).get('r_squared', 0),
                    'simple': data.get('simple', {}).get('r_squared', 0),
                    'weighted': data.get('weighted', {}).get('r_squared', 0)
                }
                best_methods[isotope_key] = max(r_squared_values, key=r_squared_values.get)
                auto_selected_isotopes.add(isotope_key)

        row = 0
        for isotope_key, best_method in best_methods.items():
            data = self.calibration_results[isotope_key]
            method_data = data.get(best_method, {})
            
            if not method_data:
                continue
            
            method_display = {
                'zero': 'Force through zero',
                'simple': 'Simple linear',
                'weighted': 'Weighted',
                'manual': 'Manual'
            }.get(best_method, best_method)
            
            self.results_table.insertRow(row)
            element, mass = isotope_key.split('-')
            isotope_label = self.get_isotope_label(element, float(mass))
            
            isotope_item = QTableWidgetItem(isotope_label)
            method_item = QTableWidgetItem(method_display)
            slope_item = QTableWidgetItem(f"{method_data.get('slope', 0):.2e} cps/{unit}")
            intercept_item = QTableWidgetItem(f"{method_data.get('intercept', 0):.2e} cps")
            bec_item = QTableWidgetItem(f"{method_data.get('bec', 0):.2e} {unit}")
            r_squared_item = QTableWidgetItem(_r2_text(method_data.get('r_squared', 0), 4))
            density_item = QTableWidgetItem(
                f"{data.get('density', 'N/A'):.4f}" if isinstance(data.get('density'), (int, float)) else str(data.get('density', 'N/A'))
            )
            lod_item = QTableWidgetItem(f"{method_data.get('lod', 0):.2e} {unit}")
            loq_item = QTableWidgetItem(f"{method_data.get('loq', 0):.2e} {unit}")
            
            self.results_table.setItem(row, 0, isotope_item)
            self.results_table.setItem(row, 1, method_item)
            self.results_table.setItem(row, 2, slope_item)
            self.results_table.setItem(row, 3, intercept_item)
            self.results_table.setItem(row, 4, bec_item)
            self.results_table.setItem(row, 5, r_squared_item)
            self.results_table.setItem(row, 6, density_item)
            self.results_table.setItem(row, 7, lod_item)
            self.results_table.setItem(row, 8, loq_item)
            
            status = getattr(self, "_status_colors", None) or _build_ionic_status_colors(theme.palette)

            if best_method == 'manual':
                background_color = status["manual"]
                tooltip_text = f"Manual override (slope = {method_data.get('slope', 0):.2e})"
            elif isotope_key in auto_selected_isotopes:
                background_color = status["auto"]
                tooltip_text = f"Auto-selected based on highest R² ({method_data.get('r_squared', 0):.4f})"
            else:
                background_color = status["selected"]
                tooltip_text = f"Manually selected (R² = {_r2_text(method_data.get('r_squared', 0), 4)})"
            
            method_item.setBackground(QBrush(background_color))
            method_item.setForeground(QBrush(status["text"]))
            method_item.setToolTip(tooltip_text)
            
            base_color = status["base"]
            for col in range(9):
                item = self.results_table.item(row, col)
                if item and col != 1:
                    item.setBackground(QBrush(base_color))
                    item.setForeground(QBrush(status["text"]))
                    
            row += 1
        
        self.show_method_summary()

    def show_method_summary(self):
        """
        Show a summary of method preferences in the status bar.
        
        Displays counts of each method used and breakdown of auto-selected
        versus manually-selected methods.
        """
        if not self.isotope_method_preferences:
            return
            
        method_counts = {}
        auto_count = 0
        manual_count = 0
        
        for isotope_key, method in self.isotope_method_preferences.items():
            method_counts[method] = method_counts.get(method, 0) + 1
            
            if method == 'Manual':
                manual_count += 1
            elif isotope_key in self.calibration_results:
                data = self.calibration_results[isotope_key]
                r_squared_values = {
                    'zero': data.get('zero', {}).get('r_squared', 0),
                    'simple': data.get('simple', {}).get('r_squared', 0),
                    'weighted': data.get('weighted', {}).get('r_squared', 0)
                }
                best_method = max(r_squared_values, key=r_squared_values.get)
                best_method_display = {
                    'zero': 'Force through zero',
                    'simple': 'Simple linear',
                    'weighted': 'Weighted'
                }[best_method]
                
                if method == best_method_display:
                    auto_count += 1
                else:
                    manual_count += 1
        
        method_summary = ", ".join([f"{method}: {count}" for method, count in method_counts.items()])
        selection_summary = f"Auto: {auto_count}, Manual: {manual_count}"
        
        full_summary = f"Methods - {method_summary} | Selection - {selection_summary}"
        self.statusBar.showMessage(full_summary, 8000)
                
    def export_results(self):
        """
        Export calibration results to a CSV file.
        
        Saves all calibration results for all methods and isotopes to a CSV file
        with slope, intercept, R-squared, LOD, LOQ, and other metrics.
        """
        if not self.calibration_results:
            QMessageBox.warning(self, "No Data", "No calibration results to export.")
            return
            
        file_path, _ = QFileDialog.getSaveFileName(
            self, 
            "Export Calibration Results", 
            "", 
            "CSV Files (*.csv)"
        )
        
        if not file_path:
            return
            
        if not file_path.endswith('.csv'):
            file_path += '.csv'
            
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                unit = self.unit_combo.currentText()
                headers = [
                    "Isotope", "Method", f"Slope (cps/{unit})", "Intercept (cps)", 
                    f"BEC ({unit})", "R-squared", "Density (g/cm³)", 
                    f"LOD ({unit})", f"LOQ ({unit})"
                ]
                f.write(','.join(headers) + '\n')
                
                method_display = {
                    'zero': 'Force through zero',
                    'simple': 'Simple linear',
                    'weighted': 'Weighted',
                    'manual': 'Manual'
                }
                
                for isotope_key, data in self.calibration_results.items():
                    element, mass = isotope_key.split('-')
                    isotope_label = self.get_isotope_label(element, float(mass))
                    
                    for method_key, method_name in method_display.items():
                        if method_key in data:
                            method_data = data[method_key]
                            row = [
                                isotope_label,
                                method_name,
                                f"{method_data.get('slope', 0):.6e}",
                                f"{method_data.get('intercept', 0):.6e}",
                                f"{method_data.get('bec', 0):.6e}",
                                f"{method_data.get('r_squared', 0):.6f}",
                                f"{data.get('density', 'N/A')}" if isinstance(data.get('density'), (int, float)) else str(data.get('density', 'N/A')),
                                f"{method_data.get('lod', 0):.6e}",
                                f"{method_data.get('loq', 0):.6e}"
                            ]
                            f.write(','.join(row) + '\n')
                        
            ual = _ual()
            if ual:
                ual.log_file_operation('EXPORT', file_path,
                                       {'isotopes': list(self.calibration_results.keys()),
                                        'unit': self.unit_combo.currentText()})
            QMessageBox.information(self, "Success", f"Results exported to {file_path}")

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to export results: {e!s}")

    def export_sensitivity_results(self):
        """
        Export sensitivity settings to CSV.
        
        Saves manual sensitivity override settings including override status,
        manual slopes, and density values for all elements.
        """
        if not self.sensitivity_overrides and self.sensitivity_table.rowCount() == 0:
            QMessageBox.warning(self, "No Data", "No sensitivity settings to export.")
            return
            
        file_path, _ = QFileDialog.getSaveFileName(
            self, 
            "Export Sensitivity Settings", 
            "", 
            "CSV Files (*.csv)"
        )
        
        if not file_path:
            return
            
        if not file_path.endswith('.csv'):
            file_path += '.csv'
            
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                unit = self.unit_combo.currentText()
                headers = [
                    "Isotope", "Override Enabled", f"Manual Slope (cps/{unit})", "Density (g/cm³)"
                ]
                f.write(','.join(headers) + '\n')
                
                for row in range(self.sensitivity_table.rowCount()):
                    element_item = self.sensitivity_table.item(row, 0)
                    override_checkbox = self.sensitivity_table.cellWidget(row, 1)
                    slope_spinbox = self.sensitivity_table.cellWidget(row, 2)
                    density_item = self.sensitivity_table.item(row, 3)
                    
                    if element_item:
                        row_data = [
                            element_item.text(),
                            "Yes" if override_checkbox and override_checkbox.isChecked() else "No",
                            f"{slope_spinbox.value():.6e}" if slope_spinbox else "0",
                            density_item.text() if density_item else "N/A"
                        ]
                        f.write(','.join(row_data) + '\n')
                        
            QMessageBox.information(self, "Success", f"Sensitivity settings exported to {file_path}")
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to export sensitivity settings: {e!s}")
        
    # ------------------------------------------------------------------ #
    # Time-domain exclusion helpers for count_vs_time_widget
    # ------------------------------------------------------------------ #

    def _current_time_plot_context(self):
        """Return (folder, isotope_key) describing what is currently shown
        in count_vs_time_widget.  Returns (None, None) when the context
        cannot be determined."""
        if (self.last_selected_row is not None
                and self.last_selected_col is not None):
            try:
                folder = self.folder_paths[self.last_selected_row]
                header_item = self.table.horizontalHeaderItem(
                    self.last_selected_col)
                isotope_key = (header_item.data(Qt.ItemDataRole.UserRole)
                               if header_item else None)
                if folder and isotope_key:
                    return folder, isotope_key
            except (IndexError, AttributeError):
                _itk_log.exception("Handled exception in _current_time_plot_context")
        s_idx = self.sample_combo.currentIndex()
        i_idx = self.plot_isotope_combo.currentIndex()
        if s_idx >= 0 and i_idx >= 0 and s_idx < len(self.folder_paths):
            folder = self.folder_paths[s_idx]
            isotope_key = self.plot_isotope_combo.itemData(i_idx)
            if folder and isotope_key:
                return folder, isotope_key
        return None, None

    def _on_time_exclusion_changed(self):
        """Persist the current widget regions into the keyed storage dicts
        whenever regions are added, moved, or removed."""
        folder, isotope_key = self._current_time_plot_context()
        if not folder or not isotope_key:
            return
        regions = self.count_vs_time_widget.get_exclusion_regions()
        elem_regions   = [(lo, hi) for lo, hi, sc in regions
                          if sc == 'element']
        sample_regions = [(lo, hi) for lo, hi, sc in regions
                          if sc == 'sample']

        key = (folder, isotope_key)
        if elem_regions:
            self._time_exclusions_element[key] = elem_regions
        else:
            self._time_exclusions_element.pop(key, None)

        if sample_regions:
            self._time_exclusions_sample[folder] = sample_regions
        else:
            self._time_exclusions_sample.pop(folder, None)

    def _restore_time_exclusions(self, folder, isotope_key):
        """Load the stored regions for (folder, isotope_key) into the
        count_vs_time_widget, replacing whatever was there before.
        """
        key = (folder, isotope_key)
        elem_regions   = self._time_exclusions_element.get(key, [])
        sample_regions = self._time_exclusions_sample.get(folder, [])
        combined = ([(lo, hi, 'element') for lo, hi in elem_regions] +
                    [(lo, hi, 'sample')  for lo, hi in sample_regions])
        self.count_vs_time_widget.set_exclusion_regions(combined)

    def update_time_plot(self):
        """
        Update the time plot based on selected sample and isotope.
        
        Uses last selected table cell if available, otherwise falls back to
        combo box selections. Supports both raw counts and normalized CPS display.
        """
        if hasattr(self, 'last_selected_row') and self.last_selected_row is not None and self.last_selected_col is not None:
            self.plot_count_vs_time(self.last_selected_row, self.last_selected_col)
            return
            
        sample_idx = self.sample_combo.currentIndex()
        isotope_idx = self.plot_isotope_combo.currentIndex()
        
        if sample_idx < 0 or isotope_idx < 0:
            return
            
        try:
            folder = self.folder_paths[sample_idx]
            data = self.data[folder]
            sample_name = data['run_info'].get("SampleName", Path(folder).name)
            
            isotope_key = self.plot_isotope_combo.itemData(isotope_idx)
            if not isotope_key:
                return
                
            element, mass = isotope_key.split('-')
            mass_float = float(mass)
            
            mass_index = np.argmin(np.abs(data['masses'] - mass_float))
            
            run_info = data['run_info']
            seg = run_info["SegmentInfo"][0]
            acqtime = seg["AcquisitionPeriodNs"] * 1e-9
            accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
            dwell_time = acqtime * accumulations
            
            signals = data['signals']
            time_array = np.arange(len(signals)) * dwell_time
            
            counts = signals[:, mass_index]
            
            font = QFont('Arial',50)
            
            isotope_label = self.get_isotope_label(element, mass_float)
            if self.normalize_check.currentText() == "Normalized (CPS)":
                y_data = counts / dwell_time
                y_label = "Count Rate [cps]"
            else:
                y_data = counts
                y_label = "Counts"
            
            self.count_vs_time_widget.clear_plot()
            self.count_vs_time_widget.update_plot(time_array, {isotope_label: y_data})
            self.count_vs_time_widget.setLabel('bottom', "Time [s]", color=theme.palette.plot_fg, font=font)
            self.count_vs_time_widget.setLabel('left', y_label, color=theme.palette.plot_fg, font=font)
            self.count_vs_time_widget.setTitle(f"{isotope_label} - {sample_name}")
            self._restore_time_exclusions(folder, isotope_key)
            
        except Exception as e:
            _itk_log.exception("Handled exception in update_time_plot")
            _itk_log.error(f"Error updating time plot: {e!s}")
            self.statusBar.showMessage(f"Error updating plot: {e!s}", 3000)

    def show_periodic_table(self):
        """
        Show the periodic table dialog for element selection.
        
        Creates a new dialog instance with periodic table widget, connects signals,
        and restores previous selections if they exist.
        """
        ual = _ual()
        if ual:
            ual.log_action('DIALOG_OPEN', 'Ionic Calibration — Select Elements',
                           {'current_isotopes': sum(len(v) for v in self.selected_isotopes.values())})
        self._periodic_table_dialog = QDialog(self)
        self._periodic_table_dialog.setWindowTitle("Select Elements")
        self._periodic_table_dialog.setMinimumSize(800, 600)
        
        layout = QVBoxLayout(self._periodic_table_dialog)
        
        self.periodic_table = PeriodicTableWidget()
        
        self.periodic_table.element_clicked.connect(self.element_selected)
        self.periodic_table.selection_confirmed.connect(self._handle_selection_confirmed)
        self.periodic_table.isotope_selected.connect(self.on_isotope_selected)
        
        if self.all_masses is not None and len(self.all_masses) > 0:
            self.periodic_table.update_available_masses(self.all_masses)
            
        if self.selected_isotopes:
            for element, isotopes in self.selected_isotopes.items():
                if element in self.periodic_table.buttons:
                    button = self.periodic_table.buttons[element]
                    if button.isotope_display:
                        for isotope in isotopes:
                            identifier = (element, isotope)
                            button.isotope_display.selected_isotopes.add(identifier)
                            if isotope in button.isotope_display.mass_labels:
                                button.isotope_display.mass_labels[isotope].setSelected(True)
                                element_data = next((e for e in self.periodic_table.get_elements() 
                                                if e['symbol'] == element), None)
                                if element_data:
                                    isotope_data = next((iso for iso in element_data['isotopes'] 
                                                    if isinstance(iso, dict) and 
                                                    abs(iso['mass'] - isotope) < 0.001), None)
                                    if isotope_data:
                                        button.set_highlight(isotope_data['abundance'], True)
        
        layout.addWidget(self.periodic_table)
        self._periodic_table_dialog.show()
        
    def _handle_selection_confirmed(self, selected_data):
        """
        Handle selection confirmation and close dialog.
        
        Args:
            selected_data: Dictionary of selected elements and their isotopes
        """
        self.on_selection_confirmed(selected_data)
        if hasattr(self, '_periodic_table_dialog') and self._periodic_table_dialog:
            self._periodic_table_dialog.accept() 
        
    def on_selection_confirmed(self, selected_data):
        """
        Handle confirmed selections from the periodic table.
        
        Args:
            selected_data: Dictionary mapping element symbols to lists of isotope masses
        """
        ual = _ual()
        if ual:
            ual.log_action('SAMPLE_SELECT', 'Ionic Calibration — isotopes confirmed',
                           {'elements': list(selected_data.keys()),
                            'total_isotopes': sum(len(v) for v in selected_data.values())})
        self.selected_isotopes = selected_data
        self.update_table_columns()
        self.update_element_isotope_combo()
        self.update_sensitivity_table()
        self.update_plot_isotope_combo()
        
        self.isotopes_selection_changed.emit(self.selected_isotopes)
        
        if self.data:
            self.plot_count_vs_time()
                
    def on_isotope_selected(self, element, mass, abundance):
        """
        Handle individual isotope selections.
        
        Args:
            element: Element symbol
            mass: Isotope mass value
            abundance: Natural abundance percentage
        """
        if element not in self.selected_isotopes:
            self.selected_isotopes[element] = []
            
        if mass not in self.selected_isotopes[element]:
            self.selected_isotopes[element].append(mass)
        
        self.update_table_columns()
        self.update_element_isotope_combo()
        self.update_sensitivity_table()
        self.update_plot_isotope_combo()
        
        self.isotopes_selection_changed.emit(self.selected_isotopes)
        
        if self.data:
            self.plot_count_vs_time()
                
    def update_plot_isotope_combo(self):
        """
        Update the isotope combo box for the time plot.
        
        Populates combo box with all selected isotopes sorted by mass,
        and triggers plot update if items are available.
        """
        self.plot_isotope_combo.clear()
        
        combo_items = []
        for element, isotopes in self.selected_isotopes.items():
            for isotope in isotopes:
                label = self.get_isotope_label(element, isotope)
                internal_key = f"{element}-{isotope:.4f}"
                combo_items.append((label, internal_key, isotope))
        
        combo_items.sort(key=lambda x: x[2])
        
        for label, internal_key, _ in combo_items:
            self.plot_isotope_combo.addItem(label, internal_key)
            
        if self.plot_isotope_combo.count() > 0:
            self.update_time_plot()

    def export_project_state(self):
        """Return the window state stored inside a project file.

        Signal arrays are not included; the project saver writes them from
        ``self.data``. Must be called on the GUI thread.

        Returns:
            dict: Session state.
        """
        table = self.get_table_data()
        table['header_internal_data'] = {
            str(k): v for k, v in table.get('header_internal_data', {}).items()
        }
        return {
            'folder_paths': list(self.folder_paths),
            'selected_isotopes': {k: list(v) for k, v in self.selected_isotopes.items()},
            'concentration_unit': self.unit_combo.currentText(),
            'calibration_results': self.calibration_results,
            'sensitivity_overrides': self.sensitivity_overrides,
            'isotope_method_preferences': self.isotope_method_preferences,
            'drift_correction': self.drift_action.isChecked(),
            'table_data': table,
            'excluded_points': {k: list(v) for k, v in self.excluded_points.items()},
            'time_exclusions_element': dict(self._time_exclusions_element),
            'time_exclusions_sample': dict(self._time_exclusions_sample),
            'run_info': {folder: rec.get('run_info') for folder, rec in self.data.items()},
        }

    def restore_project_state(self, state, data):
        """Restore the window from a session stored in a project file.

        Args:
            state (dict): State from ``export_project_state``.
            data (dict): Folder -> {'masses', 'signals', 'run_info'} read from the project.
        """
        self.folder_paths = list(state.get('folder_paths') or [])
        self.data = data
        masses = set()
        for record in data.values():
            masses.update(float(m) for m in np.asarray(record['masses']))
        self.all_masses = sorted(masses) if masses else None

        if state.get('selected_isotopes'):
            self.selected_isotopes = {k: list(v) for k, v in state['selected_isotopes'].items()}
        unit = state.get('concentration_unit')
        if unit:
            self.unit_combo.setCurrentText(unit)
        self.calibration_results = state.get('calibration_results') or {}
        self.sensitivity_overrides = state.get('sensitivity_overrides') or {}
        self.isotope_method_preferences = state.get('isotope_method_preferences') or {}
        self.drift_action.blockSignals(True)
        self.drift_action.setChecked(bool(state.get('drift_correction', False)))
        self.drift_action.blockSignals(False)
        self.excluded_points = {k: set(v) for k, v in (state.get('excluded_points') or {}).items()}
        self._time_exclusions_element = dict(state.get('time_exclusions_element') or {})
        self._time_exclusions_sample = dict(state.get('time_exclusions_sample') or {})

        self.ignore_item_changed = True
        try:
            self.set_table_data(state.get('table_data'))
        finally:
            self.ignore_item_changed = False

        self.update_element_isotope_combo()
        for key, override in list(self.sensitivity_overrides.items()):
            record = self._manual_record(key, float(override.get('slope', 0.0)))
            self.sensitivity_overrides[key] = record.copy()
            if key in self.calibration_results:
                self.calibration_results[key]['manual'] = record
        self.update_sensitivity_table()
        self.update_plot_isotope_combo()
        self.update_sample_combo()
        if self.all_masses:
            self.update_periodic_table()
        if self.calibration_results:
            self.update_results_table()
            if self.element_isotope_combo.count() > 0:
                self.display_selected_calibration(self.element_isotope_combo.currentText())
        self.data_modified = False
        self.save_action.setEnabled(False)

    def save_session(self):
        """
        Save session using the CSV handler.
        
        Saves all session data including selected isotopes, calibration results,
        sensitivity overrides, table data, and method preferences to a CSV file.
        """
        file_path, _ = QFileDialog.getSaveFileName(
            self, 
            "Save Session", 
            "", 
            "CSV Files (*.csv)"
        )
        if not file_path:
            return
            
        if not file_path.endswith('.csv'):
            file_path += '.csv'
            
        try:
            session_data = {
                "selected_isotopes": self.selected_isotopes,
                "concentration_unit": self.unit_combo.currentText(),
                "calibration_results": self.calibration_results,
                "sensitivity_overrides": self.sensitivity_overrides,
                "drift_correction": self.drift_action.isChecked(),
                "table_data": self.get_table_data(),
                "isotope_method_preferences": self.isotope_method_preferences
            }
            
            progress = QProgressDialog("Saving session...", None, 0, 100, self)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(500)
            progress.setValue(10)
            QApplication.processEvents()
            
            from save_export.ionic_session import save_session_to_csv
            save_session_to_csv(file_path, session_data, self)
            
            progress.setValue(100)
            
            ual = _ual()
            if ual:
                ual.log_file_operation('SAVE', file_path,
                                       {'isotopes': list(self.selected_isotopes.keys()),
                                        'results_count': len(self.calibration_results)})
            self.statusBar.showMessage(f"Session saved to {file_path}", 3000)
            self.data_modified = False
            self.save_action.setEnabled(False)
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save session: {e!s}")

    def load_session(self):
        """
        Load session from CSV format.
        
        Restores all session data including isotope selections, calibration results,
        sensitivity overrides, and updates all UI components accordingly.
        """
        if not self.prompt_save_changes():
            return
                
        file_path, _ = QFileDialog.getOpenFileName(
            self, 
            "Load Session", 
            "", 
            "CSV Files (*.csv)"
        )
        if not file_path:
            return
                
        try:
            progress = QProgressDialog("Loading session...", None, 0, 100, self)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(500)
            progress.setValue(10)
            QApplication.processEvents()
            
            from save_export.ionic_session import load_session_from_csv, load_summary_stats_from_csv
            session_data = load_session_from_csv(file_path)
            progress.setValue(50)
            QApplication.processEvents()
        
            self.selected_isotopes = session_data["selected_isotopes"]
            self.unit_combo.setCurrentText(session_data["concentration_unit"])
            self.calibration_results = session_data["calibration_results"]
            self.sensitivity_overrides = session_data.get("sensitivity_overrides", {})
            self.isotope_method_preferences = session_data.get("isotope_method_preferences", {})
            self.drift_action.blockSignals(True)
            self.drift_action.setChecked(bool(session_data.get("drift_correction", False)))
            self.drift_action.blockSignals(False)

            self.excluded_points = {}
            for k, rec in (self.calibration_results or {}).items():
                if isinstance(rec, dict):
                    excluded = rec.get('excluded_folders', [])
                    if excluded:
                        self.excluded_points[k] = set(excluded)
        
            self.set_table_data(session_data["table_data"])
            
            summary_stats = load_summary_stats_from_csv(file_path)
            if summary_stats:
                _itk_log.debug(f"Loaded summary statistics for {len(summary_stats)} samples")
                self.summary_stats_5sec = summary_stats
            
            self.update_element_isotope_combo()
            for key, override in list(self.sensitivity_overrides.items()):
                record = self._manual_record(key, float(override.get('slope', 0.0)))
                self.sensitivity_overrides[key] = record.copy()
                if key in (self.calibration_results or {}):
                    self.calibration_results[key]['manual'] = record
            self.update_sensitivity_table()  
            self.update_plot_isotope_combo()
            self.update_sample_combo()
            
            if self.calibration_results:
                self.update_results_table()
                if self.element_isotope_combo.count() > 0:
                    self.display_selected_calibration(self.element_isotope_combo.currentText())
                    
                self.calibration_completed.emit("Ionic Calibration", {
                    "results": self.calibration_results,
                    "method_preferences": self.isotope_method_preferences
                })
                
            progress.setValue(100)
            ual = _ual()
            if ual:
                ual.log_file_operation('OPEN', file_path,
                                       {'isotopes': list(self.selected_isotopes.keys()),
                                        'results_count': len(self.calibration_results)})
            self.statusBar.showMessage(f"Session loaded from {file_path}", 3000)
            self.data_modified = False
            self.save_action.setEnabled(False)
                
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load session: {e!s}")
                
    def _go_prev_isotope(self):
        """Navigate to the previous isotope in the combo box."""
        idx = self.element_isotope_combo.currentIndex()
        if idx > 0:
            self.element_isotope_combo.setCurrentIndex(idx - 1)

    def _go_next_isotope(self):
        """Navigate to the next isotope in the combo box."""
        idx = self.element_isotope_combo.currentIndex()
        if idx < self.element_isotope_combo.count() - 1:
            self.element_isotope_combo.setCurrentIndex(idx + 1)

    def update_element_isotope_combo(self):
        """
        Update element-isotope combo with sorted isotopes.
        
        Populates combo box with all selected isotopes sorted by mass,
        storing internal keys as item data for later retrieval.
        """
        self.element_isotope_combo.clear()
        
        combo_items = []
        for element, isotopes in self.selected_isotopes.items():
            for isotope in isotopes:
                label = self.get_isotope_label(element, isotope)
                internal_key = f"{element}-{isotope:.4f}"
                combo_items.append((label, internal_key, isotope))
        
        combo_items.sort(key=lambda x: x[2])
        
        for label, internal_key, _ in combo_items:
            self.element_isotope_combo.addItem(label, internal_key)

    def update_ui_from_compressed_data(self):
        """
        Update UI elements after loading compressed data.
        
        Refreshes folder paths, table rows, periodic table, sample combo,
        and table columns based on loaded compressed data.
        """
        self.folder_paths = list(self.data.keys())
        self.update_table_rows()
        self.update_periodic_table()
        self.update_sample_combo()
        
        self.update_table_columns()
        
    def update_sample_combo(self):
        """
        Update the sample combo box with folder names.
        
        Populates combo box with sample names from run.info files,
        falling back to folder names if run.info is not available.
        """
        self.sample_combo.clear()
        
        for folder in self.folder_paths:
            stored_info = (self.data.get(folder) or {}).get('run_info') or {}
            if stored_info.get('SampleName'):
                self.sample_combo.addItem(stored_info['SampleName'], folder)
                continue
            try:
                run_info_path = Path(folder) / "run.info"
                if os.path.exists(run_info_path):
                    with open(run_info_path, "r", encoding="utf-8", errors="replace") as fp:
                        run_info = json.load(fp)
                    sample_name = run_info.get("SampleName", Path(folder).name)
                else:
                    sample_name = Path(folder).name
                    
                self.sample_combo.addItem(sample_name, folder)
                
            except (OSError, ValueError, KeyError):
                _itk_log.exception("Handled exception in update_sample_combo")
                self.sample_combo.addItem(Path(folder).name, folder)

    def table_key_press_event(self, event):
        """
        Handle key press events for copy/paste operations.
        
        Args:
            event: Key press event object
        """
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.key() == Qt.Key.Key_C:
                self.copy_cells()
            elif event.key() == Qt.Key.Key_V:
                self.paste_cells()
            else:
                super(QTableWidget, self.table).keyPressEvent(event)
        else:
            super(QTableWidget, self.table).keyPressEvent(event)

    def show_context_menu(self, position):
        """
        Show context menu for cell operations.
        
        Args:
            position: Position where context menu was requested
        """
        menu = QMenu()
        
        copy_action = menu.addAction("Copy")
        copy_action.setShortcut("Ctrl+C")
        
        paste_action = menu.addAction("Paste")
        paste_action.setShortcut("Ctrl+V")
        
        menu.addSeparator()
        
        set_minus_one_action = menu.addAction("Set to -1 (Exclude from Calibration)")
        set_zero_action = menu.addAction("Set to 0 (Blank)")
        
        menu.addSeparator()
        concentrations_menu = menu.addMenu("Set Concentration")
        
        common_concentrations = [0.1, 0.5, 1, 2, 5, 10, 20, 50, 100]
        conc_actions = {}
        
        for conc in common_concentrations:
            action = concentrations_menu.addAction(f"{conc} {self.unit_combo.currentText()}")
            conc_actions[action] = conc

        remove_action = None
        rows = self._selected_sample_rows()
        if rows:
            menu.addSeparator()
            label = "Remove Selected Sample…" if len(rows) == 1 else f"Remove {len(rows)} Selected Samples…"
            remove_action = menu.addAction(qta.icon('fa6s.trash-can', color=theme.palette.danger), label)

        action = menu.exec(self.table.viewport().mapToGlobal(position))

        if remove_action is not None and action == remove_action:
            self.remove_selected_samples()
            return
        
        if action == copy_action:
            self.copy_cells()
        elif action == paste_action:
            self.paste_cells()
        elif action == set_minus_one_action:
            self.set_selected_cells_to_minus_one()
        elif action == set_zero_action:
            self.set_selected_cells_to_value(0)
        elif action in conc_actions:
            self.set_selected_cells_to_value(conc_actions[action])

    def _selected_sample_rows(self):
        """Return the table rows that have at least one selected cell.

        Returns:
            list[int]: Sorted row indices.
        """
        return sorted({index.row() for index in self.table.selectedIndexes()})

    def remove_selected_samples(self):
        """Remove every sample that has a selected cell, after confirmation.

        The sample's signals, its row of concentrations, its excluded points and
        its time exclusions are dropped. Existing fits are cleared so the user
        recalculates with the remaining samples.
        """
        rows = self._selected_sample_rows()
        if not rows:
            QMessageBox.information(
                self, "Remove Samples",
                "Select at least one cell in the rows of the samples you want to remove.")
            return

        names = []
        for row in rows:
            item = self.table.item(row, 0)
            names.append(item.text() if item else f"Row {row + 1}")
        if len(names) == 1:
            title = "Remove 1 sample?"
            listed = f"“{names[0]}”"
        else:
            title = f"Remove {len(names)} samples?"
            listed = "\n".join(f"• {n}" for n in names)

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Remove Samples")
        box.setText(title)
        box.setInformativeText(
            f"{listed}\n\nwill be removed from the calibration. "
            "Fits are cleared — click Calculate again.")
        remove_btn = box.addButton("Remove", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        release_window(box)
        if box.clickedButton() is not remove_btn:
            return

        removed_folders = []
        self.ignore_item_changed = True
        try:
            for row in reversed(rows):
                if row < len(self.folder_paths):
                    folder = self.folder_paths.pop(row)
                    removed_folders.append(folder)
                    self.data.pop(folder, None)
                    self._time_exclusions_sample.pop(folder, None)
                self.table.removeRow(row)
        finally:
            self.ignore_item_changed = False
        self._row_folders = list(self.folder_paths)

        for excluded in self.excluded_points.values():
            for folder in removed_folders:
                excluded.discard(folder)

        masses = set()
        for record in self.data.values():
            masses.update(float(m) for m in np.asarray(record['masses']))
        self.all_masses = sorted(masses) if masses else None

        self.calibration_results = {}
        self.table.clearSelection()
        self.update_sample_combo()
        self.update_element_isotope_combo()
        self.update_sensitivity_table()
        self.update_results_table()
        if self.plot_isotope_combo.count() > 0 and self.folder_paths:
            self.update_time_plot()
        else:
            self.count_vs_time_widget.clear()

        self.data_modified = True
        self.save_action.setEnabled(True)
        if self.parent_window is not None:
            self.parent_window.unsaved_changes = True

        ual = _ual()
        if ual:
            ual.log_action('DATA_REMOVE', 'Removed calibration samples',
                           {'samples': names})
        self.statusBar.showMessage(
            f"Removed {len(names)} sample(s). Click Calculate to refit.", 5000)

    def set_selected_cells_to_value(self, value):
        """
        Set selected cells to a specific value.
        
        Args:
            value: Value to set in selected cells
        """
        selected_ranges = self.table.selectedRanges()
        if not selected_ranges:
            return
            
        self.ignore_item_changed = True
        try:
            for range_obj in selected_ranges:
                for row in range(range_obj.topRow(), range_obj.bottomRow() + 1):
                    for col in range(range_obj.leftColumn(), range_obj.rightColumn() + 1):
                        if col > 0:
                            self.table.setItem(row, col, QTableWidgetItem(f"{value}"))
        finally:
            self.ignore_item_changed = False
            self.data_modified = True
            self.save_action.setEnabled(True)
            self.statusBar.showMessage(f"Set selected cells to {value}", 2000)

    def set_selected_cells_to_minus_one(self):
        """Set all selected cells to -1."""
        self.set_selected_cells_to_value(-1)

    def copy_cells(self):
        """Copy selected cells to clipboard."""
        selected_ranges = self.table.selectedRanges()
        if not selected_ranges:
            return
            
        copied_data = []
        for range_obj in selected_ranges:
            for row in range(range_obj.topRow(), range_obj.bottomRow() + 1):
                row_data = []
                for col in range(range_obj.leftColumn(), range_obj.rightColumn() + 1):
                    item = self.table.item(row, col)
                    row_data.append(item.text() if item else "")
                copied_data.append('\t'.join(row_data))
        
        clipboard = QApplication.clipboard()
        clipboard.setText('\n'.join(copied_data))
        self.statusBar.showMessage("Copied to clipboard", 2000)

    def paste_cells(self):
        """Paste clipboard data into selected cells."""
        clipboard = QApplication.clipboard()
        data = clipboard.text()
        if not data:
            return
            
        rows = data.split('\n')
        if not rows:
            return
            
        current_row = self.table.currentRow()
        current_col = self.table.currentColumn()
        if current_row < 0 or current_col < 0:
            return
            
        self.ignore_item_changed = True
        try:
            for i, row_data in enumerate(rows):
                if row_data.strip():
                    cells = row_data.split('\t')
                    for j, cell_data in enumerate(cells):
                        row_idx = current_row + i
                        col_idx = current_col + j
                        
                        if (row_idx < self.table.rowCount() and 
                            col_idx < self.table.columnCount()):
                            
                            if col_idx > 0:
                                try:
                                    value = float(cell_data)
                                    self.table.setItem(row_idx, col_idx, 
                                                    QTableWidgetItem(str(value)))
                                except ValueError:
                                    _itk_log.exception("Handled exception in paste_cells")
                                    continue
        finally:
            self.ignore_item_changed = False
            self.data_modified = True
            self.save_action.setEnabled(True)
            self.statusBar.showMessage("Paste complete", 2000)
    
    def on_data_changed(self, item):
        """
        Handle data changes in the table.
        
        Args:
            item: Table item that was changed
        """
        if not self.ignore_item_changed:
            self.data_modified = True
            self.save_action.setEnabled(True)
                
    def update_table_rows(self):
        """
        Update table rows with loaded folder data.
        
        Populates first column with sample names and initializes other
        columns with -1 values. Samples that were already in the table keep
        the values entered for them.
        """
        previous = {}
        for row, folder in enumerate(getattr(self, '_row_folders', []) or []):
            if row >= self.table.rowCount():
                break
            previous[folder] = [
                (self.table.item(row, col).text() if self.table.item(row, col) else "-1")
                for col in range(1, self.table.columnCount())]
        self._row_folders = list(self.folder_paths)

        self.table.setRowCount(len(self.folder_paths))
        for i, folder in enumerate(self.folder_paths):
            try:
                run_info_path = Path(folder) / "run.info"
                with open(run_info_path, "r", encoding="utf-8", errors="replace") as fp:
                    run_info = json.load(fp)
                sample_name = run_info.get("SampleName", Path(folder).name)
            except (OSError, ValueError, KeyError):
                _itk_log.exception("Handled exception in update_table_rows")
                sample_name = Path(folder).name
                
            item = QTableWidgetItem(sample_name)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(i, 0, item)
            
            kept_values = previous.get(folder)
            for j in range(1, self.table.columnCount()):
                value = kept_values[j - 1] if kept_values and j - 1 < len(kept_values) else "-1"
                self.table.setItem(i, j, QTableWidgetItem(value))

    def update_table_columns(self):
        """
        Update table columns with sorted isotope labels while preserving existing data.
        
        Saves existing concentration data, rebuilds columns in sorted order by mass,
        and restores data or applies smart auto-fill for new isotopes.
        """
        
        existing_data = {}
        for col in range(1, self.table.columnCount()):
            header_item = self.table.horizontalHeaderItem(col)
            if header_item:
                isotope_key = header_item.data(Qt.ItemDataRole.UserRole)
                if isotope_key:
                    existing_data[isotope_key] = {}
                    for row in range(self.table.rowCount()):
                        item = self.table.item(row, col)
                        if item:
                            existing_data[isotope_key][row] = item.text()
                            
        while self.table.columnCount() > 1:
            self.table.removeColumn(1)
        
        all_isotopes = []
        for element, isotopes in self.selected_isotopes.items():
            for isotope in isotopes:
                label = self.get_isotope_label(element, isotope)
                all_isotopes.append((element, isotope, label))
        
        all_isotopes.sort(key=lambda x: x[1])
        
        for element, isotope, label in all_isotopes:
            col = self.table.columnCount()
            self.table.insertColumn(col)
            unit = self.unit_combo.currentText()
            header = f"{label} [{unit}]"
            self.table.setHorizontalHeaderItem(col, QTableWidgetItem(header))
            header_item = self.table.horizontalHeaderItem(col)
            isotope_key = f"{element}-{isotope:.4f}"
            header_item.setData(Qt.ItemDataRole.UserRole, isotope_key)

            self.table.setItemDelegateForColumn(col, NumericDelegate(self.table))

            for row in range(self.table.rowCount()):
                if isotope_key in existing_data and row in existing_data[isotope_key]:
                    saved_value = existing_data[isotope_key][row]
                    self.table.setItem(row, col, QTableWidgetItem(saved_value))
                else:
                    file_item = self.table.item(row, 0)
                    if file_item:
                        sample_name = file_item.text()
                        concentration = self.extract_concentration_from_sample_name(sample_name)
                        self.table.setItem(row, col, QTableWidgetItem(concentration))
                    else:
                        self.table.setItem(row, col, QTableWidgetItem("-1"))

        self.table.horizontalHeader().setMinimumSectionSize(80)
        self.table.horizontalHeader().setDefaultSectionSize(80)
        
        self.table.setColumnWidth(0, 200)
        
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(False)
                
    def update_periodic_table(self):
        """
        Update periodic table with available masses.
        
        Retrieves masses from parent window if not already set and updates
        periodic table widget with available mass ranges.
        """
        if self.all_masses is None and self.parent_window and hasattr(self.parent_window, 'all_masses'):
            self.all_masses = self.parent_window.all_masses
                
        if hasattr(self.periodic_table, 'update_available_masses'):
            masses_to_update = []
            if self.all_masses is not None:
                if isinstance(self.all_masses, np.ndarray) and self.all_masses.size > 0 or isinstance(self.all_masses, list) and len(self.all_masses) > 0:
                    masses_to_update = self.all_masses
            self.periodic_table.update_available_masses(masses_to_update)
                
    def parse_header_for_element_isotope_and_unit(self, header):
        """
        Parse header text to extract element, mass, and unit information.
        
        Args:
            header: Header text string (e.g., "65Cu [ppb]")
            
        Returns:
            Tuple of (element symbol, mass, unit) or None if parsing fails
        """
        try:
            label_part = header.split('[')[0].strip()
            unit = header.split('[')[1].split(']')[0].strip()
            
            for element in self.periodic_table.get_elements():
                for isotope in element['isotopes']:
                    if isinstance(isotope, dict) and isotope.get('label') == label_part:
                        return element['symbol'], isotope['mass'], unit
                    
            parts = label_part.split('-')
            if len(parts) == 2:
                return parts[0], float(parts[1]), unit
                
        except (ValueError, KeyError, IndexError, AttributeError):
            _itk_log.exception("Handled exception in parse_header_for_element_isotope_and_unit")
        return None

    def plot_count_vs_time(self, selected_row=None, selected_col=None):
        """
        Plot count vs time data with proper isotope labels.
        
        Args:
            selected_row: Row index in table, if None uses combo box selection
            selected_col: Column index in table, if None uses combo box selection
        """
        if not self.data or not self.selected_isotopes:
            return

        self.count_vs_time_widget.clear_plot()

        if selected_row is not None and selected_col is not None:
            try:
                folder = self.folder_paths[selected_row]
                data = self.data[folder]
                sample_name = data['run_info'].get("SampleName", Path(folder).name)

                run_info = data['run_info']
                
                seg = run_info["SegmentInfo"][0]
                acqtime = seg["AcquisitionPeriodNs"] * 1e-9
                accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
                dwell_time = acqtime * accumulations

                signals = data['signals']
                time_array = np.arange(len(signals)) * dwell_time
                
                element_mass_info = self.parse_header_for_element_isotope_and_unit(
                    self.table.horizontalHeaderItem(selected_col).text()
                )
                
                if element_mass_info:
                    element, mass, _ = element_mass_info
                    mass_index = np.argmin(np.abs(data['masses'] - float(mass)))
                    isotope_label = self.get_isotope_label(element, float(mass))
                    
                    counts = signals[:, mass_index]
                    
                    if self.normalize_check.currentText() == "Normalized (CPS)":
                        y_data = counts / dwell_time
                        y_label = "Count Rate [cps]"
                    else:
                        y_data = counts
                        y_label = "Counts"
                    
                    self.count_vs_time_widget.update_plot(time_array, {isotope_label: y_data})
                    self.count_vs_time_widget.setLabel('bottom', "Time [s]")
                    self.count_vs_time_widget.setLabel('left', y_label)
                    self.count_vs_time_widget.setTitle(f"{isotope_label} - {sample_name}")
                    isotope_key_ctx = f"{element}-{mass:.4f}"
                    self._restore_time_exclusions(folder, isotope_key_ctx)
                    
                    for i in range(self.sample_combo.count()):
                        if self.sample_combo.itemData(i) == folder:
                            self.sample_combo.blockSignals(True)
                            self.sample_combo.setCurrentIndex(i)
                            self.sample_combo.blockSignals(False)
                            break
                    
                    isotope_key = f"{element}-{mass:.4f}"
                    for i in range(self.plot_isotope_combo.count()):
                        if self.plot_isotope_combo.itemData(i) == isotope_key:
                            self.plot_isotope_combo.blockSignals(True)
                            self.plot_isotope_combo.setCurrentIndex(i)
                            self.plot_isotope_combo.blockSignals(False)
                            break
                else:
                    self.count_vs_time_widget.setTitle("Count vs Time - Invalid column selection")
            except Exception as e:
                _itk_log.exception("Handled exception in plot_count_vs_time")
                _itk_log.error(f"Error plotting count vs time: {e!s}")
                self.count_vs_time_widget.setTitle("Count vs Time - Error in plotting")
        else:
            self.count_vs_time_widget.setTitle("Count vs Time - No cell selected")

        
    def on_table_cell_clicked(self, row, col):
        """
        Handle table cell click events.
        
        Args:
            row: Row index that was clicked
            col: Column index that was clicked
        """
        if col > 0:
            self.last_selected_row = row
            self.last_selected_col = col
            self.plot_count_vs_time(row, col)
            
    @busy_while("Calculating the calibration", own_progress=True, delay=0.4)
    def calculate_calibration(self):
        """
        Calculate calibration with proper isotope matching.
        
        Processes concentration data from table, performs calibration calculations
        for all methods (including manual), and updates results display.
        """
        if not self.selected_isotopes or not self.data:
            return

        ual = _ual()
        if ual:
            ual.log_action('ANALYSIS', 'Ionic calibration calculation started',
                           {'isotope_count': sum(len(v) for v in self.selected_isotopes.values()),
                            'sample_count': len(self.folder_paths),
                            'unit': self.unit_combo.currentText()})

        current_folders = set(self.folder_paths)
        pruned = {}
        for k, excl in self.excluded_points.items():
            kept = {f for f in excl if f in current_folders}
            if kept:
                pruned[k] = kept
        self.excluded_points = pruned

        progress = QProgressDialog("Calculating calibration...", None, 0, 100, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(500)
        progress.setValue(0)
        QApplication.processEvents()

        concentrations = {}
        current_unit = self.unit_combo.currentText()
        
        column_to_isotope = {}
        for col in range(1, self.table.columnCount()):
            header_item = self.table.horizontalHeaderItem(col)
            isotope_key = header_item.data(Qt.ItemDataRole.UserRole)
            if isotope_key:
                column_to_isotope[col] = isotope_key
        
        progress.setValue(10)
        QApplication.processEvents()
        
        for i in range(self.table.rowCount()):
            folder = self.folder_paths[i]
            concentrations[folder] = {}
            
            for col, isotope_key in column_to_isotope.items():
                try:
                    item = self.table.item(i, col)
                    if item is None:
                        continue
                    
                    value = item.text()
                    
                    try:
                        displayed_conc = float(value)
                    except ValueError:
                        _itk_log.exception("Handled exception in calculate_calibration")
                        continue
                    
                    if displayed_conc != -1:
                        base_conc = self.convert_concentration(displayed_conc, current_unit, self.base_unit)
                        concentrations[folder][isotope_key] = base_conc
                        
                except Exception as e:
                    QMessageBox.warning(self, "Error", 
                        f"Invalid concentration for {folder}, {isotope_key}: {e!s}")
                    progress.cancel()
                    return
        
        progress.setValue(30)
        QApplication.processEvents()

        # ── Single-point calibration check ────────────────────────────────────
        single_point_labels = []
        for element, isotopes in self.selected_isotopes.items():
            for isotope in isotopes:
                isotope_key = f"{element}-{isotope:.4f}"
                n_valid = sum(
                    1 for folder in self.folder_paths
                    if isotope_key in concentrations.get(folder, {})
                )
                if n_valid == 1:
                    single_point_labels.append(
                        self.get_isotope_label(element, isotope)
                    )

        if single_point_labels:
            progress.close()
            n = len(single_point_labels)
            noun = "isotope has" if n == 1 else "isotopes have"
            inline_list = ",&nbsp; ".join(single_point_labels)

            dlg = QMessageBox(self)
            dlg.setWindowTitle("Single-Point Calibration Detected")
            dlg.setIcon(QMessageBox.Icon.Information)
            dlg.setText(
                f"<b>{n} {noun} only 1 calibration point:</b><br>"
                f"<span style='font-family:monospace;'>{inline_list}</span>"
            )
            dlg.setInformativeText(
                "With a single standard, only <b>Force Through Zero</b> is "
                "mathematically possible (slope = signal ÷ concentration, "
                "intercept = 0). Simple linear and Weighted fits will mirror "
                "the Force Through Zero result for these isotopes.<br><br>"
                "You can go back and add another calibration standard, "
                "or continue with the single-point Force Through Zero calibration."
            )
            btn_add = dlg.addButton(
                "Add More Points", QMessageBox.ButtonRole.RejectRole
            )
            btn_ftz = dlg.addButton(
                "Continue with Force Through Zero",
                QMessageBox.ButtonRole.AcceptRole,
            )
            dlg.setDefaultButton(btn_add)
            dlg.exec()
            release_window(dlg)

            if dlg.clickedButton() is btn_add:
                return

            progress = QProgressDialog("Calculating calibration...", None, 0, 100, self)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.setValue(30)
            QApplication.processEvents()

        try:
            self.calibration_results = self.perform_calibration(concentrations, progress)
        except Exception as e:
            QMessageBox.critical(self, "Calculation Error", 
                                 f"Failed to calculate calibration: {e!s}")
            progress.cancel()
            return
        
        progress.setValue(90)
        QApplication.processEvents()
        
        self.update_calibration_with_overrides()
        
        current_method = self.calibration_method_combo.currentText()
        for isotope_key in self.calibration_results:
            if isotope_key not in self.isotope_method_preferences:
                if isotope_key in self.sensitivity_overrides:
                    self.isotope_method_preferences[isotope_key] = 'Manual'
                else:
                    self.isotope_method_preferences[isotope_key] = current_method
        
        self.update_results_table()
        
        if self.element_isotope_combo.currentText():
            self.display_selected_calibration(self.element_isotope_combo.currentText())
            
        for isotope_key, data in self.calibration_results.items():
            if isotope_key not in self.isotope_method_preferences:
                if isotope_key in self.sensitivity_overrides:
                    self.isotope_method_preferences[isotope_key] = 'Manual'
                else:
                    r_squared_values = {
                        'zero': data.get('zero', {}).get('r_squared', 0),
                        'simple': data.get('simple', {}).get('r_squared', 0),
                        'weighted': data.get('weighted', {}).get('r_squared', 0)
                    }
                    
                    best_method = max(r_squared_values, key=r_squared_values.get)
                    best_method_display = {
                        'zero': 'Force through zero',
                        'simple': 'Simple linear',
                        'weighted': 'Weighted'
                    }[best_method]
                    
                    self.isotope_method_preferences[isotope_key] = best_method_display
        
        self.data_modified = True
        self.save_action.setEnabled(True)
        
        self.calibration_completed.emit("Ionic Calibration", {
            "results": self.calibration_results,
            "method_preferences": self.isotope_method_preferences
        })

        ual = _ual()
        if ual:
            ual.log_action('ANALYSIS', 'Ionic calibration completed',
                           {'isotopes_computed': len(self.calibration_results),
                            'method': self.calibration_method_combo.currentText()})

        progress.setValue(100)
        self.statusBar.showMessage("Calibration complete", 3000)
        try:
            self.run_checks(record_history=True)
        except Exception:
            _itk_log.exception("Calibration checks failed")
        
        self.tab_widget.setCurrentIndex(2)

    def get_table_data(self):
        """
        Get table data with both display and internal formats.
        
        Returns:
            Dictionary containing table_data (list of rows) and header_internal_data
            (mapping of column indices to internal isotope keys)
        """
        table_data = []
        header_internal_data = {}
        
        headers = []
        for col in range(self.table.columnCount()):
            header_item = self.table.horizontalHeaderItem(col)
            if header_item:
                headers.append(header_item.text())
                internal_data = header_item.data(Qt.ItemDataRole.UserRole)
                if internal_data:
                    header_internal_data[col] = internal_data
        
        table_data.append(headers)
        
        for row in range(self.table.rowCount()):
            row_data = []
            for col in range(self.table.columnCount()):
                item = self.table.item(row, col)
                row_data.append(item.text() if item else "")
            table_data.append(row_data)
        
        return {
            'table_data': table_data,
            'header_internal_data': header_internal_data
        }

    def set_table_data(self, data):
        """
        Set table data restoring both formats.
        
        Args:
            data: Dictionary containing table_data and header_internal_data
        """
        if not data:
            return
            
        table_data = data.get('table_data', [])
        header_internal_data = data.get('header_internal_data', {})
        
        if not table_data:
            return
            
        rows = len(table_data)
        cols = len(table_data[0])
        
        self.table.setRowCount(rows - 1)
        self.table.setColumnCount(cols)
        
        for col in range(cols):
            header_text = table_data[0][col]
            header_item = QTableWidgetItem(header_text)
            
            if str(col) in header_internal_data:
                header_item.setData(Qt.ItemDataRole.UserRole, header_internal_data[str(col)])
                
            self.table.setHorizontalHeaderItem(col, header_item)
        
        for row in range(1, rows):
            for col in range(cols):
                item = QTableWidgetItem(str(table_data[row][col]))
                self.table.setItem(row - 1, col, item)
                
        self.table.resizeColumnsToContents()

    def display_selected_calibration(self, selection):
        """
        Handle selection changes in combo box.
        
        Args:
            selection: Selected isotope label text
        """
        if not selection or not self.calibration_results:
            return

        current_index = self.element_isotope_combo.currentIndex()
        if current_index >= 0:
            internal_key = self.element_isotope_combo.itemData(current_index)
            if internal_key and internal_key in self.calibration_results:
                if internal_key in self.isotope_method_preferences:
                    self.calibration_method_combo.blockSignals(True)
                    self.calibration_method_combo.setCurrentText(self.isotope_method_preferences[internal_key])
                    self.calibration_method_combo.blockSignals(False)
                
                element, mass = internal_key.split('-')
                self.display_calibration(element, float(mass))
            
    def update_calibration_display(self):
        """
        Update the calibration display when method is changed and save preference.
        
        Updates display to show selected method and saves the preference for
        the current isotope.
        """
        current_index = self.element_isotope_combo.currentIndex()
        if current_index >= 0:
            internal_key = self.element_isotope_combo.itemData(current_index)
            if internal_key:
                selected_method = self.calibration_method_combo.currentText()
                self.isotope_method_preferences[internal_key] = selected_method

                if (selected_method == 'Manual'
                        and internal_key not in self.sensitivity_overrides
                        and internal_key in self.calibration_results):
                    self.apply_manual_slope(
                        internal_key, self._seed_slope(internal_key), refresh=False)
                    self._sync_sensitivity_row(internal_key)

                self.method_preference_changed.emit(self.isotope_method_preferences)

                element, mass = internal_key.split('-')
                self.display_calibration(element, float(mass))

    def display_calibration(self, element, isotope):
        """
        Display calibration data with original isotope labels.
        
        Args:
            element: Element symbol
            isotope: Isotope mass value
        """
        if not self.calibration_results:
            return

        current_unit = self.unit_combo.currentText()
        isotope_key = f"{element}-{isotope:.4f}"
        data = self.calibration_results.get(isotope_key)

        if data:
            method_map = {
                'Force through zero': 'zero',
                'Simple linear': 'simple',
                'Weighted': 'weighted',
                'Manual': 'manual'
            }
            selected_method = method_map[self.calibration_method_combo.currentText()]
            
            method_data = data.get(selected_method, {})
            
            if not method_data:
                return

            x_values = [self.convert_concentration(x, self.base_unit, current_unit) for x in data.get('x', [])]
            
            isotope_label = self.get_isotope_label(element, isotope)

            folders_for_isotope = data.get('folders', [])
            excluded_folders = self.excluded_points.get(isotope_key, set())
            excluded_indices = {
                i for i, f in enumerate(folders_for_isotope)
                if f in excluded_folders
            }

            folder_names = [
                Path(f).name for f in folders_for_isotope
            ] if folders_for_isotope else []

            fit_stats = {
                'slope': method_data.get('slope', 0.0),
                'intercept': method_data.get('intercept', 0.0),
                'r_squared': method_data.get('r_squared', 0.0),
            }

            included_mask = [
                f not in excluded_folders for f in folders_for_isotope
            ] if folders_for_isotope else [True] * len(data.get('y', []))
            outlier_indices = compute_outlier_indices(
                data.get('y', []),
                method_data.get('y_fit', []),
                included_mask,
            )
            self._outlier_indices_by_isotope[isotope_key] = outlier_indices

            self.calibration_widget.update_plot(
                x_data=x_values,
                y_data=data.get('y', []),
                y_std=data.get('y_std', []),
                method=selected_method,
                y_fit=method_data.get('y_fit', []),
                key=isotope_label,
                excluded_indices=excluded_indices,
                folder_names=folder_names,
                fit_stats=fit_stats,
                outlier_indices=outlier_indices,
                unit_label=current_unit,
            )

            self.calibration_widget.setLabel('bottom', f"Concentration [{current_unit}]")
            self.calibration_widget.setLabel('left', "Signal [cps]")
            title = f"Calibration Results for {isotope_label} ({self.calibration_method_combo.currentText()})"
            self.calibration_widget.setTitle(title)

            self._update_exclusion_status_label(isotope_key,
                                                len(folders_for_isotope))

            self._sync_manual_slope_input(isotope_key, data, current_unit)

            self.update_results_table_with_method(isotope_key, data, current_unit)
                    
    def convert_concentration(self, value, from_unit, to_unit):
        """Convert concentration between different units.

        Args:
            value: Concentration value to convert
            from_unit: Source unit (ppb, ppm, ppt)
            to_unit: Target unit (ppb, ppm, ppt)
        """
        if from_unit == to_unit:
            return value
            
        base_value = value / self.concentration_units[from_unit]
        return base_value * self.concentration_units[to_unit]

    def update_concentration_unit(self, new_unit):
        """
        Update concentration values when unit is changed.
        
        Args:
            new_unit: New concentration unit to use
        """
        if not hasattr(self, 'current_unit'):
            self.current_unit = new_unit
            return

        old_unit = self.current_unit
        self.current_unit = new_unit
        ual = _ual()
        if ual:
            ual.log_action('PARAMETER_CHANGE', f'Concentration unit: {old_unit} → {new_unit}',
                           {'old_unit': old_unit, 'new_unit': new_unit})

        self.ignore_item_changed = True
        try:
            for col in range(1, self.table.columnCount()):
                header = self.table.horizontalHeaderItem(col).text()
                element_isotope = header.split('[')[0].strip()
                new_header = f"{element_isotope} [{new_unit}]"
                self.table.setHorizontalHeaderItem(col, QTableWidgetItem(new_header))

                for row in range(self.table.rowCount()):
                    item = self.table.item(row, col)
                    if item and item.text():
                        try:
                            old_value = float(item.text())
                            new_value = self.convert_concentration(old_value, old_unit, new_unit)
                            self.table.setItem(row, col, QTableWidgetItem(f"{new_value:.4g}"))
                        except ValueError:
                            _itk_log.exception("Handled exception in update_concentration_unit")
                            continue
        finally:
            self.ignore_item_changed = False

        self.calculate_calibration()
        self.update_results_table()
        
    def update_results_table(self):
        """
        Update the results table with calibration results for all methods.
        
        Displays all calibration methods for all isotopes, highlighting the
        preferred method for each isotope.
        """
        self.results_table.setSortingEnabled(False)
        self.results_table.setRowCount(0)
        
        if not self.calibration_results:
            return
            
        unit = self.unit_combo.currentText()
        
        row = 0
        method_display = {
            'zero': 'Force through zero',
            'simple': 'Simple linear',
            'weighted': 'Weighted',
            'manual': 'Manual'
        }
        
        for isotope_key, data in self.calibration_results.items():
            element, mass = isotope_key.split('-')
            isotope_label = self.get_isotope_label(element, float(mass))
            
            for method_key, method_name in method_display.items():
                if method_key in data:
                    method_data = data[method_key]
                    
                    self.results_table.insertRow(row)
                    self.results_table.setItem(row, 0, QTableWidgetItem(isotope_label))
                    self.results_table.setItem(row, 1, QTableWidgetItem(method_name))
                    self.results_table.setItem(row, 2, QTableWidgetItem(f"{method_data.get('slope', 0):.2e} cps/{unit}"))
                    self.results_table.setItem(row, 3, QTableWidgetItem(f"{method_data.get('intercept', 0):.2e} cps"))
                    self.results_table.setItem(row, 4, QTableWidgetItem(f"{method_data.get('bec', 0):.2e} {unit}"))
                    self.results_table.setItem(row, 5, QTableWidgetItem(_r2_text(method_data.get('r_squared', 0), 4)))
                    self.results_table.setItem(row, 6, QTableWidgetItem(
                        f"{data.get('density', 'N/A'):.4f}" if isinstance(data.get('density'), (int, float)) else str(data.get('density', 'N/A'))
                    ))
                    self.results_table.setItem(row, 7, QTableWidgetItem(f"{method_data.get('lod', 0):.2e} {unit}"))
                    self.results_table.setItem(row, 8, QTableWidgetItem(f"{method_data.get('loq', 0):.2e} {unit}"))
                    
                    if isotope_key in self.isotope_method_preferences:
                        preferred_method = self.isotope_method_preferences[isotope_key]
                        if method_name == preferred_method:
                            status = getattr(self, "_status_colors", None) or _build_ionic_status_colors(theme.palette)
                            if method_name == 'Manual':
                                color = status["manual"]
                            else:
                                color = status["selected"]
                            
                            for col in range(9):
                                item = self.results_table.item(row, col)
                                if item:
                                    item.setBackground(QBrush(color))
                                    item.setForeground(QBrush(status["text"]))
                    
                    row += 1
        
        self.results_table.setSortingEnabled(True)
            
    def update_results_table_with_method(self, isotope_key, data, unit):
        """
        Update results table with original isotope labels.
        
        Args:
            isotope_key: Element identifier string
            data: Calibration data dictionary
            unit: Concentration unit for display
        """
        method_map = {
            'Force through zero': 'zero',
            'Simple linear': 'simple',
            'Weighted': 'weighted',
            'Manual': 'manual'
        }
        selected_method = method_map[self.calibration_method_combo.currentText()]
        
        method_data = data.get(selected_method, {})

        self.results_table.setRowCount(1)
        
        element, mass = isotope_key.split('-')
        isotope_label = self.get_isotope_label(element, float(mass))
        
        self.results_table.setItem(0, 0, QTableWidgetItem(isotope_label))
        self.results_table.setItem(0, 1, QTableWidgetItem(self.calibration_method_combo.currentText()))
        self.results_table.setItem(0, 2, QTableWidgetItem(f"{method_data.get('slope', 0):.6e} cps/{unit}"))
        self.results_table.setItem(0, 3, QTableWidgetItem(f"{method_data.get('intercept', 0):.6e} cps"))
        self.results_table.setItem(0, 4, QTableWidgetItem(f"{method_data.get('bec', 0):.6e} {unit}"))
        self.results_table.setItem(0, 5, QTableWidgetItem(_r2_text(method_data.get('r_squared', 0), 6)))
        self.results_table.setItem(0, 6, QTableWidgetItem(f"{data.get('density', 'N/A'):.4f}" if isinstance(data.get('density'), (int, float)) else str(data.get('density', 'N/A'))))
        self.results_table.setItem(0, 7, QTableWidgetItem(f"{method_data.get('lod', 0):.6e} {unit}"))
        self.results_table.setItem(0, 8, QTableWidgetItem(f"{method_data.get('loq', 0):.6e} {unit}"))

    def get_isotope_label(self, element, mass):
        """
        Get the isotope label directly from the isotope data.
        
        Args:
            element: Element symbol
            mass: Isotope mass value
            
        Returns:
            Isotope label string (e.g., "65Cu")
        """
        element_data = next((e for e in self.periodic_table.get_elements() 
                            if e['symbol'] == element), None)
        if element_data:
            isotope_data = next((iso for iso in element_data['isotopes'] 
                            if isinstance(iso, dict) and 
                            abs(iso['mass'] - float(mass)) < 0.001), None)
            if isotope_data and 'label' in isotope_data:
                return isotope_data['label']
        return f"{element}-{mass:.4f}" 

    def element_selected(self, element):
        """
        Placeholder for element selection signal handler.
        
        Args:
            element: Selected element data
        """

    def refit_isotope(self, isotope_key):
        """Re-run the three fits for a single isotope using the current
        exclusion set. Called after every exclusion toggle.

        Returns True on success, False if the fit couldn't be performed
        (e.g. fewer than 2 points would remain included).
        """
        import numpy as np
        data = self.calibration_results.get(isotope_key)
        if not data:
            return False

        x     = np.asarray(data.get('x', []),     dtype=float)
        y     = np.asarray(data.get('y_raw', data.get('y', [])),     dtype=float)
        y_std = np.asarray(data.get('y_std_raw', data.get('y_std', [])), dtype=float)
        folders = data.get('folders', [])

        if len(x) == 0 or not folders:
            return False

        excluded_folders = self.excluded_points.get(isotope_key, set())
        included_mask = np.array(
            [f not in excluded_folders for f in folders])

        density = data.get('density', 'N/A')

        new_result = self._fit_with_drift(x, y, y_std, included_mask, density)
        if new_result is None:
            return False

        new_result['folders'] = list(folders)
        new_result['excluded_folders'] = sorted(excluded_folders)
        self.calibration_results[isotope_key] = new_result
        self.data_modified = True
        if hasattr(self, 'save_action'):
            self.save_action.setEnabled(True)
        return True

    # ------------------------------------------------------------------ #
    # Slots wired to the CalibrationPlotWidget signals
    # ------------------------------------------------------------------ #
    def on_calibration_point_exclusion_toggled(self, index):
        """Toggle exclusion of the clicked point for the current isotope,
        refit, and redraw.
        """
        current_index = self.element_isotope_combo.currentIndex()
        if current_index < 0:
            return
        isotope_key = self.element_isotope_combo.itemData(current_index)
        if not isotope_key or isotope_key not in self.calibration_results:
            return

        data = self.calibration_results[isotope_key]
        folders = data.get('folders', [])
        if index < 0 or index >= len(folders):
            return

        folder_path = folders[index]
        excluded = self.excluded_points.setdefault(isotope_key, set())

        if folder_path in excluded:
            excluded.discard(folder_path)
        else:
            remaining = sum(
                1 for f in folders
                if f not in excluded and f != folder_path
            )
            if remaining < 2:
                self.statusBar.showMessage(
                    "Cannot exclude: a fit needs at least 2 included points.",
                    4000)
                return
            excluded.add(folder_path)

        if not self.refit_isotope(isotope_key):
            if folder_path in excluded:
                excluded.discard(folder_path)
            else:
                excluded.add(folder_path)
            self.statusBar.showMessage("Refit failed; exclusion not applied.",
                                       4000)
            return

        element, mass = isotope_key.split('-')
        self.display_calibration(element, float(mass))
        self.update_results_table()

    # ------------------------------------------------------------------ #
    # Toolbar handlers — reset exclusions
    # ------------------------------------------------------------------ #
    def reset_current_isotope_exclusions(self):
        """Clear all exclusions for the currently-displayed isotope and refit."""
        current_index = self.element_isotope_combo.currentIndex()
        if current_index < 0:
            return
        isotope_key = self.element_isotope_combo.itemData(current_index)
        if not isotope_key:
            return
        if not self.excluded_points.get(isotope_key):
            self.statusBar.showMessage("No exclusions to reset.", 2000)
            return

        self.excluded_points[isotope_key] = set()
        if self.refit_isotope(isotope_key):
            element, mass = isotope_key.split('-')
            self.display_calibration(element, float(mass))
            self.update_results_table()
            self.statusBar.showMessage(
                f"Reset exclusions for {self.get_isotope_label(element, float(mass))}",
                3000)

    def _update_exclusion_status_label(self, isotope_key, total_points):
        """Refresh the small status label next to the plot controls."""
        if not hasattr(self, 'exclusion_status_label'):
            return
        excluded = self.excluded_points.get(isotope_key, set())
        n = len(excluded)
        if n == 0:
            self.exclusion_status_label.setText(
                f"{total_points} points  (click a point to exclude it)"
                if total_points else ""
            )
        else:
            self.exclusion_status_label.setText(
                f"{n}/{total_points} excluded  (click to toggle)"
            )

    def _set_manual_slope_controls_visible(self, visible: bool):
        """Show or hide the inline manual-slope input + Match-fit button.
        Args:
            visible (bool): Whether the item is visible.
        """
        for w in ('manual_slope_label', 'manual_slope_input',
                  'manual_match_btn'):
            widget = getattr(self, w, None)
            if widget is not None:
                widget.setVisible(visible)

    def _sync_manual_slope_input(self, isotope_key, data, current_unit):
        """Populate the inline slope input for the currently-displayed
        isotope. Called from display_calibration at every refresh.

        The input is shown only when the active method is Manual. Its
        value is read from self.sensitivity_overrides when available,
        otherwise seeded from the Simple-linear fit.
        """
        is_manual = (self.calibration_method_combo.currentText() == 'Manual')
        self._set_manual_slope_controls_visible(is_manual)
        if not is_manual:
            return

        if isotope_key in self.sensitivity_overrides:
            slope = float(self.sensitivity_overrides[isotope_key].get(
                'slope', 10.0))
        else:
            simple = data.get('simple', {}) if data else {}
            slope = float(simple.get('slope', 10.0))
            if slope <= 0:
                slope = 10.0

        self.manual_slope_input.setSuffix(f" cps/{current_unit}")

        self.manual_slope_input.blockSignals(True)
        self.manual_slope_input.setValue(slope)
        self.manual_slope_input.blockSignals(False)

    def on_manual_match_fit(self):
        """Copy the Simple-linear slope into the manual input for the
        current isotope, then apply it as the manual value.
        """
        current_index = self.element_isotope_combo.currentIndex()
        if current_index < 0:
            return
        isotope_key = self.element_isotope_combo.itemData(current_index)
        if not isotope_key or isotope_key not in self.calibration_results:
            return
        simple_slope = float(
            self.calibration_results[isotope_key]
            .get('simple', {}).get('slope', 0.0)
        )
        if simple_slope <= 0:
            self.statusBar.showMessage(
                "No Simple-linear slope available to copy.", 3000)
            return
        self.manual_slope_input.blockSignals(True)
        self.manual_slope_input.setValue(simple_slope)
        self.manual_slope_input.blockSignals(False)
        self.on_manual_slope_changed()

    def on_manual_slope_changed(self):
        """Apply the inline manual slope to the isotope shown on the
        Calibration Results tab, then redraw the plot and the tables.
        """
        if not hasattr(self, 'calibration_method_combo'):
            return
        if self.calibration_method_combo.currentText() != 'Manual':
            return

        current_index = self.element_isotope_combo.currentIndex()
        if current_index < 0:
            return
        isotope_key = self.element_isotope_combo.itemData(current_index)
        if not isotope_key or isotope_key not in self.calibration_results:
            return

        if self.apply_manual_slope(isotope_key, float(self.manual_slope_input.value()), refresh=False):
            self._sync_sensitivity_row(isotope_key)
            element, mass = isotope_key.split('-')
            self.display_calibration(element, float(mass))
            self.update_results_table()
            self.method_preference_changed.emit(self.isotope_method_preferences)

    # ------------------------------------------------------------------ #
    # Isotope navigation (Ctrl+Left / Ctrl+Right)
    # ------------------------------------------------------------------ #
    def next_isotope(self):
        count = self.element_isotope_combo.count()
        if count == 0:
            return

        if self.tab_widget.currentWidget() is not self.calibration_tab:
            return
        idx = (self.element_isotope_combo.currentIndex() + 1) % count
        self.element_isotope_combo.setCurrentIndex(idx)

    def prev_isotope(self):
        count = self.element_isotope_combo.count()
        if count == 0:
            return
        if self.tab_widget.currentWidget() is not self.calibration_tab:
            return
        idx = (self.element_isotope_combo.currentIndex() - 1) % count
        self.element_isotope_combo.setCurrentIndex(idx)


    def perform_calibration(self, concentrations, progress=None):
        """
        Orchestrate calibration calculations for all selected isotopes.
    
        For each isotope, assembles (x, y, y_std) arrays from the loaded
        folders, then delegates regression and figure-of-merit calculations
        to the shared helpers in ``calibration_methods.te_common``:
    
            fit_zero()                 → Force-through-zero
            fit_simple()               → OLS linear
            fit_weighted()             → WLS linear
            compute_figures_of_merit() → LOD, LOQ, BEC
    
        Args:
            concentrations (dict): {folder: {isotope_key: concentration_ppb}}
            progress (QProgressDialog | None): Optional progress dialog.
    
        Returns:
            dict: {isotope_key: {
                    'zero':     {slope, intercept, r_squared, y_fit, lod, loq, bec},
                    'simple':   {…},
                    'weighted': {…},
                    'x':        list[float],
                    'y':        list[float],
                    'y_std':    list[float],
                    'density':  float | str,
                }}
        """
        import numpy as np
        from PySide6.QtWidgets import QApplication
    
        results = {}
    
        first_folder_data = next(iter(self.data.values()))
        reference_masses  = first_folder_data['masses']
    
        isotope_indices = {}
        for element, isotopes in self.selected_isotopes.items():
            for isotope in isotopes:
                key = f"{element}-{isotope:.4f}"
                isotope_indices[key] = int(np.argmin(np.abs(reference_masses - isotope)))
    
        total_isotopes  = sum(len(v) for v in self.selected_isotopes.values())
        isotope_count   = 0
    
        for element, isotopes in self.selected_isotopes.items():
            for isotope in isotopes:
                isotope_key = f"{element}-{isotope:.4f}"
                with log_context(isotope=isotope_key):
                    mass_index  = isotope_indices[isotope_key]
    
                    # ── Progress update ───────────────────────────────────────────
                    if progress:
                        isotope_count += 1
                        progress.setValue(30 + int(60 * isotope_count / total_isotopes))
                        progress.setLabelText(
                            f"Calculating: {self.get_isotope_label(element, isotope)}"
                        )
                        QApplication.processEvents()
    
                    x_list, y_list, y_std_list = [], [], []
                    folders_list = []
    
                    for folder, folder_data in self.data.items():
                        if isotope_key not in concentrations.get(folder, {}):
                            continue
    
                        conc = concentrations[folder][isotope_key]
                        if conc == -1:
                            continue
    
                        run_info      = folder_data['run_info']
                        acq_ns        = run_info["SegmentInfo"][0]["AcquisitionPeriodNs"]
                        dwell_time    = (acq_ns * 1e-9
                                        * run_info["NumAccumulations1"]
                                        * run_info["NumAccumulations2"])
    
                        local_masses = folder_data['masses']
                        local_idx    = int(np.argmin(np.abs(local_masses - isotope)))
    
                        counts = folder_data['signals'][:, local_idx]
                        cps    = counts / dwell_time

         
                        time_values = np.arange(len(cps)) * dwell_time
                        time_mask   = np.ones(len(cps), dtype=bool)
                        for lo, hi in self._time_exclusions_element.get(
                                (folder, isotope_key), []):
                            time_mask &= ~((time_values >= lo) & (time_values <= hi))
                        for lo, hi in self._time_exclusions_sample.get(folder, []):
                            time_mask &= ~((time_values >= lo) & (time_values <= hi))

              
                        if not time_mask.any():
                            continue

                        cps_for_stats = cps[time_mask]

                        x_list.append(conc)
                        y_list.append(float(np.mean(cps_for_stats)))
                        y_std_list.append(float(np.std(cps_for_stats)))
                        folders_list.append(folder)
    
                    if len(x_list) == 0:
                        continue

                    # ── Element density from periodic table ───────────────────────
                    element_data = next(
                        (e for e in self.periodic_table.get_elements()
                        if e['symbol'] == element),
                        None
                    )
                    density = element_data['density'] if element_data else 'N/A'

                    if len(x_list) == 1:
           
                        x1 = np.array(x_list)
                        y1 = np.array(y_list)
                        s1 = np.array(y_std_list)
                        f_zero = fit_zero(x1, y1)
                        fom = compute_figures_of_merit(
                            f_zero["slope"], 0.0, float(s1[0])
                        )
                        y_fit = (f_zero["slope"] * x1).tolist()

                        shared = {
                            'slope':     f_zero["slope"],
                            'intercept': 0.0,
                            'r_squared': 1.0,
                            'y_fit':     y_fit,
                            **fom,
                        }
                        results[isotope_key] = {
                            'zero':             shared.copy(),
                            'simple':           shared.copy(),
                            'weighted':         shared.copy(),
                            'x':                x1.tolist(),
                            'y':                y1.tolist(),
                            'y_std':            s1.tolist(),
                            'density':          density,
                            'folders':          list(folders_list),
                            'excluded_folders': [],
                            'single_point':     True,
                        }
                        continue

                    x     = np.array(x_list)
                    y     = np.array(y_list)
                    y_std = np.array(y_std_list)


                    excluded_folders = self.excluded_points.get(isotope_key, set())
                    included_mask = np.array(
                        [f not in excluded_folders for f in folders_list])

                    isotope_result = self._fit_with_drift(
                        x, y, y_std, included_mask, density)
                    if isotope_result is None:
        
                        continue
                    isotope_result['folders'] = list(folders_list)
           
                    isotope_result['excluded_folders'] = sorted(excluded_folders)
                    results[isotope_key] = isotope_result

        return results

    def load_folders(self):
        """
        Load folders or CSV files for calibration with improved dialog structure.
        
        Displays dialog allowing user to choose between NU folders (with run.info),
        data files (CSV, TXT, Excel formats), or TOFWERK .h5 files. New samples
        are added to the ones already loaded; samples are removed with the
        window's delete option. On macOS the native Open panel takes folders
        and files together; several types at once are refused with a message.
        """
        if run_native_import(
                self,
                {'nu': self.handle_folder_import,
                 'csv': self.handle_csv_import,
                 'tofwerk': self.handle_tofwerk_import},
                title="Load Calibration Data"):
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Select Data Source")
        dialog.setMinimumWidth(500)
        dialog.setMinimumHeight(400)

        dialog.setStyleSheet(base_stylesheet(theme.palette))
        layout = QVBoxLayout(dialog)
        
        instruction = QLabel("Choose your data source type:")
        instruction.setObjectName("dialogInstruction")
        layout.addWidget(instruction)

        folder_radio = QRadioButton("NU Folders (with run.info files)", dialog)
        csv_radio = QRadioButton("Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb)", dialog)
        tofwerk_radio = QRadioButton("TOFWERK Files (*.h5)", dialog)
        folder_radio.setChecked(True)
        
        radio_layout = QVBoxLayout()
        radio_layout.addWidget(folder_radio)
        radio_layout.addWidget(csv_radio)
        radio_layout.addWidget(tofwerk_radio)
        layout.addLayout(radio_layout)

        folder_desc = QLabel("• Select folders containing NU instrument data with run.info files\n• Supports multiple folders for batch processing\n• A run folder holding several sample folders loads each sample\n• ⚠️ Mass ranges must match main analysis")
        folder_desc.setObjectName("helpMuted")
        
        csv_desc = QLabel("• Select Data Files with mass spectrometry data\n• Configure column mappings and time settings\n• ✅ No mass range validation required")
        csv_desc.setObjectName("helpMuted")
        
        tofwerk_desc = QLabel("• Select TOFWERK .h5 files from TofDAQ acquisitions\n• Supports multiple files for batch processing\n• ✅ No mass range validation required")
        tofwerk_desc.setObjectName("helpMuted")
        
        layout.addWidget(folder_desc)
        layout.addWidget(csv_desc)
        layout.addWidget(tofwerk_desc)
        layout.addStretch()

        button_box = QHBoxLayout()
        ok_button = QPushButton("Continue", dialog)
        ok_button.setObjectName("primaryBtn")
        cancel_button = QPushButton("Cancel", dialog)
        cancel_button.setObjectName("secondaryBtn")

        button_box.addStretch()
        button_box.addWidget(ok_button)
        button_box.addWidget(cancel_button)
        layout.addLayout(button_box)

        ok_button.clicked.connect(dialog.accept)
        cancel_button.clicked.connect(dialog.reject)

        result = dialog.exec()
        release_window(dialog)
        if result == QDialog.Accepted:
            if folder_radio.isChecked():
                ual = _ual()
                if ual:
                    ual.log_action('FILE_OP', 'Load Folders — NU folders selected')
                self.select_nu_folders()
            elif csv_radio.isChecked():
                ual = _ual()
                if ual:
                    ual.log_action('FILE_OP', 'Load Folders — CSV/data files selected')
                self.select_data_files()
            else:
                ual = _ual()
                if ual:
                    ual.log_action('FILE_OP', 'Load Folders — TOFWERK .h5 files selected')
                self.select_tofwerk_files()
                
    def _start_load(self):
        """Prepare a load that adds new samples to the ones already loaded.

        Returns:
            set: Paths already loaded, which the load skips.
        """
        self.all_masses = set(self.all_masses or [])
        return set(self.folder_paths)

    def select_tofwerk_files(self):
        """
        Handle TOFWERK .h5 file selection for calibration.
        
        Opens file dialog for selecting multiple TOFWERK files and initiates
        TOFWERK import process.
        """
        try:
            h5_files, _ = QFileDialog.getOpenFileNames(
                self,
                "Select TOFWERK .h5 Files for Calibration",
                "",
                "TOFWERK Files (*.h5);;All Files (*)"
            )
            
            if h5_files:
                ual = _ual()
                if ual:
                    ual.log_file_operation(
                        'OPEN', f'{len(h5_files)} TOFWERK .h5 file(s)',
                        {'source': 'TOFWERK', 'files': [str(p) for p in h5_files[:5]]})
                self.handle_tofwerk_import(h5_files)
                    
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting TOFWERK files: {e!s}")
            
    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def handle_tofwerk_import(self, h5_file_paths):
        """
        Handle TOFWERK .h5 file import for calibration.
        
        Args:
            h5_file_paths: List of .h5 file paths to import
            
        Skips mass range validation for TOFWERK files, processes files and
        updates UI accordingly.
        """
        try:
            progress = QProgressDialog("Processing TOFWERK files...", "Cancel", 0, 100, self)
            progress.setAttribute(Qt.WA_DeleteOnClose)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()
            QApplication.processEvents()
            
            kept = self._start_load()

            total_files = len(h5_file_paths)

            for i, h5_path in enumerate(h5_file_paths):
                if progress.wasCanceled():
                    return
                if h5_path in kept:
                    continue
                    
                progress.setValue(int((i / total_files) * 90))
                h5_file = Path(h5_path)
                progress.setLabelText(f"Processing {h5_file.name}...")
                QApplication.processEvents()
                
                try:
                    sample_name = h5_file.stem
                    
                    data, info, dwell_time = loading.tofwerk_loading.read_tofwerk_file(h5_path)
                    if 'mass' in info.dtype.names:
                        masses = info['mass']
                    else:
                        masses = np.array([float(label.decode() if isinstance(label, bytes) else label) 
                                        for label in info['label']])
                    
                    if hasattr(data.dtype, 'names') and data.dtype.names:
                        signals = np.column_stack([data[name] for name in data.dtype.names])
                    else:
                        signals = data
                    
                    run_info = {
                        "DataFormat": "TOFWERK",
                        "DwellTime": dwell_time,
                        "SampleName": sample_name,
                        "OriginalFile": str(h5_path),
                        "NumAccumulations1": 1,
                        "NumAccumulations2": 1,
                        "SegmentInfo": [{
                            "AcquisitionPeriodNs": dwell_time * 1e9
                        }]
                    }
                    
                    self.data[h5_path] = {
                        'masses': masses,
                        'signals': signals,
                        'run_info': run_info
                    }
                    self.folder_paths.append(h5_path)
                    self.all_masses.update(masses)
                    
                except Exception as e:
                    QMessageBox.warning(self, "Warning", 
                        f"Error loading TOFWERK file: {h5_file.name}\n{e!s}")
                    continue
            
            if self.all_masses:
                self.all_masses = sorted(list(self.all_masses))
            
            progress.setValue(95)
            progress.setLabelText("Updating interface...")
            QApplication.processEvents()
            
            self.update_table_rows()
            self.update_sample_combo()
            self.update_periodic_table()
            
            if self.selected_isotopes:
                self.update_table_columns()
                self.update_sensitivity_table()
            
            progress.setValue(100)
            progress.close()
            
            self.statusBar.showMessage(f"Successfully loaded {len(h5_file_paths)} TOFWERK files (mass validation skipped)", 5000)
            
        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(self, "TOFWERK Import Error", f"Failed to process files: {e!s}")

    def select_nu_folders(self):
        """
        Handle NU folder selection for calibration.
        
        Opens file dialog for selecting multiple folders with run.info files,
        validates and processes selected folders.
        """
        try:
            file_dialog = QFileDialog(self)
            file_dialog.setFileMode(QFileDialog.Directory)
            file_dialog.setOption(QFileDialog.DontUseNativeDialog, True)
            
            list_view = file_dialog.findChild(QListView)
            tree_view = file_dialog.findChild(QTreeView)
            
            if list_view:
                list_view.setSelectionMode(QAbstractItemView.ExtendedSelection)
            if tree_view:
                tree_view.setSelectionMode(QAbstractItemView.ExtendedSelection)
            
            result = file_dialog.exec()
            release_window(file_dialog)
            if result == QDialog.Accepted:
                selected_paths = file_dialog.selectedFiles()

                if not selected_paths:
                    return

                ual = _ual()
                if ual:
                    ual.log_file_operation(
                        'OPEN',
                        ', '.join(selected_paths[:3]) + ('…' if len(selected_paths) > 3 else ''),
                        {'source': 'NU folders', 'count': len(selected_paths)})
                selected_paths = loading.vitesse_loading.expand_nu_run_folders(selected_paths)
                self.handle_folder_import(selected_paths)
                    
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting folders: {e!s}")

    def select_data_files(self):
        """
        Handle data file selection for CSV, TXT, and Excel formats.
        
        Opens file dialog for selecting multiple data files and initiates
        CSV import process.
        """
        try:
            try:
                pass
            except ImportError:
                QMessageBox.critical(self, "Import Error", 
                    "Data file import functionality is not available. Please ensure the loading/csv package is present.")
                return
                    
            file_paths, _ = QFileDialog.getOpenFileNames(
                self,
                "Select Data Files for Calibration",
                "",
                "Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb);;CSV Files (*.csv);;Text Files (*.txt);;Excel Files (*.xls *.xlsx *.xlsm *.xlsb);;All Files (*)"
            )
            
            if file_paths:
                ual = _ual()
                if ual:
                    ual.log_file_operation(
                        'OPEN', f'{len(file_paths)} CSV/data file(s)',
                        {'source': 'CSV', 'files': [str(p) for p in file_paths[:5]]})
                self.handle_csv_import(file_paths)
                    
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting data files: {e!s}")
                    
    def handle_csv_import(self, selected_paths):
        """
        Handle CSV/Excel file import using loading.csv.
        
        Args:
            selected_paths: List of file paths to import
            
        Skips mass range validation for CSV files, processes files using
        CSV structure dialog configuration.
        """
        try:
            from loading.csv import show_csv_structure_dialog
            
            config = show_csv_structure_dialog(selected_paths, self)
            if config:
                self._import_csv(config, selected_paths)
        except Exception as e:
            QMessageBox.critical(self, "CSV Import Error", f"Failed to process files: {e!s}")

    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def _import_csv(self, config, selected_paths):
        """Read the CSV or Excel files described by the structure dialog.

        Args:
            config (dict): What the structure dialog returned.
            selected_paths (list): The files, for the status message.
        """
        try:
            progress = QProgressDialog("Processing files...", "Cancel", 0, 100, self)
            progress.setAttribute(Qt.WA_DeleteOnClose)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()
            QApplication.processEvents()
            
            kept = self._start_load()

            from loading.csv import DataProcessThread
            
            process_thread = DataProcessThread(config)
            
            process_thread.progress.connect(progress.setValue)
            process_thread.error.connect(lambda msg: QMessageBox.warning(self, "Error", msg))
            
            results = []
            process_thread.finished.connect(lambda data, run_info, time_array, sample_name, datetime: 
                                        results.append((data, run_info, time_array, sample_name, datetime)))
            
            process_thread.run()
            
            for i, (signals, run_info, time_array, sample_name, datetime) in enumerate(results):
                if progress.wasCanceled():
                    return
                    
                masses = list(signals.keys())
                signals_array = np.column_stack([signals[mass] for mass in masses])
                masses_array = np.array(masses)
                
                sample_path = f"{sample_name}"
                if sample_path in kept:
                    continue
                self.data[sample_path] = {
                    'masses': masses_array,
                    'signals': signals_array,
                    'run_info': run_info
                }
                self.folder_paths.append(sample_path)
                self.all_masses.update(masses)
            
            self.all_masses = sorted(list(self.all_masses))
            
            progress.setValue(95)
            progress.setLabelText("Updating interface...")
            QApplication.processEvents()
            
            self.update_table_rows()
            self.update_sample_combo()
            self.update_periodic_table()
            
            if self.selected_isotopes:
                self.update_table_columns()
                self.update_sensitivity_table()
            
            progress.setValue(100)
            progress.close()
            
            self.statusBar.showMessage(f"Successfully loaded {len(selected_paths)} CSV files (mass validation skipped)", 5000)
            
        except ImportError:
            QMessageBox.critical(self, "Module Error", 
                            "CSV import module not available. Please ensure loading/csv is in the project.")
        except Exception as e:
            if 'progress' in locals():
                progress.close()
            QMessageBox.critical(self, "CSV Import Error", f"Failed to process files: {e!s}")

    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def handle_folder_import(self, selected_paths):
        """
        Handle folder import with mass range validation.
        
        Args:
            selected_paths: List of folder paths to import
            
        Validates folders against parent window mass ranges, loads data from
        valid folders, and updates UI.
        """
        progress = QProgressDialog("Processing selected folders...", "Cancel", 0, 100, self)
        progress.setAttribute(Qt.WA_DeleteOnClose)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()
        QApplication.processEvents()
        
        kept = self._start_load()
        kept_paths = list(self.folder_paths)
        selected_paths = [p for p in selected_paths if p not in kept]
        if not selected_paths:
            progress.close()
            self.statusBar.showMessage("These folders are already loaded", 5000)
            return

        progress.setLabelText("Validating folders...")
        progress.setValue(10)
        QApplication.processEvents()
        
        reference_masses = None
        if kept_paths and kept_paths[0] in self.data:
            reference_masses = self.data[kept_paths[0]].get('masses')
        mass_tolerance = 0.1
        valid_folders = []
        reads = {}
        n_folders = len(selected_paths)

        for i, folder in enumerate(selected_paths):
            if progress.wasCanceled():
                return

            folder_progress = 10 + int((i / n_folders) * 80)
            progress.setValue(folder_progress)
            progress.setLabelText(
                f"Reading {Path(folder).name} ({i + 1}/{n_folders})...")
            QApplication.processEvents()

            try:
                read = run_in_background(loading.vitesse_loading.read_nu_directory, folder)
                reads[folder] = read
                masses = read[0]

                mismatch_msg = None

                parent_masses = getattr(self.parent_window, 'all_masses', None)
                if parent_masses is not None and len(parent_masses) > 0:
                    if len(masses) != len(parent_masses):
                        mismatch_msg = (
                            f"Mass count mismatch with main analysis:\n"
                            f"  • This folder: {len(masses)} masses\n"
                            f"  • Main analysis: {len(parent_masses)} masses"
                        )
                    else:
                        mass_differences = np.abs(masses - parent_masses)
                        if np.any(mass_differences > mass_tolerance):
                            different_masses = [
                                f"{m1:.4f} vs {m2:.4f}"
                                for m1, m2, diff in zip(masses, parent_masses, mass_differences)
                                if diff > mass_tolerance
                            ]
                            mismatch_msg = (
                                f"Mass value mismatch with main analysis:\n"
                                f"  • Different masses: {', '.join(different_masses)}"
                            )

                if mismatch_msg is None and reference_masses is not None:
                    if len(masses) != len(reference_masses):
                        mismatch_msg = (
                            f"Mass count mismatch between calibration folders:\n"
                            f"  • This folder: {len(masses)} masses\n"
                            f"  • First folder: {len(reference_masses)} masses"
                        )
                    else:
                        mass_differences = np.abs(masses - reference_masses)
                        if np.any(mass_differences > mass_tolerance):
                            mismatch_msg = (
                                "Mass value mismatch between calibration folders.\n"
                                "  • Folders do not share identical mass ranges."
                            )

                if mismatch_msg is not None:
                    # ── informational mismatch dialog ──────────────────────
                    progress.close()
                    dlg = QMessageBox(self)
                    dlg.setWindowTitle("Mass Mismatch Detected")
                    dlg.setIcon(QMessageBox.Icon.Information)
                    dlg.setText(
                        f"<b>A mass mismatch was detected for:</b><br>"
                        f"<code>{Path(folder).name}</code>"
                    )
                    dlg.setInformativeText(
                        mismatch_msg.replace("\n", "<br>") +
                        "<br><br>You can ignore this warning and add the folder anyway, "
                        "or skip it."
                    )
                    btn_ignore = dlg.addButton("Ignore & Add Anyway", QMessageBox.ButtonRole.AcceptRole)
                    btn_skip   = dlg.addButton("Skip Folder",         QMessageBox.ButtonRole.RejectRole)
                    dlg.setDefaultButton(btn_skip)
                    dlg.exec()
                    release_window(dlg)

                    progress = QProgressDialog("Processing selected folders...", "Cancel", 0, 100, self)
                    progress.setAttribute(Qt.WA_DeleteOnClose)
                    progress.setWindowModality(Qt.WindowModality.WindowModal)
                    progress.show()

                    if dlg.clickedButton() is btn_ignore:
                        if reference_masses is None:
                            reference_masses = masses
                        valid_folders.append(folder)
                    continue

                # ── no mismatch ────────────────────────────────────────────
                if reference_masses is None:
                    reference_masses = masses
                valid_folders.append(folder)

            except Exception as e:
                progress.close()
                QMessageBox.warning(
                    self,
                    "Folder Validation Error",
                    f"Error validating folder {folder}:\n{e!s}\n\nThis folder will be skipped."
                )
                progress = QProgressDialog("Processing selected folders...", "Cancel", 0, 100, self)
                progress.setAttribute(Qt.WA_DeleteOnClose)
                progress.setWindowModality(Qt.WindowModality.WindowModal)
                progress.show()
                continue
        
        if not valid_folders:
            progress.close()
            raise ValueError("No valid folders found after mass validation")
        
        progress.setValue(90)
        progress.setLabelText("Loading data...")
        QApplication.processEvents()

        self.folder_paths = kept_paths + valid_folders

        self.load_data(preloaded=reads)

        progress.setValue(95)
        progress.setLabelText("Updating interface...")
        QApplication.processEvents()
        
        self.update_table_rows()
        self.update_sample_combo()
        if self.plot_isotope_combo.count() > 0:
            self.update_time_plot()
        self.update_periodic_table()
        
        if self.selected_isotopes:
            self.update_table_columns()
            self.update_sensitivity_table()
        
        progress.setValue(100)
        progress.close()
        
    
    @busy_while("Reading calibration files", own_progress=True, delay=0.4)
    def load_data(self, preloaded=None):
        """
        Load data from folders or files.

        Reads mass spectrometry data from all folder/file paths using appropriate
        loading method (vitesse_loading for NU, tofwerk_loading for TOFWERK),
        updates data dictionary and all_masses set. Nu folders are read in a
        background thread so the window keeps responding.

        Args:
            preloaded (dict | None): Folder -> ``(masses, signals, run_info)``
                already read, e.g. while checking the masses, so they are not
                read a second time.
        """
        preloaded = preloaded or {}
        kept = {f: self.data[f] for f in self.folder_paths if f in (self.data or {})}
        self.data = dict(kept)
        self.all_masses = set()
        for entry in kept.values():
            self.all_masses.update(entry['masses'])

        for folder_path in self.folder_paths:
            if folder_path in kept:
                continue
            try:
                path = Path(folder_path)

                if path.is_file() and path.suffix.lower() == '.h5':
                    try:
                        if loading.tofwerk_loading.is_tofwerk_file(path):

                            data, info, dwell_time = loading.tofwerk_loading.read_tofwerk_file(path)
                
                            if 'mass' in info.dtype.names:
                                masses = info['mass']
                            else:
                                masses = np.array([float(label.decode() if isinstance(label, bytes) else label) 
                                                for label in info['label']])
  
                            if hasattr(data.dtype, 'names') and data.dtype.names:
                                signals = np.column_stack([data[name] for name in data.dtype.names])
                            else:
                                signals = data
      
                            run_info = {
                                "DataFormat": "TOFWERK",
                                "DwellTime": dwell_time,
                                "SampleName": path.stem,
                                "OriginalFile": str(path),
                                "NumAccumulations1": 1,
                                "NumAccumulations2": 1,
                                "SegmentInfo": [{
                                    "AcquisitionPeriodNs": dwell_time * 1e9
                                }]
                            }
                            
                            self.data[folder_path] = {
                                'masses': masses,
                                'signals': signals,
                                'run_info': run_info
                            }
                            self.all_masses.update(masses)
                            continue
                    except Exception as e:
                        QMessageBox.warning(self, "Error", f"Failed to load TOFWERK file {path.name}: {e!s}")
                        continue
                
                if folder_path in preloaded:
                    masses, signals, run_info = preloaded[folder_path]
                else:
                    masses, signals, run_info = run_in_background(
                        loading.vitesse_loading.read_nu_directory, folder_path)
                self.data[folder_path] = {'masses': masses, 'signals': signals, 'run_info': run_info}
                self.all_masses.update(masses)
                
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to load data from {folder_path}: {e!s}")
                
        self.all_masses = list(self.all_masses)

    def prompt_save_changes(self):
        """
        Prompt user to save changes if data is modified.
        
        Returns:
            bool: True if user wants to continue, False if user cancels
        """
        if self.data_modified:
            reply = QMessageBox.question(
                self,
                'Ionic Calibration',
                "The Ionic Calibration window has changes that are not saved "
                "in a calibration session file (.csv).\n\n"
                "Your project is not affected: when you save the project, this "
                "calibration is saved inside it.\n\n"
                "Do you also want to save a separate calibration session file?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel
            )
            if reply == QMessageBox.StandardButton.Yes:
                try:
                    self.save_session()
                    return True
                except Exception as e:
                    QMessageBox.critical(self, "Error", f"Failed to save changes: {e!s}")
                    return False
            elif reply == QMessageBox.StandardButton.Cancel:
                return False
        return True
    
    def closeEvent(self, event):
        """
        Handle window close event.
        
        Args:
            event: Close event object
        """
        if self.prompt_save_changes():
            event.accept()
        else:
            event.ignore()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    window = IonicCalibrationWindow()
    window.showMaximized()
    sys.exit(app.exec())