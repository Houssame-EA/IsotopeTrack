from __future__ import annotations
import sys
import gc
from pathlib import Path
import shiboken6

from PySide6.QtWidgets import (QApplication, QMainWindow, QPushButton, QVBoxLayout, QScrollArea,
                               QFileDialog, QProgressBar, QLabel, QHBoxLayout, QSizePolicy,
                               QTableWidget, QDialog, QMessageBox, QTableWidgetItem,
                               QRadioButton, QGroupBox, QMenu, QHeaderView, QListView, QTreeView,
                               QAbstractItemView)

from tools.mass_fraction_utils import MassFractionService, CompoundDatabase
from PySide6.QtCore import (Qt, QTimer, QParallelAnimationGroup, QPropertyAnimation, QEasingCurve, QSize, QPoint,
                            QEvent, QSettings)
from PySide6.QtGui import QGuiApplication
import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QWidget
import tools.dilution_utils
import utils.dilution
from utils.unit import units
from tools.periodic_table_utils.periodic_table_info import PeriodicTableInfo
from widget.periodic_table_widget import PeriodicTableWidget
from calibration_methods import calibration_registry
from loading.sample_reader import (
    SampleReader,
    SourceLostError,
    read_samples,
    scan_samples,
    source_is_readable,
)
from processing.peak_detection import PeakDetection
from tools.info_file import FileInfoMenu
from core.calibration.amounts import sphere_diameter
from core.model import (
    Calibration,
    Isotope,
    install_legacy_attributes,
    isotopes_by_name,
    isotopes_of,
)
from core.detection.settings import DEFAULT_SIGMA
from app import detection, sample_info
from app.amounts import update_amounts
from app.results import mean_signals
from app.calibration import (
    install_window_attributes as install_calibration_attributes,
    take_compounds,
    take_result,
    update_limits,
)
from app.saturation import SaturationFilter, install_window_attributes as install_saturation_attributes
from ui.dialogs import saturation as saturation_ui
from app.isobaric import IsobaricCorrector, install_window_attributes as install_isobaric_attributes
from ui.dialogs import calibration as calibration_ui
from ui.dialogs import isobaric as isobaric_ui
from ui.attention import set_attention
from ui.busy_lock import (
    WHILE_LOADING,
    busy,
    busy_until_done,
    busy_while,
    unless_busy,
    when_free,
)
from ui.native_picker import run_native_import
from ui.panels.detection import DetectionPanel, install_window_attributes as install_detection_attributes
from ui.panels.plots import PlotPanel, install_window_attributes as install_plot_attributes
from ui.panels.results import ResultsPanel
from ui.panels.summary import SummaryPanel
from ui.progress import each_in_background, run_in_background
from save_export.project_manager import ProjectManager
from widget.canvas_widgets import CanvasResultsDialog
from loading.SIA_manager import SingleIonDistributionManager
import qtawesome as qta
from tools.signal_selector_dialog import SignalSelectorDialog
from tools.logging_utils import logging_manager, log_user_action, set_current_window
from results.shared_plot_utils import release_window
import logging
from tools import window_glass
from tools.theme import (
    theme,
    main_window_qss,
    glass_window_qss,
    sidebar_qss,
    edge_strip_qss,
    sidebar_list_label_qss,
    sample_table_qss,
    sidebar_toggle_button_qss,
    progress_bar_qss,
    dialog_qss,
)

_itk_log = logging.getLogger("IsotopeTrack.mainwindow")


try:
    from loading.csv import CSVStructureDialog, CSVDataProcessThread, show_csv_structure_dialog
except ImportError:
    _itk_log.debug("Handled exception in <module>")
    CSVStructureDialog = None
    CSVDataProcessThread = None
    show_csv_structure_dialog = None


@install_legacy_attributes
@install_saturation_attributes
@install_isobaric_attributes
@install_calibration_attributes
@install_detection_attributes
@install_plot_attributes
class MainWindow(QMainWindow):
    _periodic_table_waiting = False
    _isotopes_waiting = None

    def __init__(self):
        """Initialize the MainWindow for IsotopeTrack application."""
        super().__init__()

        _app = QApplication.instance()
        if not hasattr(_app, '_window_counter'):
            _app._window_counter = 0
        _app._window_counter += 1
        self.window_number = _app._window_counter
        self.window_id = f"W{self.window_number}"
        set_current_window(self.window_id)

        if not hasattr(self, 'logger'):
            self.logger = logging_manager.get_logger('MainWindow')
            self.user_action_logger = logging_manager.get_user_action_logger()

        self.logger.info("MainWindow initialization starting")
        self.user_action_logger.log_action('STARTUP', 'Application started')

        self.periodic_table_info = PeriodicTableInfo()
        self.compound_db: CompoundDatabase = CompoundDatabase()

        self.unsaved_changes = False
        self.folder_paths = []
        self.current_sample = None
        self.all_masses = None
        self.average_counts = {}
        self.periodic_table_widget = None
        self.selected_isotopes = {}
        self.open_isotope = None
        self.element_mass_map = {}
        self.calibration = Calibration()
        self.saturation_filter = SaturationFilter(self)
        self.animation = None
        self.animation_group = None
        self.overlap_threshold_percentage = 75.0
        self._global_sigma = DEFAULT_SIGMA
        self._sigma_mode = 'global'
        self.sidebar_min_width = 150
        self.sidebar_max_width = 400
        try:
            _saved_w = int(QSettings("IsotopeTrack", "IsotopeTrack")
                           .value("ui/sidebar_width", 200))
        except (TypeError, ValueError):
            _itk_log.exception("Handled exception in __init__")
            _saved_w = 200
        self.sidebar_width = max(self.sidebar_min_width,
                                 min(self.sidebar_max_width, _saved_w))
        self.sidebar_visible = True
        self.csv_config = None
        self.pending_csv_processing = False
        self.current_data_source_type = None
        self._pending_csv_append_mode = False
        self.isobaric_corrector = IsobaricCorrector(self)
        self.sia_manager = SingleIonDistributionManager(self)
        self.canvas_results_dialog = None
        self.project_manager = ProjectManager(self)
        self._results_attention = False
        self._results_changed_all = False
        self._results_changed_samples = set()
        self.peak_detector = PeakDetection()
        self.transport_rate_methods = calibration_registry.default_transport_labels()

        self.mass_fraction_service = MassFractionService(self.periodic_table_info)

        self._glass_active = False
        window_glass.prepare(self)
        self.setup_window_size()
        self.create_central_widget()
        self.create_menu_bar()
        self.create_status_bar()
        theme.themeChanged.connect(self.apply_theme)
        self.apply_theme()
        units.unitsChanged.connect(self._units_changed)

        self._init_ui_enhancements()

        self.initialize_help_manager()
        self.transport_rate_window = None
        self.ionic_calibration_window = None

        if not hasattr(QApplication.instance(), 'main_windows'):
            QApplication.instance().main_windows = []
        self._project_filepath = None
        QApplication.instance().main_windows.append(self)
        # If a .itproj was opened from Finder before any window existed, load it
        # now that this window is ready (see IsotopeTrackApplication in Run.py).
        _flush_opens = getattr(QApplication.instance(), 'flush_pending_opens', None)
        if callable(_flush_opens):
            QTimer.singleShot(0, _flush_opens)
        self.update_window_title()
        from tools.update_checker import UpdateChecker, auto_check_enabled
        self._update_checker = UpdateChecker(self)
        _app = QApplication.instance()
        if auto_check_enabled() and not getattr(_app, '_update_check_done', False):
            _app._update_check_done = True
            self._update_checker.check_later(4000)
        if not getattr(_app, '_crash_consent_done', False):
            _app._crash_consent_done = True
            QTimer.singleShot(2500, self._maybe_ask_crash_consent)

        from save_export.autosave import AutosaveManager
        self._autosave = AutosaveManager(self)
        self._autosave.start()

        try:
            from tools.undo_manager import UndoManager
            self._undo_manager = UndoManager(self)
            self._undo_manager.start()
        except Exception:
            self._undo_manager = None
            _itk_log.exception("Could not initialize undo manager")

        if self.window_number == 1:
            QTimer.singleShot(1200, self._maybe_show_welcome)

    # ------------------------------------------------------------------ #
    # UI polish: toasts, home panel, welcome screen
    # ------------------------------------------------------------------ #
    def _init_ui_enhancements(self):
        """Set up toast notifications and the home panel.

        Grouped here to keep __init__ readable. Every block is wrapped
        defensively so a cosmetic failure can never prevent the core
        application from starting.
        """
        # Toast notifications
        try:
            from tools.toast import ToastManager
            self.toasts = ToastManager(self)
        except Exception:
            self.toasts = None
            _itk_log.exception("Could not initialize toast manager")
        try:
            from tools.home_panel import HomePanel
            self._home_panel = HomePanel(
                overlay_target=self.plot_widget,
                on_open_project=lambda path: self.load_project(filepath=path),
                on_recover=self._recover_session,
            )
            if hasattr(self, 'sample_table') and self.sample_table.model():
                m = self.sample_table.model()
                m.rowsInserted.connect(lambda *a: self._sync_home_state())
                m.rowsRemoved.connect(lambda *a: self._sync_home_state())
            self._sync_home_state()
        except Exception:
            self._home_panel = None
            _itk_log.exception("Could not initialize home panel")

    def _sync_home_state(self):
        """Show the home panel only while no samples are loaded (never over a plot)."""
        panel = getattr(self, '_home_panel', None)
        if panel is None:
            return
        try:
            has_data = self.sample_table.rowCount() > 0
            if not has_data:
                panel.refresh()
                panel.setGeometry(self.plot_widget.rect())
                panel.setVisible(True)
                panel.raise_()
            else:
                panel.setVisible(False)
        except RuntimeError:
            pass

    def _recover_session(self, path):
        """Load a crashed session's autosave snapshot, then clear the snapshot."""
        try:
            from save_export.autosave import AutosaveManager
            self.project_manager.load_project(filepath=str(path))
            AutosaveManager.apply_light_overlay(self, str(path))
            self.unsaved_changes = True
            AutosaveManager.discard_recovery_files([path])
            self.notify("Recovered unsaved session", "success")
        except Exception:
            _itk_log.exception("Could not recover session")
            self.notify("Could not recover session", "error")

    def notify(self, message, level="info", duration=3500):
        """Show a non-blocking toast notification.

        Safe no-op if the toast manager could not be created.
        Levels: 'success', 'info', 'warning', 'error'.
        """
        mgr = getattr(self, 'toasts', None)
        if mgr is not None:
            mgr.show(message, level, duration)

    def _maybe_show_welcome(self):
        """Show the welcome screen on first launch unless the user opted out
        or data is already present (e.g. after crash recovery)."""
        try:
            from tools.welcome import should_show_on_startup
            if not should_show_on_startup():
                return
            if getattr(self, 'data_by_sample', None):
                return
            self.show_welcome()
        except Exception:
            _itk_log.exception("Could not show welcome screen")

    def show_welcome(self):
        """Open the Welcome / Home dialog."""
        try:
            from tools.welcome import WelcomeDialog
            self._welcome_dialog = WelcomeDialog(self)
            self._welcome_dialog.show()
            self._welcome_dialog.raise_()
            self._welcome_dialog.activateWindow()
        except Exception:
            _itk_log.exception("Could not open welcome screen")

    def update_window_title(self, filepath=None):
        """Update the window title to reflect the current project state.

        When no project is saved the title reads
        "IsotopeTrack — Window N (Unnamed)".  After a save or load the
        project filename replaces the unnamed placeholder.

        Args:
            filepath (str | None): Path to the project file that was just
                saved or loaded.  Pass None to keep the current filepath or
                to show the unnamed title on a fresh window.
        """
        if filepath is not None:
            self._project_filepath = filepath
            try:
                from tools.welcome import add_recent_project
                add_recent_project(filepath)
            except Exception:
                _itk_log.debug("Could not record recent project")
        if self._project_filepath:
            name = Path(self._project_filepath).stem
            self.setWindowTitle(f"IsotopeTrack — Window {self.window_number} ({name})")
        else:
            self.setWindowTitle(f"IsotopeTrack — Window {self.window_number} (Unnamed)")

    def setup_window_size(self):
        """Configure initial window size and position."""
        screen = QGuiApplication.primaryScreen().availableGeometry()

        window_width = int(screen.width() * 0.8)
        window_height = int(screen.height() * 0.8)
        self.resize(window_width, window_height)
        self.center_on_screen()

    def initialize_help_manager(self):
        """Initialize help dialog manager."""
        from tools.help_dialogs import HelpManager
        self.help_manager = HelpManager(self)

    def center_on_screen(self):
        """Center window on screen."""
        screen = QGuiApplication.primaryScreen().availableGeometry()
        window_geometry = self.frameGeometry()
        window_geometry.moveCenter(screen.center())
        self.move(window_geometry.topLeft())

    def reset_data_structures(self):
        """Reset all data structures before loading a saved project."""
        self.selected_isotopes = {}
        self.samples.clear()
        self._ionic_saved_state = None
        self._ionic_saved_entries = {}
        self._ionic_saved_fingerprint = None
        self._calibration_snapshot = None
        self._te_saved_state = None
        self._te_saved_index = {}
        if getattr(self, 'transport_rate_window', None) is not None:
            self.transport_rate_window.hide()
            self.transport_rate_window.deleteLater()
            self.transport_rate_window = None
        if getattr(self, 'ionic_calibration_window', None) is not None:
            self.ionic_calibration_window.hide()
            self.ionic_calibration_window.deleteLater()
            self.ionic_calibration_window = None
        self.saturation_limit_overrides = {}
        self.saturation_remove = True
        from results.insights.engine import invalidate_context_cache
        invalidate_context_cache()

        self.mass_fraction_service.reset()

        self.current_sample = None

        self.sample_table.setRowCount(0)
        self.parameters_table.setRowCount(0)
        self._show_results()

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------UI creation - main layout --------------------------------------------
    # ----------------------------------------------------------------------------------------------------------
    def open_isobaric_correction(self):
        """Open the isobaric correction dialog (see :mod:`ui.dialogs.isobaric`)."""
        isobaric_ui.open_dialog(self)

    def create_central_widget(self):
        """Create and configure the central widget with main UI layout."""
        central_widget = QWidget()
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar_container = QWidget()
        self.sidebar_container.setObjectName("sidebarContainer")
        sidebar_container_layout = QHBoxLayout(self.sidebar_container)
        sidebar_container_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_container_layout.setSpacing(0)

        self.edge_strip = QWidget()
        self.edge_strip.setFixedWidth(25)
        self.edge_strip.setCursor(Qt.CursorShape.PointingHandCursor)

        import weakref as _wr
        self.edge_strip.mousePressEvent = (
            lambda e, _ref=_wr.ref(self): _ref() and _ref().toggle_sidebar()
        )
        del _wr
        self.edge_strip.hide()
        self.sidebar = self.create_sidebar()
        sidebar_container_layout.addWidget(self.edge_strip)
        sidebar_container_layout.addWidget(self.sidebar)
        from PySide6.QtWidgets import QGridLayout, QSizePolicy
        self.sidebar_grip = QWidget()
        self.sidebar_grip.setObjectName("sidebarGrip")
        self.sidebar_grip.setFixedWidth(12)
        self.sidebar_grip.setCursor(Qt.CursorShape.SizeHorCursor)

        _grip_layout = QGridLayout(self.sidebar_grip)
        _grip_layout.setContentsMargins(0, 0, 0, 0)

        _grip_line = QWidget()
        _grip_line.setObjectName("gripLine")
        _grip_line.setFixedWidth(1)
        _grip_line.setSizePolicy(QSizePolicy.Policy.Fixed,
                                 QSizePolicy.Policy.Expanding)
        _grip_line.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        _grip_layout.addWidget(_grip_line, 0, 0, Qt.AlignmentFlag.AlignHCenter)

        _grip_pill = QWidget()
        _grip_pill.setObjectName("gripPill")
        _grip_pill.setFixedSize(5, 40)
        _grip_pill.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        _grip_layout.addWidget(_grip_pill, 0, 0, Qt.AlignmentFlag.AlignCenter)

        self._apply_sidebar_grip_style()
        self.sidebar_grip.mousePressEvent = self._sidebar_grip_press
        self.sidebar_grip.mouseMoveEvent = self._sidebar_grip_move
        self.sidebar_grip.mouseReleaseEvent = self._sidebar_grip_release
        sidebar_container_layout.addWidget(self.sidebar_grip)
        content_widget = QWidget()
        content_widget.setObjectName("contentWidget")
        content_layout = QVBoxLayout(content_widget)
        self._content_layout = content_layout

        from PySide6.QtWidgets import QFrame
        scroll_area = QScrollArea()
        scroll_area.setObjectName("mainScrollArea")
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        plot_container = QWidget()
        plot_container.setObjectName("plotContainer")
        plot_container_layout = QHBoxLayout(plot_container)
        plot_container_layout.setContentsMargins(0, 0, 0, 0)
        plot_container_layout.setSpacing(0)

        self.plot_panel = PlotPanel(self)
        self.plot_panel.setSizePolicy(QSizePolicy.Policy.Expanding,
                                      QSizePolicy.Policy.Expanding)
        plot_container_layout.addWidget(self.plot_panel)

        page_content = QWidget()
        page_content.setObjectName("pageContent")
        page_layout = QVBoxLayout(page_content)
        page_layout.addWidget(plot_container, stretch=3)

        self.summary_panel = SummaryPanel(self)
        page_layout.addWidget(self.summary_panel)

        self.detection_panel = DetectionPanel(self)
        saturation_ui.update_button_text(self)
        self.detection_panel.refresh()
        page_layout.addWidget(self.detection_panel, stretch=1)
        self.results_panel = ResultsPanel(self)
        page_layout.addWidget(self.results_panel, stretch=1)

        scroll_area.setWidget(page_content)
        content_layout.addWidget(scroll_area)

        main_layout.addWidget(self.sidebar_container)
        main_layout.addWidget(content_widget, stretch=1)

    def compute_isobaric_corrections(self):
        """Corrections that apply to the selected isotopes; see :meth:`app.isobaric.IsobaricCorrector.corrections`.

        Returns:
            list: Correction objects.
        """
        return self.isobaric_corrector.corrections()

    def preview_isobaric_correction(self, sample_name=None, corrections=None):
        """Raw and corrected signals of one sample, without changing anything.

        See :meth:`app.isobaric.IsobaricCorrector.preview`.

        Args:
            sample_name (str | None): Sample; the current one when None.
            corrections (list | None): Corrections to use; all applicable when None.

        Returns:
            dict: ``{analyte_mass: {'raw', 'corrected', 'equation', 'label'}}``.
        """
        return self.isobaric_corrector.preview(sample_name, corrections)

    def apply_isobaric_correction(self, sample_names=None, corrections=None):
        """Replace the working signals with the corrected ones.

        See :meth:`app.isobaric.IsobaricCorrector.apply`.

        Args:
            sample_names (list | None): Samples to correct; all when None.
            corrections (list | None): Corrections to use; all applicable when None.

        Returns:
            int: Number of channels changed.
        """
        changed, cleared = self.isobaric_corrector.apply(sample_names, corrections)
        if cleared:
            self._show_cleared(cleared)
            self.status_label.setText(
                "Isobaric correction applied — previous peak detection "
                "results were cleared. Run Detect Peaks again.")
        return changed

    def revert_isobaric_correction(self, sample_names=None):
        """Restore the raw signals; see :meth:`app.isobaric.IsobaricCorrector.revert`.

        Args:
            sample_names (list | None): Samples to restore; every corrected sample when None.
        """
        cleared = self.isobaric_corrector.revert(sample_names)
        if cleared:
            self._show_cleared(cleared)
            self.status_label.setText(
                "Isobaric correction reverted — previous peak detection "
                "results were cleared. Run Detect Peaks again.")

    def _show_cleared(self, samples):
        """Show that nothing is detected any more in samples whose signals changed.

        Args:
            samples (Iterable[str]): Their names.
        """
        self.show_open_sample()
        self._mark_results_changed(samples)

    def _set_results_attention(self, on):
        """Highlight or un-highlight the sidebar Results button.

        When the working signal is modified in a way that invalidates the
        currently stored particle results, the Results button is given an
        accent-colored fill so the user immediately sees that fresh results
        are waiting to be viewed. The highlight is cleared once the user
        opens the results.

        Args:
            on (bool): True to apply the attention highlight, False to
                restore the button's default sidebar styling.
        """
        self._results_attention = bool(on)
        if not hasattr(self, 'results_button'):
            return
        set_attention(self.results_button, self._results_attention)
        p = theme.palette
        if on:
            self.results_button.setStyleSheet(
                f"QPushButton{{background:{p.accent};color:{p.text_inverse};"
                f"border:1px solid {p.accent};font-weight:700;}}"
                f"QPushButton:hover{{background:{p.accent};"
                f"border-color:{p.accent};}}"
            )
            self.results_button.setToolTip(
                "Something changed — click Results to update the results "
                "in the canvas.")
        else:
            self.results_button.setStyleSheet("")
            self.results_button.setToolTip("")

    def _mark_results_changed(self, samples=None):
        """Flag that the stored results are now out of date.

        Called from every place that mutates data feeding into the
        results (particle detection, the linear-range filter, particle
        rebuilds, calibration changes, isobaric corrections). The Results
        button is highlighted so the user knows fresh results are waiting
        and that opening Results will update the canvas. The changed
        samples are remembered so the canvas only updates the nodes that
        use them. Nothing is flagged while no sample has been detected yet,
        since there are no results to open.

        Args:
            samples (iterable | None): Samples whose results changed; all
                samples when None.
        """
        if not any(self.sample_detected_peaks.values()):
            return
        if samples is None:
            self._results_changed_all = True
        else:
            self._results_changed_samples.update(samples)
        self._set_results_attention(True)

    def take_changed_samples(self):
        """Samples changed since the canvas was last updated, and forget them.

        Returns:
            set | None: Changed sample names, or None when every sample
            may have changed.
        """
        changed = None if self._results_changed_all else set(self._results_changed_samples)
        self._results_changed_all = False
        self._results_changed_samples = set()
        return changed

    def create_sidebar(self):
        """Create sidebar with calibration and sample management tools.

        Returns:
            QWidget: Configured sidebar widget
        """
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(self.sidebar_width)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setSpacing(0)
        sidebar_layout.setContentsMargins(0, 6, 6, 6)
        self._sidebar_layout = sidebar_layout
        header_container = QWidget()
        header_container.setFixedHeight(60)
        self._sidebar_header = header_container
        header_layout = QHBoxLayout(header_container)
        header_layout.setContentsMargins(5, 0, 5, 0)
        header_layout.setSpacing(10)

        header_layout.addStretch()

        self.toggle_button = QPushButton()
        self.toggle_button.setIconSize(QSize(24, 24))
        self.toggle_button.setFixedSize(32, 32)
        self.toggle_button.clicked.connect(self.toggle_sidebar)
        header_layout.addWidget(self.toggle_button,
                                alignment=Qt.AlignmentFlag.AlignVCenter)

        sidebar_layout.addWidget(header_container)

        self._sidebar_icon_buttons = []

        calibration_group = QGroupBox("Calibration")
        calibration_layout = QVBoxLayout(calibration_group)
        calibration_layout.setSpacing(0)
        calibration_layout.setContentsMargins(5, 0, 5, 5)

        transport_rate_button = QPushButton("Transport Rate")
        self._sidebar_icon_buttons.append((transport_rate_button, 'fa6s.scale-balanced'))
        transport_rate_button.clicked.connect(self.open_transport_rate_calibration)
        calibration_layout.addWidget(transport_rate_button)

        sensitivity_button = QPushButton("Sensitivity")
        self._sidebar_icon_buttons.append((sensitivity_button, 'fa6s.chart-line'))
        sensitivity_button.clicked.connect(self.open_ionic_calibration)
        calibration_layout.addWidget(sensitivity_button)

        self.show_calibration_button = QPushButton("Show Calibration Info")
        self._sidebar_icon_buttons.append((self.show_calibration_button, 'fa6s.eye'))
        self.show_calibration_button.clicked.connect(self.show_calibration_info)
        calibration_layout.addWidget(self.show_calibration_button)

        sidebar_layout.addWidget(calibration_group)

        samples_group = QGroupBox("Samples")
        samples_layout = QVBoxLayout(samples_group)
        samples_layout.setSpacing(0)
        samples_layout.setContentsMargins(0, 10, 0, 0)

        import_button = QPushButton("Import Data")
        self._sidebar_icon_buttons.append((import_button, 'fa6s.file-import'))
        import_button.clicked.connect(self.select_folder)
        samples_layout.addWidget(import_button)

        elements_button = QPushButton("Add/Edit Elements")
        self._sidebar_icon_buttons.append((elements_button, 'fa6s.plus-minus'))
        elements_button.clicked.connect(self.show_periodic_table)
        samples_layout.addWidget(elements_button)

        results_button = QPushButton("Results")
        self.results_button = results_button
        self._sidebar_icon_buttons.append((results_button, 'fa6s.table-list'))
        results_button.clicked.connect(self.show_results)
        samples_layout.addWidget(results_button)
        self._set_results_attention(self._results_attention)

        export_button = QPushButton("Export")
        self._sidebar_icon_buttons.append((export_button, 'fa6s.file-export'))
        export_button.clicked.connect(self.export_data)
        samples_layout.addWidget(export_button)

        sample_list_label = QLabel("Sample List")
        self._sample_list_label = sample_list_label
        sample_list_label.setStyleSheet(sidebar_list_label_qss(theme.palette))
        samples_layout.addWidget(sample_list_label)

        self.sample_table = self.create_sample_table()
        samples_layout.addWidget(self.sample_table)

        sidebar_layout.addWidget(samples_group)

        sidebar_layout.addStretch()
        return sidebar

    def create_menu_bar(self):
        """Create application menu bar with actions."""
        from PySide6.QtWidgets import QMenuBar
        menu_bar = self.menuBar()
        if not isinstance(menu_bar, QMenuBar):
            # PySide6/shiboken can hand back a stale QWidgetItem wrapper for a
            # recycled C++ pointer when a 2nd window is created — rebuild it.
            menu_bar = QMenuBar(self)
            self.setMenuBar(menu_bar)

        self._menu_icon_items = []

        def _ma(icon_name, text, slot, shortcut=None):
            """Create a menu action, register it for retinting, return it."""
            action = QAction(text, self)
            if shortcut:
                action.setShortcut(shortcut)
            action.triggered.connect(unless_busy(slot))
            self._menu_icon_items.append((action, icon_name))
            return action

        new_window_action = _ma('fa6s.window-restore', "New Window",
                                self.open_new_window,
                                shortcut=QKeySequence(QKeySequence.StandardKey.New))
        open_action = _ma('fa6s.folder-open', "Import Data", self.select_folder,
                          shortcut="Ctrl+I")
        save_action = _ma('fa6s.floppy-disk', "Save Project", self.save_project,
                          shortcut=QKeySequence(QKeySequence.StandardKey.Save))
        save_as_action = _ma('fa6s.floppy-disk', "Save Project As…", self.save_project_as,
                             shortcut=QKeySequence(QKeySequence.StandardKey.SaveAs))
        load_action = _ma('fa6s.folder-open', "Load Project", self.load_project,
                          shortcut=QKeySequence(QKeySequence.StandardKey.Open))
        export_action = _ma('fa6s.file-export', "Export", self.export_data,
                            shortcut="Ctrl+E")
        exit_action = _ma('fa6s.right-from-bracket', "Exit", self.close_all_windows,
                          shortcut=QKeySequence(QKeySequence.StandardKey.Quit))

        file_menu = menu_bar.addMenu("File")
        self._menu_icon_items.append((file_menu, 'fa6s.scale-balanced'))
        file_menu.addAction(new_window_action)
        file_menu.addSeparator()
        file_menu.addAction(open_action)
        file_menu.addAction(save_action)
        file_menu.addAction(save_as_action)
        file_menu.addAction(load_action)
        file_menu.addAction(export_action)
        file_menu.addSeparator()
        file_menu.addAction(exit_action)

        edit_menu = menu_bar.addMenu("Edit")
        self._menu_icon_items.append((edit_menu, 'fa6s.pen'))
        undo_action = _ma('fa6s.rotate-left', "Undo", self._do_undo,
                          shortcut=QKeySequence(QKeySequence.StandardKey.Undo))
        redo_action = _ma('fa6s.rotate-right', "Redo", self._do_redo,
                          shortcut=QKeySequence(QKeySequence.StandardKey.Redo))
        undo_action.setEnabled(False)
        redo_action.setEnabled(False)
        self._undo_action = undo_action
        self._redo_action = redo_action
        edit_menu.addAction(undo_action)
        edit_menu.addAction(redo_action)

        tools_menu = menu_bar.addMenu("Tools")
        self._menu_icon_items.append((tools_menu, 'fa6s.wrench'))

        periodic_action = _ma('fa6s.atom', "Add/Edit Element PT", self.show_periodic_table,
                              shortcut="Ctrl+T")
        ionic_action = _ma('fa6s.gear', "Sensitivity", self.open_ionic_calibration,
                           shortcut="Ctrl+Shift+I")
        mass_fraction_action = _ma('fa6s.calculator', "Mass Fraction Calculator",
                                   self.open_mass_fraction_calculator,
                                   shortcut="Ctrl+Shift+M")
        dilution_action = _ma('fa6s.flask', "Dilution Factor",
                              self.open_dilution_factor_dialog,
                              shortcut="Ctrl+Shift+D")

        isobaric_action = _ma('fa6s.eraser', "Isobaric Correction", self.open_isobaric_correction,
                              shortcut="Ctrl+Shift+B")
        tools_menu.addAction(isobaric_action)

        tools_menu.addAction(periodic_action)
        tools_menu.addAction(mass_fraction_action)
        tools_menu.addAction(ionic_action)
        tools_menu.addAction(dilution_action)

        tools_menu.addSeparator()
        settings_action = _ma('fa6s.gear', "Settings…", self.open_settings,
                              shortcut="Ctrl+,")
        settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        tools_menu.addAction(settings_action)

        view_menu = menu_bar.addMenu("View")
        self._menu_icon_items.append((view_menu, 'fa6s.eye'))

        sidebar_action = _ma('fa6s.bars', "Toggle Sidebar", self.toggle_sidebar,
                             shortcut="Ctrl+\\")
        view_menu.addAction(sidebar_action)

        results_action = _ma('fa6s.table-list', "Results", self.show_results,
                             shortcut="Ctrl+R")
        view_menu.addAction(results_action)

        view_menu.addSeparator()
        log_action = _ma('fa6s.file-lines', "Show Application Log", self.show_log_window,
                         shortcut="Ctrl+Shift+L")
        view_menu.addAction(log_action)

        help_menu = menu_bar.addMenu("Help")
        self._menu_icon_items.append((help_menu, 'fa6s.circle-question'))

        welcome_action = _ma('fa6s.house', "Welcome Screen", self.show_welcome)
        guide_action = _ma('fa6s.book', "User Guide", self.show_user_guide)
        detection_action = _ma('fa6s.magnifying-glass', "Detection Methods",
                               self.show_detection_methods)
        calibration_action = _ma('fa6s.sliders', "Equations",
                                 self.show_calibration_methods)
        about_action = _ma('fa6s.circle-info', "About IsotopeTrack",
                           self.show_about_dialog)
        bug_action = _ma('fa6s.bug', "Report a Bug…", self.show_bug_report)
        update_action = _ma('fa6s.cloud-arrow-down', "Check for Updates…",
                            lambda: self._update_checker.check(silent=False))

        help_menu.addAction(welcome_action)
        help_menu.addSeparator()
        help_menu.addAction(guide_action)
        help_menu.addAction(detection_action)
        help_menu.addAction(calibration_action)
        help_menu.addSeparator()
        help_menu.addAction(update_action)
        help_menu.addSeparator()
        help_menu.addAction(bug_action)
        help_menu.addSeparator()
        help_menu.addAction(about_action)

    def show_bug_report(self):
        """Open the anonymous Report a Bug form."""
        from tools.bug_report_dialog import show_bug_report_dialog
        show_bug_report_dialog(self)

    def _maybe_ask_crash_consent(self):
        """Ask once, after the window is on screen, whether crash reports may be sent."""
        if not self.isVisible():
            QTimer.singleShot(1500, self._maybe_ask_crash_consent)
            return
        from tools.bug_report_dialog import ask_crash_consent_once
        answer = ask_crash_consent_once(self)
        settings_window = getattr(QApplication.instance(), '_settings_window', None)
        if answer is not None and settings_window is not None:
            try:
                settings_window.refresh()
            except RuntimeError:
                pass

    def open_new_window(self):
        self.user_action_logger.log_action('NEW_WINDOW', 'Opened new analysis window')

        new_window = MainWindow()
        new_window.showMaximized()
        new_window.raise_()
        new_window.activateWindow()

        self.status_label.setText("Opened new analysis window")

    def close_all_windows(self):
        """Close all open windows and quit application."""
        self.user_action_logger.log_action('CLICK', 'Close all windows and quit')
        app = QApplication.instance()
        if hasattr(app, 'main_windows'):
            for window in app.main_windows:
                window.close()
        app.quit()

    def create_status_bar(self):
        """Create application status bar with progress indicator."""
        from PySide6.QtWidgets import QStatusBar
        status_bar = self.statusBar()
        if not isinstance(status_bar, QStatusBar):
            # Same PySide6/shiboken stale-wrapper issue as menuBar() — guard it.
            status_bar = QStatusBar(self)
            self.setStatusBar(status_bar)

        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(5, 2, 5, 2)
        layout.setSpacing(10)

        self.status_label = QLabel("Ready")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Expanding,
                                        QSizePolicy.Policy.Preferred)
        layout.addWidget(self.status_label, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(16)
        self.progress_bar.setFixedWidth(400)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar, 0)

        status_bar.addPermanentWidget(container, 1)

    # ------------------------------------------------------------------ #
    # Theme application
    # ------------------------------------------------------------------ #

    def apply_theme(self):
        """
        Apply the currently-active theme palette to every styled widget
        in MainWindow. Called once on startup and re-called whenever the
        user toggles the theme.

        This is the single source of truth for styling — all inline
        stylesheets have been removed from widget creation methods.
        """
        _was_maximized = self.isMaximized() or self.isFullScreen()
        _saved_size = self.size()

        p = theme.palette
        glass = getattr(self, '_glass_active', False)
        if glass:
            window_glass.apply(self, theme.is_dark)

        self.setStyleSheet(main_window_qss(p) + (glass_window_qss(p) if glass else ""))

        # --- pyqtgraph global background / foreground -----------------------
        pg.setConfigOption('background', p.plot_bg)
        pg.setConfigOption('foreground', p.plot_fg)

        # --- Sidebar and its members ---------------------------------------
        if hasattr(self, 'sidebar'):
            self.sidebar.setStyleSheet(sidebar_qss(p, glass))
        if hasattr(self, 'edge_strip'):
            self.edge_strip.setStyleSheet(edge_strip_qss(p))
        self._apply_sidebar_grip_style()
        if hasattr(self, '_title_label'):
            self._title_label.setStyleSheet(
                f"QLabel#windowTitleLabel {{ color: {p.text_secondary}; font-size: 13px;"
                " font-weight: 600; background: transparent; }")
        if hasattr(self, '_sample_list_label'):
            self._sample_list_label.setStyleSheet(sidebar_list_label_qss(p))

        for btn, icon_name in getattr(self, '_sidebar_icon_buttons', []):
            btn.setIcon(qta.icon(icon_name, color=p.text_on_sidebar))

        self._set_results_attention(getattr(self, '_results_attention', False))

        if hasattr(self, 'toggle_button'):
            self._update_toggle_icon()
            self.toggle_button.setStyleSheet(sidebar_toggle_button_qss(p))

        # --- Sample table (lives inside the sidebar) -----------------------
        if hasattr(self, 'sample_table'):
            self.sample_table.setStyleSheet(sample_table_qss(p, glass))

        # --- Menu icons ----------------------------------------------------
        for item, icon_name in getattr(self, '_menu_icon_items', []):
            item.setIcon(qta.icon(icon_name, color=p.text_primary))

        if hasattr(self, 'progress_bar'):
            self.progress_bar.setStyleSheet(progress_bar_qss(p))

        for panel in (self.plot_panel, self.summary_panel, self.detection_panel, self.results_panel):
            panel.apply_theme()

        if not _was_maximized:
            self.resize(_saved_size)

        self.logger.info(f"Theme applied: {p.name}")

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------UI creation - Tables --------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def create_sample_table(self):
        """Create sample list table widget.

        Returns:
            QTableWidget: Configured sample table
        """
        self.sample_table = QTableWidget()
        self.sample_table.setColumnCount(2)
        self.sample_table.setHorizontalHeaderLabels(['Sample Name', 'Status'])
        self.sample_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self.sample_table.itemClicked.connect(self.on_sample_selected)
        self.sample_table.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.sample_table.customContextMenuRequested.connect(self.show_sample_context_menu)

        self.sample_table.keyPressEvent = self.sample_table_key_press
        self.sample_table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        return self.sample_table

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------UI interations --------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def toggle_sidebar(self):
        """Animate sidebar visibility toggle."""
        current_width = self.sidebar.maximumWidth()
        if getattr(self, 'animation_group', None) is not None:
            try:
                self.animation_group.stop()
                self.animation_group.finished.disconnect()
            except (RuntimeError, TypeError):
                _itk_log.exception("Handled exception in toggle_sidebar")
            self.animation_group = None

        opening = not self.sidebar_visible
        target_width = self.sidebar_width if opening else 0

        self.user_action_logger.log_action(
            'CLICK',
            'Sidebar expanded' if opening else 'Sidebar collapsed',
            {'action': 'expand' if opening else 'collapse'})

        if opening:
            self.sidebar.show()
            self.toggle_button.show()
            self.edge_strip.hide()
            if hasattr(self, 'sidebar_grip'):
                self.sidebar_grip.show()
        else:
            if not getattr(self, '_toggle_in_titlebar', False):
                self.toggle_button.hide()
            self.edge_strip.show()
            if hasattr(self, 'sidebar_grip'):
                self.sidebar_grip.hide()

        span = max(1, self.sidebar_width)
        fraction = abs(target_width - current_width) / span
        duration = max(120, int(240 * fraction))
        easing = QEasingCurve.Type.OutCubic

        self.animation = QPropertyAnimation(self.sidebar, b"minimumWidth")
        self.animation.setDuration(duration)
        self.animation.setEasingCurve(easing)
        self.animation.setStartValue(current_width)
        self.animation.setEndValue(target_width)

        self.animation_max = QPropertyAnimation(self.sidebar, b"maximumWidth")
        self.animation_max.setDuration(duration)
        self.animation_max.setEasingCurve(easing)
        self.animation_max.setStartValue(current_width)
        self.animation_max.setEndValue(target_width)

        self.animation_group = QParallelAnimationGroup()
        self.animation_group.addAnimation(self.animation)
        self.animation_group.addAnimation(self.animation_max)
        self.animation_group.finished.connect(self.on_animation_finished)
        # Suspend the heavy plot pane's repaints while the sidebar slides; it is
        # repainted once when the animation finishes.
        self._set_content_frozen(True)
        self.animation_group.start()

        self.sidebar_visible = opening
        QSettings("IsotopeTrack", "IsotopeTrack").setValue("ui/sidebar_visible", opening)
        self._update_toggle_icon()

    def _update_toggle_icon(self):
        """Point the sidebar toggle arrow the right way and keep it readable.

        In the title bar the button sits over the sidebar while it is open and
        over the content area once it is collapsed, so its colour follows.
        """
        if not hasattr(self, 'toggle_button'):
            return
        p = theme.palette
        opened = getattr(self, 'sidebar_visible', True)
        icon = 'mdi6.dock-left'
        color = p.text_on_sidebar
        if getattr(self, '_toggle_in_titlebar', False) and not opened:
            color = p.text_secondary
        self.toggle_button.setIcon(qta.icon(icon, color=color))

    def _set_content_frozen(self, frozen):
        """Suspend/resume repaints of the heavy plot widget during the slide.

        Re-rendering the pyqtgraph plot on every resize frame is what made the
        sidebar toggle stutter. Suspending just the plot (not the whole pane)
        keeps the rest of the layout live and leaves only the plot's own
        background visible for the ~0.2 s animation; it repaints once at the end.
        """
        w = getattr(self, 'plot_widget', None)
        if w is None:
            return
        try:
            w.setUpdatesEnabled(not frozen)
            if not frozen:
                w.update()
        except RuntimeError:
            pass

    def _apply_sidebar_grip_style(self):
        """Style the resize grip's divider line and pill holder for the theme."""
        if not hasattr(self, 'sidebar_grip'):
            return
        p = theme.palette
        self.sidebar_grip.setStyleSheet(
            "QWidget#sidebarGrip { background-color: transparent; }"
            f"QWidget#gripLine {{ background-color: {p.accent}; }}"
            f"QWidget#gripPill {{ background-color: {p.text_muted}; border-radius: 2px; }}"
        )

    def _sidebar_grip_press(self, event):
        """Begin a sidebar resize drag."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._grip_dragging = True
            if getattr(self, '_grip_apply_timer', None) is None:
                # Coalesces the live resize to ~one layout pass per frame, so a
                # fast drag doesn't fire a full relayout (and plot re-render) for
                # every mouse-move event.
                self._grip_apply_timer = QTimer(self)
                self._grip_apply_timer.setSingleShot(True)
                self._grip_apply_timer.setInterval(16)
                self._grip_apply_timer.timeout.connect(self._apply_pending_grip_width)
            event.accept()

    def _sidebar_grip_move(self, event):
        """Record the live drag width; applied on the next frame tick."""
        if not getattr(self, '_grip_dragging', False):
            return
        left = self.sidebar.mapToGlobal(QPoint(0, 0)).x()
        new_width = int(event.globalPosition().x()) - left
        new_width = max(self.sidebar_min_width,
                        min(self.sidebar_max_width, new_width))
        self._grip_pending_width = new_width
        if not self._grip_apply_timer.isActive():
            self._grip_apply_timer.start()
        event.accept()

    def _apply_pending_grip_width(self):
        """Apply the most recent width requested during a grip drag."""
        w = getattr(self, '_grip_pending_width', None)
        if w is None:
            return
        self.sidebar_width = w
        self.sidebar.setFixedWidth(w)

    def _sidebar_grip_release(self, event):
        """End a sidebar resize drag and remember the chosen width."""
        self._grip_dragging = False
        # Flush the final width immediately so the sidebar lands exactly where
        # the cursor was released.
        if getattr(self, '_grip_apply_timer', None) is not None:
            self._grip_apply_timer.stop()
        self._apply_pending_grip_width()
        try:
            QSettings("IsotopeTrack", "IsotopeTrack").setValue(
                "ui/sidebar_width", self.sidebar_width)
        except Exception:
            _itk_log.exception("Handled exception in _sidebar_grip_release")
        event.accept()

    def on_animation_finished(self):
        """Clean up after sidebar animation completes."""
        # Resume plot repaints first, so this always runs even if the cleanup
        # below raises.
        self._set_content_frozen(False)
        if not self.sidebar_visible:
            self.sidebar.hide()
            if not getattr(self, '_toggle_in_titlebar', False):
                self.toggle_button.hide()
            self.edge_strip.show()
        else:
            self.toggle_button.show()
            self.edge_strip.hide()

        self.animation = None
        self.animation_max = None
        if getattr(self, 'animation_group', None) is not None:
            try:
                self.animation_group.finished.disconnect()
            except (RuntimeError, TypeError):
                _itk_log.exception("Handled exception in on_animation_finished")
            self.animation_group = None

    def toggle_fullscreen(self):
        """Toggle fullscreen mode."""
        if self.isFullScreen():
            self.exit_fullscreen()

    def exit_fullscreen(self):
        """Exit fullscreen mode."""
        self.showNormal()
        self.status_label.setText("Exited fullscreen mode")

    def keyPressEvent(self, event):
        """Handle keyboard events."""
        if event.key() == Qt.Key.Key_F11:
            self.toggle_fullscreen()
        elif event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.exit_fullscreen()
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, event):
        """Handle window resize events."""
        super().resizeEvent(event)
        if hasattr(self, 'sidebar') and getattr(self, 'sidebar_visible', True):
            self.sidebar.setFixedWidth(self.sidebar_width)

        if hasattr(self, 'content_area'):
            self.content_area.setSizes([int(self.height() * 0.7), int(self.height() * 0.3)])

    def showEvent(self, event):
        """Install the frosted sidebar backdrop the first time the window shows."""
        super().showEvent(event)
        if not self._glass_active and not getattr(self, '_glass_pending', False):
            self._glass_pending = True
            QTimer.singleShot(0, self._activate_glass)
        if not getattr(self, '_sidebar_state_restored', False):
            self._sidebar_state_restored = True
            QTimer.singleShot(0, self._restore_sidebar_visible)

    def _restore_sidebar_visible(self):
        """Close the sidebar on start-up if it was closed last time."""
        visible = str(QSettings("IsotopeTrack", "IsotopeTrack").value(
            "ui/sidebar_visible", True)).lower() not in ("false", "0")
        if not visible and self.sidebar_visible:
            self.toggle_sidebar()

    def _activate_glass(self):
        """Apply the backdrop once Qt has finished creating and showing the window.

        Qt rebuilds the native window style while showing it, so anything set
        during ``showEvent`` is overwritten; running from the event loop avoids that.
        """
        self._glass_pending = False
        if not self._glass_active and window_glass.apply(self, theme.is_dark):
            self._glass_active = True
            self._apply_titlebar_inset()
            self.apply_theme()

    def _move_toggle_to_titlebar(self, inset):
        """Put the sidebar toggle in the title row, just right of the window buttons.

        It stays there whether the sidebar is open or collapsed, and the now
        empty sidebar header row is hidden.

        Args:
            inset (int): Height of the merged title-bar strip.
        """
        central = self.centralWidget()
        if central is None or not hasattr(self, 'toggle_button'):
            return
        size = 28
        self.toggle_button.setParent(central)
        self.toggle_button.setFixedSize(size, size)
        self.toggle_button.setIconSize(QSize(20, 20))
        x, y = 78, max(0, (inset - size) // 2)
        geo = window_glass.window_buttons_geometry(self)
        if geo is not None:
            right, center = geo
            x = int(round(right + 12))
            y = max(0, int(round(center - size / 2)))
        self.toggle_button.move(x, y)
        self.toggle_button.setToolTip("Show or hide the sidebar")
        self.toggle_button.show()
        self.toggle_button.raise_()
        self._toggle_in_titlebar = True
        if hasattr(self, '_sidebar_header'):
            self._sidebar_header.hide()
        self._update_toggle_icon()

    def _apply_titlebar_inset(self):
        """Keep the sidebar and content clear of the merged macOS title bar strip."""
        inset = window_glass.titlebar_inset(self)
        if not inset:
            return
        window_glass.ignore_safe_area_tree(self)
        if hasattr(self, '_sidebar_layout'):
            m = self._sidebar_layout.contentsMargins()
            self._sidebar_layout.setContentsMargins(m.left(), 6 + inset, m.right(), m.bottom())
        self._move_toggle_to_titlebar(inset)
        if hasattr(self, '_content_layout'):
            m = self._content_layout.contentsMargins()
            self._content_layout.setContentsMargins(m.left(), 0, m.right(), m.bottom())
            self._title_label = QLabel(self.windowTitle())
            self._title_label.setObjectName("windowTitleLabel")
            self._title_label.setFixedHeight(inset)
            self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._content_layout.insertWidget(0, self._title_label)
            self.windowTitleChanged.connect(self._title_label.setText)

    def changeEvent(self, event):
        """Attribute subsequent log records to whichever window is active."""
        if (event.type() == QEvent.Type.ActivationChange
                and self.isActiveWindow()):
            set_current_window(getattr(self, "window_id", None))
            if self._periodic_table_waiting:
                when_free("periodic table", self._show_periodic_table_soon)
        super().changeEvent(event)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------Data loading and import --------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def _has_loaded_samples(self):
        """Check whether any sample data is currently loaded in this window.

        Returns:
            bool: True if at least one sample is registered, False otherwise.
        """
        return bool(getattr(self, 'sample_to_folder_map', None)) or \
            bool(getattr(self, 'data_by_sample', None))

    def _probe_masses(self, paths, source_type):
        """Quickly probe the mass list of the first accessible path.

        Used before deciding whether a new set of files can be appended to the
        current session. For NU and TOFWERK this calls ``get_masses_only``
        without loading the full signals. CSV is handled separately because
        masses come from the structure-dialog config.

        Returns:
            np.ndarray | None: Array of masses from the first readable path,
            or None if none could be probed.
        """
        if not paths or source_type == "csv":
            return None
        for p in paths:
            try:
                masses = run_in_background(SampleReader.get_masses_only, str(p))
                if masses is not None and len(masses) > 0:
                    return np.asarray(masses, dtype=float)
            except Exception:
                _itk_log.exception("Handled exception in _probe_masses")
                continue
        return None

    def _prepare_for_load(self, source_type, paths, new_masses=None):
        """Decide how to handle a new load request against the current session.

        If nothing is loaded yet, behaves as a fresh load. Otherwise checks
        source-type compatibility (offers "open in new window" on mismatch)
        and mass-range compatibility (offers Ignore / New Window / Cancel on
        mismatch).

        Returns:
            tuple[bool, bool]: (proceed, append_mode). If proceed is False
            the caller must return immediately without loading.
        """
        if not self._has_loaded_samples():
            return True, False

        if new_masses is None and paths:
            new_masses = self._probe_masses(paths, source_type)

        current_type = getattr(self, 'current_data_source_type', None)

        if current_type and current_type != source_type:
            type_labels = {"nu": "NU folders", "tofwerk": "TOFWERK (.h5)", "csv": "CSV/Excel"}
            cur_label = type_labels.get(current_type, current_type.upper())
            new_label = type_labels.get(source_type, source_type.upper())
            resp = QMessageBox.question(
                self,
                "Different file type",
                f"The currently loaded data is of type {cur_label}, but the files "
                f"you are trying to add are of type {new_label}.\n\n"
                "Different file types can't be mixed in the same window.\n\n"
                "Open the new files in a separate analysis window?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if resp == QMessageBox.StandardButton.Yes:
                self._open_in_new_window(paths, source_type)
            return False, False

        if (new_masses is not None and len(new_masses) > 0
                and getattr(self, 'all_masses', None)):
            current = np.asarray(self.all_masses, dtype=float)
            new = np.asarray(new_masses, dtype=float)
            tol = 0.5
            c_min, c_max = float(current.min()), float(current.max())
            n_min, n_max = float(new.min()), float(new.max())
            range_diff = max(abs(c_min - n_min), abs(c_max - n_max))
            overlap = int(sum(1 for nm in new if np.min(np.abs(current - nm)) <= tol))
            overlap_ratio = overlap / len(new) if len(new) else 0.0

            if range_diff > 1.0 or overlap_ratio < 0.5:
                msg = QMessageBox(self)
                msg.setIcon(QMessageBox.Icon.Warning)
                msg.setWindowTitle("Different mass range")
                msg.setText(
                    "The new data has a different mass range than the currently loaded data.\n\n"
                    f"Loaded:  {c_min:.2f} – {c_max:.2f} u  ({len(current)} masses)\n"
                    f"New:     {n_min:.2f} – {n_max:.2f} u  ({len(new)} masses)\n"
                    f"Common:  {overlap}/{len(new)} masses match within ±{tol} u\n\n"
                    "What would you like to do?"
                )
                btn_ignore = msg.addButton("Ignore and Add",
                                           QMessageBox.ButtonRole.AcceptRole)
                btn_window = msg.addButton("Open in New Window",
                                           QMessageBox.ButtonRole.ActionRole)
                btn_cancel = msg.addButton("Cancel",
                                           QMessageBox.ButtonRole.RejectRole)
                msg.setDefaultButton(btn_cancel)
                msg.exec()
                release_window(msg)
                clicked = msg.clickedButton()
                if clicked is btn_ignore:
                    return True, True
                elif clicked is btn_window:
                    self._open_in_new_window(paths, source_type)
                    return False, False
                else:
                    return False, False

        return True, True

    def _open_in_new_window(self, paths, source_type):
        """Open a fresh MainWindow and auto-load the given paths into it."""
        try:
            new_window = MainWindow()
            new_window.showMaximized()
            new_window.raise_()
            new_window.activateWindow()

            paths_copy = list(paths)

            def _dispatch():
                try:
                    if source_type == "nu":
                        new_window.process_folders(paths_copy)
                    elif source_type == "tofwerk":
                        new_window.process_tofwerk_files(paths_copy)
                    elif source_type == "csv":
                        new_window.handle_csv_import(paths_copy)
                except Exception as exc:
                    self.logger.error(f"Error loading into new window: {exc}")

            QTimer.singleShot(150, _dispatch)
            self.status_label.setText("Opened files in a new window")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not open new window: {e}")
            self.logger.error(f"Error opening new window: {e}")

    @busy_while("Loading elements", beside=WHILE_LOADING)
    def _load_selected_isotopes_for_new_samples(self, sample_names):
        """Load currently-selected isotopes for samples added in append mode.

        Without this step, samples appended after isotopes were already picked
        would stay empty until the user toggled an isotope in the periodic
        table. CSV samples are skipped because they go through their own
        processing pipeline.
        """
        masses = [mass for isotopes in self.selected_isotopes.values() for mass in isotopes]
        paths = [(name, self.sample_to_folder_map.get(name)) for name in sample_names]
        jobs = [(name, path, masses) for name, path in paths
                if path and not str(path).endswith('.csv')]
        if not masses or not jobs:
            return
        self._set_progress(value=0, visible=True)
        if self._read_signals(jobs):
            self._set_progress(value=100)
            self._set_status(f"Loaded data for {len(jobs)} new sample(s)")
            self._set_progress(visible=False)

    def _scan_new_samples(self, paths, kind):
        """Read name, masses and spectrum of new samples and register them.

        The files are read in the background, one sample after the other.

        Args:
            paths (list[str]): Run folders or TOFWERK files.
            kind (str): ``"nu"`` or ``"tofwerk"``.

        Returns:
            list[str] | None: Names of the new samples, None when the window
            was closed meanwhile.
        """
        total = len(paths)
        masses = list(self.all_masses) if self.all_masses else []
        names, problems = [], []

        def show(index):
            if self._progress_ui_alive():
                self._set_progress(value=int(100 * index / total))
                self._set_status(f"Reading {Path(paths[index]).name} ({index + 1} of {total})")

        def add(found):
            if not self._window_alive():
                return False
            path = found["path"]
            if found["error"] is not None:
                problems.append((path, found["error"]))
            elif found["details"] is not None:
                name = self.get_unique_sample_name(found["name"])
                masses.extend(found["details"]["masses"])
                if self.all_masses is None:
                    self.all_masses = list(found["details"]["masses"])
                self.folder_paths.append(path)
                self.sample_to_folder_map[name] = path
                sample_info.keep(self.samples[name], found["details"])
                names.append(name)
                if found["spectrum"]:
                    self.sample_raw_spectrum[name] = found["spectrum"]
                elif found["spectrum_read"]:
                    self._raw_spectrum_missing.add(name)
            return True

        if not each_in_background(lambda report: scan_samples(paths, kind, report), add, show):
            return None
        if masses:
            self.all_masses = sorted(set(masses))
        if problems:
            self._show_unread(problems)
        return names if self._window_alive() else None

    def _show_unread(self, problems):
        """List the samples that could not be read, in one message.

        Args:
            problems (list[tuple]): ``(name or path, error)`` of each sample.
        """
        shown = "\n".join(f"• {Path(name).name}: {error}" for name, error in problems[:12])
        if len(problems) > 12:
            shown += f"\n… and {len(problems) - 12} more"
        self.logger.error("Not read:\n%s", shown)
        QMessageBox.warning(self, "Some samples were not read",
                            f"These samples could not be read:\n\n{shown}")

    def _read_signals(self, jobs, begin=0, stop_when_lost=False):
        """Read signals of many samples in the background and add them.

        Args:
            jobs (list[tuple]): ``(sample name, path, masses)`` of each sample.
            begin (int): Percent the progress bar shows when this starts.
            stop_when_lost (bool): Stop at the first sample whose drive is
                gone, instead of going on with the next one.

        Returns:
            bool: False when the window was closed meanwhile.

        Raises:
            SourceLostError: The drive of a sample is gone, see
                *stop_when_lost*. Its ``sample`` and ``path`` say which one.
        """
        total = len(jobs)
        problems = []

        def show(step):
            index, percent = step
            if self._progress_ui_alive():
                share = (index + percent / 100) / total
                self._set_progress(value=int(begin + share * (100 - begin)))
                self._set_status(f"Loading {jobs[index][0]} ({index + 1} of {total})")

        def add(item):
            index, result, error = item
            name = jobs[index][0]
            if not self._progress_ui_alive():
                return False
            if isinstance(error, SourceLostError) and stop_when_lost:
                error.sample = name
                raise error
            if error is not None:
                problems.append((name, error))
            else:
                signals, run_info, time_array, analysed = result
                self.handle_new_elements_finished(signals, run_info, time_array, name, analysed)
            return True

        if not each_in_background(lambda report: read_samples(jobs, report), add, show):
            return False
        if problems:
            self._show_unread(problems)
        return self._progress_ui_alive()

    @log_user_action('MENU', 'File -> Open Folder')
    def select_folder(self):
        """Show dialog to select data source type and load data.

        On macOS the native Open panel is used instead: folders and files are
        picked together and their type is worked out from what was picked.
        The first type is loaded here and any other type opens in a new window.
        """
        if run_native_import(
                self,
                {'nu': self.process_folders,
                 'csv': self.handle_csv_import,
                 'tofwerk': self.process_tofwerk_files},
                other_types=lambda kind, paths: self._open_in_new_window(paths, kind)):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Select Data Source")
        dialog.setMinimumWidth(500)
        dialog.setMinimumHeight(350)
        dialog.setStyleSheet(dialog_qss(theme.palette))
        layout = QVBoxLayout(dialog)

        _p = theme.palette

        instruction = QLabel("Choose your data source type:")
        instruction.setStyleSheet(
            f"font-size: 14px; font-weight: bold; margin: 10px; color: {_p.text_primary};"
        )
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

        desc_style = f"color: {_p.text_secondary}; margin-left: 20px; font-size: 11px;"

        folder_desc = QLabel(
            "• Select folders containing NU instrument data with run.info files\n"
            "• Supports multiple folders for batch processing")
        folder_desc.setStyleSheet(desc_style)

        csv_desc = QLabel(
            "• Select Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb) with mass spectrometry data\n"
            "• Configure column mappings and time settings")
        csv_desc.setStyleSheet(desc_style)

        tofwerk_desc = QLabel(
            "• Select TOFWERK .h5 files from TofDAQ acquisitions\n"
            "• Supports multiple files for batch processing")
        tofwerk_desc.setStyleSheet(desc_style)

        layout.addWidget(folder_desc)
        layout.addWidget(csv_desc)
        layout.addWidget(tofwerk_desc)
        layout.addStretch()

        button_box = QHBoxLayout()
        ok_button = QPushButton("Continue", dialog)
        cancel_button = QPushButton("Cancel", dialog)

        cancel_button.setStyleSheet(f"""
            QPushButton {{
                background-color: {_p.bg_tertiary};
                color: {_p.text_primary};
                border: 1px solid {_p.border};
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
                min-width: 80px;
            }}
            QPushButton:hover {{
                background-color: {_p.bg_hover};
                border: 1px solid {_p.accent};
            }}
        """)

        ok_button.setStyleSheet(f"""
            QPushButton {{
                background-color: {_p.success};
                color: {_p.text_inverse};
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
                min-width: 80px;
            }}
            QPushButton:hover {{
                background-color: {_p.accent_hover};
            }}
        """)

        button_box.addStretch()
        button_box.addWidget(ok_button)
        button_box.addWidget(cancel_button)
        layout.addLayout(button_box)

        ok_button.clicked.connect(dialog.accept)
        cancel_button.clicked.connect(dialog.reject)

        result = dialog.exec()
        release_window(dialog)
        if result == QDialog.DialogCode.Accepted:
            if folder_radio.isChecked():
                self.select_folders()
            elif csv_radio.isChecked():
                self.select_csv_files()
            else:
                self.select_tofwerk_files()

    def expand_nu_replicate_folders(self, selected_paths):
        """
        Expand selected folders into Nu run folders, descending into replicate subfolders.

        See :func:`loading.vitesse_loading.expand_nu_run_folders`.

        Args:
            selected_paths (list): List of folder paths chosen by the user

        Returns:
            list: Expanded list of folder paths, each pointing to a Nu run folder
        """
        import loading.vitesse_loading
        return loading.vitesse_loading.expand_nu_run_folders(selected_paths)

    def get_unique_sample_name(self, base_name):
        """Generate a unique sample name by appending a number if name already exists.

        Returns:
            str: Unique sample name with number suffix if necessary
        """
        if base_name not in self.sample_to_folder_map:
            return base_name

        counter = 1
        while True:
            new_name = f"{base_name} ({counter})"
            if new_name not in self.sample_to_folder_map:
                return new_name
            counter += 1

    def _window_alive(self):
        """Return whether this window still exists on the Qt side.

        Loading calls ``QApplication.processEvents`` to keep the window
        responsive, which also lets the user close it mid-load. Qt then deletes
        the window, and touching any of its widgets raises ``RuntimeError``;
        loaders check this after each ``processEvents`` and stop quietly.
        """
        return shiboken6.isValid(self)

    def select_folders(self):
        """Select NU folders for data loading."""
        self.user_action_logger.log_action('FILE_OP', 'Open multiple NU folders dialog')
        try:
            file_dialog = QFileDialog(self)
            file_dialog.setFileMode(QFileDialog.FileMode.Directory)
            file_dialog.setOption(
                QFileDialog.Option.DontUseNativeDialog, True)

            list_view = file_dialog.findChild(QListView)
            tree_view = file_dialog.findChild(QTreeView)

            if list_view:
                list_view.setSelectionMode(
                    QAbstractItemView.SelectionMode.ExtendedSelection)
            if tree_view:
                tree_view.setSelectionMode(
                    QAbstractItemView.SelectionMode.ExtendedSelection)

            result = file_dialog.exec()
            release_window(file_dialog)
            if result == QDialog.DialogCode.Accepted:
                selected_paths = file_dialog.selectedFiles()

                if not selected_paths:
                    return

                self.user_action_logger.log_file_operation(
                    'OPEN',
                    ', '.join(selected_paths[:3]) + ('…' if len(selected_paths) > 3 else ''),
                    {'folder_count': len(selected_paths)})
                selected_paths = self.expand_nu_replicate_folders(selected_paths)
                self.process_folders(selected_paths)

        except Exception as e:
            if not self._window_alive():
                return
            QMessageBox.critical(self, "Error", f"Error selecting folders: {e!s}")

    def check_data_source_accessible(self, path):
        """Check if a data source path is still accessible.

        Returns:
            bool: True if accessible, False otherwise
        """
        return source_is_readable(path)

    def verify_all_data_sources(self, samples=None):
        """Verify that loaded data sources are still accessible.

        Args:
            samples (iterable | None): Only check these samples; all when None.

        Returns:
            tuple: (all_accessible: bool, inaccessible_samples: list)
        """
        inaccessible_samples = []
        wanted = None if samples is None else set(samples)

        for sample_name, source_path in self.sample_to_folder_map.items():
            if wanted is not None and sample_name not in wanted:
                continue
            if not self.check_data_source_accessible(source_path):
                inaccessible_samples.append((sample_name, str(source_path)))

        return len(inaccessible_samples) == 0, inaccessible_samples

    def prompt_reconnect_data_source(self, inaccessible_samples):
        """Prompt user to reconnect inaccessible data sources.

        Returns:
            bool: True if user wants to reconnect, False to cancel
        """
        from PySide6.QtWidgets import QTextEdit, QVBoxLayout, QDialog, QPushButton

        dialog = QDialog(self)
        dialog.setWindowTitle("Data Sources Not Accessible")
        dialog.setMinimumWidth(600)
        dialog.setMinimumHeight(400)

        layout = QVBoxLayout(dialog)

        message = QLabel(
            "<b>Some data sources are no longer accessible.</b><br><br>"
            "This usually happens when an external drive is disconnected. "
            "Adding new elements requires access to the original data files.<br><br>"
            "<b>Inaccessible data sources:</b>"
        )
        message.setWordWrap(True)
        layout.addWidget(message)

        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_list = ""
        for sample_name, path in inaccessible_samples:
            text_list += f"• {sample_name}\n  Path: {path}\n\n"
        text_edit.setPlainText(text_list)
        text_edit.setMaximumHeight(200)
        layout.addWidget(text_edit)

        instruction = QLabel(
            "<b>To add new elements:</b><br>"
            "1. Reconnect the external drive or make the data accessible<br>"
            "2. Click 'Retry' to check accessibility again<br>"
            "3. Or click 'Cancel' to abort adding new elements"
        )
        instruction.setWordWrap(True)
        layout.addWidget(instruction)

        button_layout = QHBoxLayout()
        retry_button = QPushButton("Retry")
        cancel_button = QPushButton("Cancel")

        retry_button.clicked.connect(dialog.accept)
        cancel_button.clicked.connect(dialog.reject)

        button_layout.addStretch()
        button_layout.addWidget(retry_button)
        button_layout.addWidget(cancel_button)
        layout.addLayout(button_layout)

        result = dialog.exec()
        release_window(dialog)
        return result == QDialog.DialogCode.Accepted

    def rebuild_isotope_dict_from_set(self, isotope_set):
        """Rebuild isotope dictionary from a set of (element, isotope) tuples.

        Returns:
            dict: Dictionary mapping element to list of isotopes
        """
        isotope_dict = {}
        for element, isotope in isotope_set:
            if element not in isotope_dict:
                isotope_dict[element] = []
            isotope_dict[element].append(isotope)
        return isotope_dict

    def select_csv_files(self):
        """Select CSV/Excel files for data loading."""
        self.user_action_logger.log_action('FILE_OP', 'Open CSV / Excel files dialog')
        try:
            if not CSVStructureDialog:
                QMessageBox.critical(self, "Import Error",
                                     "File import functionality is not available. "
                                     "Please ensure the loading/csv package is present.")
                return

            file_paths, _ = QFileDialog.getOpenFileNames(
                self,
                "Select Data Files",
                "",
                "Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb);;CSV Files (*.csv);;Text Files (*.txt);;Excel Files (*.xls *.xlsx *.xlsm *.xlsb);;All Files (*)"
            )

            if file_paths:
                self.user_action_logger.log_file_operation(
                    'OPEN', f'{len(file_paths)} CSV/Excel file(s)',
                    {'files': [str(p) for p in file_paths[:5]]})
                self.handle_csv_import(file_paths)

        except Exception as e:
            self.logger.error(f"Error selecting files: {e!s}")
            QMessageBox.critical(self, "Error", f"Error selecting files: {e!s}")

    def select_tofwerk_files(self):
        """Select TOFWERK .h5 files for processing."""
        self.user_action_logger.log_action('FILE_OP', 'Open TOFWERK .h5 files dialog')
        try:
            h5_files, _ = QFileDialog.getOpenFileNames(
                self,
                "Select TOFWERK .h5 Files",
                "",
                "TOFWERK Files (*.h5);;All Files (*)"
            )

            if h5_files:
                self.user_action_logger.log_file_operation(
                    'OPEN', f'{len(h5_files)} TOFWERK .h5 file(s)',
                    {'files': [str(p) for p in h5_files[:5]]})
                self.process_tofwerk_files(h5_files)

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error selecting TOFWERK files: {e!s}")

    def process_folders(self, folder_paths):
        """Import NU run folders."""
        self._import_samples(folder_paths, "nu")

    def process_tofwerk_files(self, h5_file_paths):
        """Import TOFWERK .h5 files."""
        self._import_samples(h5_file_paths, "tofwerk")

    def _import_samples(self, paths, kind):
        """Import samples, then ask for their isotopes.

        Samples that join others get the isotopes that are already chosen.

        Args:
            paths (list[str]): Run folders or TOFWERK files.
            kind (str): ``"nu"`` or ``"tofwerk"``.
        """
        try:
            with busy(self, "Importing samples", can_close=True):
                new_samples, joined = self._add_new_samples(paths, kind)
            if new_samples is None or not self._window_alive():
                return
            if joined and new_samples and self.selected_isotopes:
                self._load_selected_isotopes_for_new_samples(new_samples)
                if not self._window_alive():
                    return

            if self.periodic_table_widget and self.all_masses:
                self.periodic_table_widget.update_available_masses(self.all_masses)
                self.periodic_table_widget.validate_selections_against_new_range()
            if self.all_masses is None:
                raise ValueError("No valid data was loaded")
            self.show_periodic_table_after_load()
        except Exception as e:
            if not self._window_alive():
                return
            self._set_progress(visible=False)
            self.logger.exception("Could not import the samples")
            QMessageBox.critical(self, "Error", f"Error importing the samples: {e!s}")

    def _add_new_samples(self, paths, kind):
        """Add samples to the open ones, or replace those, without their signals.

        Args:
            paths (list[str]): Run folders or TOFWERK files.
            kind (str): ``"nu"`` or ``"tofwerk"``.

        Returns:
            tuple[list[str] | None, bool]: Names of the new samples, and
            whether they joined others. The names are None when the user
            changed their mind or closed the window.
        """
        label = "folder(s)" if kind == "nu" else "TOFWERK file(s)"
        self.log_status(f"Processing {len(paths)} {label}")
        proceed, append_mode = self._prepare_for_load(kind, paths)
        if not proceed or not self._window_alive():
            return None, append_mode

        if not append_mode:
            self.folder_paths = []
            self.sample_to_folder_map.clear()
            self.data_by_sample.clear()
            self.time_array_by_sample.clear()
            self.sample_raw_spectrum.clear()
            self._raw_spectrum_missing.clear()
            self._raw_spectrum_on_request.clear()
            self._interference_by_sample.clear()
            self.current_sample = None
            self.all_masses = None
        self._set_progress(value=0, visible=True)

        new_samples = self._scan_new_samples(paths, kind)
        if new_samples is None:
            return None, append_mode
        self._set_progress(value=100)
        self._set_status(f"Successfully loaded {len(self.folder_paths)} {label}")
        self.current_data_source_type = kind
        return new_samples, append_mode

    def process_csv_files_with_isotopes(self, selected_isotopes):
        """Process CSV files with selected isotopes."""
        try:
            if not self.csv_config:
                raise ValueError("No CSV configuration available")

            filtered_config = self.filter_csv_config_by_isotopes(self.csv_config, selected_isotopes)

            if not any(file_config['mappings'] for file_config in filtered_config['files']):
                QMessageBox.warning(self, "No Matching Isotopes",
                                    "None of the selected isotopes match the configured CSV columns.")
                return

            append_mode = bool(getattr(self, '_pending_csv_append_mode', False))

            if not append_mode:
                self.sample_to_folder_map.clear()
                self.data_by_sample.clear()
                self.time_array_by_sample.clear()
                self.current_sample = None
            else:
                already_loaded_paths = {
                    str(p) for p in self.sample_to_folder_map.values()
                }
                filtered_config = dict(filtered_config)
                filtered_config['files'] = [
                    fc for fc in filtered_config['files']
                    if str(fc.get('path', '')) not in already_loaded_paths
                ]
                if not filtered_config['files']:
                    self.status_label.setText(
                        "All selected CSV files are already loaded")
                    self._pending_csv_append_mode = False
                    return

            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            self.status_label.setText("Processing CSV files...")

            if getattr(self, 'csv_thread', None) is not None:
                if self.csv_thread.isRunning():
                    self.csv_thread.quit()
                    self.csv_thread.wait(3000)
                try:
                    self.csv_thread.progress.disconnect()
                    self.csv_thread.finished.disconnect()
                    self.csv_thread.error.disconnect()
                except (RuntimeError, TypeError):
                    _itk_log.exception("Handled exception in process_csv_files_with_isotopes")
                self.csv_thread.deleteLater()
                self.csv_thread = None

            self.csv_thread = CSVDataProcessThread(filtered_config, self)
            self.csv_thread.progress.connect(self.update_progress)
            self.csv_thread.finished.connect(self.handle_csv_finished)
            self.csv_thread.error.connect(self.handle_error)
            self.csv_thread.start()
            busy_until_done(self, "Importing samples", self.csv_thread, beside=WHILE_LOADING)

            self._pending_csv_append_mode = False

        except Exception as e:
            self.progress_bar.setVisible(False)
            QMessageBox.critical(self, "Error", f"Error processing CSV files: {e!s}")
            self.logger.error(f"Error processing CSV files: {e!s}")

    def handle_csv_import(self, file_paths):
        """Handle CSV file import with configuration."""
        try:
            config = show_csv_structure_dialog(file_paths, self)
            if not config:
                return

            proposed_masses = []
            for file_config in config.get('files', []):
                for mapping in file_config.get('mappings', {}).values():
                    isotope = mapping.get('isotope', {})
                    if 'mass' in isotope:
                        proposed_masses.append(isotope['mass'])
            proposed_masses = (
                np.asarray(sorted(set(proposed_masses)), dtype=float)
                if proposed_masses else None
            )

            proceed, append_mode = self._prepare_for_load(
                "csv", file_paths, proposed_masses)
            if not proceed:
                return

            if append_mode and self.csv_config and self.csv_config.get('files'):
                merged_config = dict(self.csv_config)
                merged_config['files'] = list(self.csv_config.get('files', [])) \
                                         + list(config.get('files', []))
                self.csv_config = merged_config
            else:
                self.csv_config = config

            self._pending_csv_append_mode = append_mode
            self.pending_csv_processing = True
            self.extract_masses_from_csv_config(config, append_mode=append_mode)
            self.current_data_source_type = "csv"
            self.show_periodic_table_after_load()

        except Exception as e:
            QMessageBox.critical(self, "CSV Import Error", f"Error importing CSV files: {e!s}")
            self.logger.error(f"Error importing CSV files: {e!s}")

    def extract_masses_from_csv_config(self, config, append_mode=False):
        """Extract available masses from CSV configuration."""
        masses = []
        for file_config in config['files']:
            for mapping in file_config['mappings'].values():
                isotope = mapping['isotope']
                masses.append(isotope['mass'])

        if append_mode and self.all_masses:
            combined = sorted(set(list(self.all_masses) + masses))
            self.all_masses = combined
        else:
            self.all_masses = sorted(list(set(masses)))
            self.folder_paths = []

    def filter_csv_config_by_isotopes(self, config, selected_isotopes):
        """Filter CSV configuration to include only selected isotopes.

        Returns:
            dict: Filtered configuration dictionary
        """
        filtered_config = config.copy()
        filtered_config['files'] = []

        selected_masses = set()
        for element, isotopes in selected_isotopes.items():
            for isotope in isotopes:
                selected_masses.add(isotope)

        for file_config in config['files']:
            filtered_file_config = file_config.copy()
            filtered_file_config['mappings'] = {}

            for mapping_key, mapping in file_config['mappings'].items():
                isotope_mass = mapping['isotope']['mass']
                if isotope_mass in selected_masses:
                    filtered_file_config['mappings'][mapping_key] = mapping

            filtered_config['files'].append(filtered_file_config)

        return filtered_config

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------data processing and handling --------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def handle_csv_finished(self, data, run_info, time_array, sample_name, datetime_str):
        """Handle completion of CSV file processing."""
        try:
            self.data_by_sample[sample_name] = data.copy()
            self.time_array_by_sample[sample_name] = time_array.copy()
            self.needs_initial_detection.add(sample_name)

            self.sample_run_info[sample_name] = run_info.copy()

            csv_file_path = run_info.get('OriginalFile', sample_name)
            self.sample_to_folder_map[sample_name] = csv_file_path

            if datetime_str:
                self.sample_analysis_dates[sample_name] = {
                    'date': datetime_str,
                    'time': '',
                    'raw': datetime_str
                }

            self.sample_dwell_times[sample_name] = run_info.get('DwellTimeMs', 10.0)

            self.update_sample_table()

            if self.current_sample is None and sample_name in self.data_by_sample:
                self.current_sample = sample_name

                if self.sample_table.rowCount() > 0:
                    self.sample_table.selectRow(0)
                    item = self.sample_table.item(0, 0)
                    if item:
                        self.on_sample_selected(item)

            self.status_label.setText(f"CSV sample '{sample_name}' processed successfully")

            expected_files = len(self.csv_config['files']) if self.csv_config else 0
            processed_files = len([s for s in self.sample_to_folder_map.values() if str(s).endswith('.csv')])

            if processed_files >= expected_files:
                self.progress_bar.setVisible(False)
                self.pending_csv_processing = False
                self.csv_config = None
                self.status_label.setText(f"All CSV files processed successfully ({processed_files} samples)")

        except Exception as e:
            self.status_label.setText(f"Error processing CSV data for {sample_name}: {e!s}")
            self.logger.error(f"Error processing CSV data for {sample_name}: {e!s}")

    def handle_new_elements_finished(self, new_data, run_info, time_array, sample_name, analysis_datetime=None):
        """Handle completion of new element processing."""
        try:
            if sample_name in self.data_by_sample:
                self.data_by_sample[sample_name].update(new_data)
            else:
                self.data_by_sample[sample_name] = new_data.copy()
                self.time_array_by_sample[sample_name] = time_array.copy()

            if sample_name not in self.sample_run_info and run_info:
                self.sample_run_info[sample_name] = run_info.copy()

            if analysis_datetime and sample_name not in self.sample_analysis_dates:
                try:
                    from datetime import datetime
                    datetime_obj = datetime.fromisoformat(analysis_datetime.replace('Z', '+00:00'))
                    formatted_date = datetime_obj.strftime("%Y-%m-%d")
                    formatted_time = datetime_obj.strftime("%H:%M:%S")
                    self.sample_analysis_dates[sample_name] = {
                        'date': formatted_date,
                        'time': formatted_time,
                        'raw': analysis_datetime
                    }
                except Exception as e:
                    self.logger.error(f"Error parsing datetime: {e!s}")
                    self.sample_analysis_dates[sample_name] = {
                        'date': analysis_datetime,
                        'time': '',
                        'raw': analysis_datetime
                    }

            if sample_name == self.current_sample:
                self.detection_panel.refresh()
                current_row = self.parameters_table.currentRow()
                if current_row >= 0:
                    self.parameters_table_clicked(current_row, 0)

            if sample_name not in self.sample_dwell_times and run_info:
                if "SegmentInfo" in run_info:
                    seg = run_info["SegmentInfo"][0]
                    acqtime = seg["AcquisitionPeriodNs"] * 1e-9
                    accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
                    dwell_time_ms = acqtime * accumulations * 1000
                    self.sample_dwell_times[sample_name] = dwell_time_ms

            self.status_label.setText(f"Added new elements to {sample_name}")

        except Exception as e:
            self.logger.error(f"Error merging new elements for {sample_name}: {e!s}")

    def handle_error(self, error_message):
        """Handle errors from data processing threads."""
        self.log_status(f"Error: {error_message}", 'error')

        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "Error", f"An error occurred: {error_message}")

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------sample management--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def on_sample_selected(self, item):
        """Handle sample selection from sample table."""
        if not item:
            return

        sample_name = self.sample_table.item(item.row(), 0).text()

        self.user_action_logger.log_action(
            'SAMPLE_SELECT',
            f"Selected sample: {sample_name}",
            context={
                'previous_sample': getattr(self, 'current_sample', None),
                'new_sample': sample_name
            }
        )

        self.current_sample = sample_name
        if self.periodic_table_widget is not None and self.periodic_table_widget.isVisible():
            self._refresh_periodic_table_sample()
        self.detection_panel.refresh()

        row = -1
        if sample_name in self.data_by_sample and self.parameters_table.rowCount() > 0:
            shown = self.open_isotope
            row = max(self.parameters_table.row_of(shown.name), 0) if shown is not None else 0
            self.parameters_table.selectRow(row)
        self._show_results(row)

    def update_sample_table(self):
        """Update sample table with all loaded samples."""
        self.sample_table.setRowCount(0)

        for sample_name, source_path in self.sample_to_folder_map.items():
            row = self.sample_table.rowCount()
            self.sample_table.insertRow(row)

            name_item = QTableWidgetItem(sample_name)

            is_csv = str(source_path).lower().endswith('.csv')
            status = "Loaded (CSV)" if is_csv else "Loaded (Folder)"
            status_item = QTableWidgetItem(status)

            name_item.setFlags(name_item.flags()
                               & ~Qt.ItemFlag.ItemIsEditable)
            status_item.setFlags(status_item.flags()
                                 & ~Qt.ItemFlag.ItemIsEditable)

            self.sample_table.setItem(row, 0, name_item)
            self.sample_table.setItem(row, 1, status_item)

    def show_sample_context_menu(self, position):
        """Show context menu for sample table."""
        row = self.sample_table.rowAt(position.y())
        if row >= 0:
            sample_name = self.sample_table.item(row, 0).text()

            menu = QMenu(self)

            info_action = menu.addAction("Show Method Information")
            info_action.setIcon(qta.icon('fa6s.barcode', color=theme.palette.accent))
            info_action.triggered.connect(lambda: self.show_sample_info(sample_name))

            menu.addSeparator()

            remove_action = menu.addAction("Remove Sample")
            remove_action.setIcon(qta.icon('fa6s.file-circle-minus', color=theme.palette.danger))
            remove_action.triggered.connect(lambda: self.remove_sample(sample_name))

            if self.sample_table.rowCount() > 1:
                remove_all_action = menu.addAction("Remove All Samples")
                remove_all_action.setIcon(qta.icon('fa6s.file-circle-xmark', color=theme.palette.danger))
                remove_all_action.triggered.connect(self.remove_all_samples)

            _p = theme.palette
            menu.setStyleSheet(f"""
                QMenu {{
                    background-color: {_p.bg_secondary};
                    color: {_p.text_primary};
                    border: 1px solid {_p.border};
                    border-radius: 4px;
                    padding: 4px;
                }}
                QMenu::item {{
                    padding: 8px 20px;
                    border-radius: 3px;
                }}
                QMenu::item:selected {{
                    background-color: {_p.accent_soft};
                    color: {_p.text_primary};
                }}
                QMenu::separator {{
                    height: 1px;
                    background-color: {_p.border_subtle};
                    margin: 4px 0px;
                }}
            """)

            menu.exec(self.sample_table.viewport().mapToGlobal(position))

    def show_sample_info(self, sample_name):
        """Show the method, the instrument settings and the run of a sample.

        Args:
            sample_name (str): Sample name.
        """
        sample = self.samples[sample_name]
        sample_info.complete(sample, again=True)
        info = sample.info
        FileInfoMenu.show_file_info(
            sample_name,
            info.run_info or None,
            info.method_info or None,
            self.time_array_by_sample.get(sample_name),
            sample_info.masses(sample) or self.all_masses,
            self,
            info.tuning or None,
            sample_info.blanking(sample),
            info.analysis_date or None,
        )

    def remove_sample(self, sample_name):
        """Remove sample and all associated data."""
        reply = QMessageBox.question(
            self,
            'Remove Sample',
            f'Are you sure you want to remove sample "{sample_name}"?\n\n'
            'This will permanently delete all associated data including:\n'
            '• Raw data\n'
            '• Detection results\n'
            '• Parameters\n'
            '• Calibration data\n\n'
            'This action cannot be undone.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        self.user_action_logger.log_action(
            'DATA_OP', f'Removed sample: {sample_name}',
            {'sample': sample_name,
             'was_current': sample_name == self.current_sample,
             'remaining': len(self.sample_to_folder_map) - 1})
        try:
            was_current_sample = (sample_name == self.current_sample)

            removed = self.samples.remove(sample_name)
            removed_count = removed.filled_count() if removed is not None else 0

            self.update_sample_table()

            if was_current_sample:
                self.current_sample = None

                if self.sample_table.rowCount() > 0:
                    first_item = self.sample_table.item(0, 0)
                    if first_item:
                        self.sample_table.selectRow(0)
                        self.on_sample_selected(first_item)
                else:
                    self.clear_all_displays()

            self.status_label.setText(f"Removed sample '{sample_name}' and cleaned {removed_count} data structures")

            self.unsaved_changes = True

            QMessageBox.information(
                self,
                "Sample Removed",
                f"Sample '{sample_name}' has been successfully removed.\n\n"
                f"Cleaned {removed_count} data structures from memory."
            )

        except Exception as e:
            error_msg = f"Error removing sample '{sample_name}': {e!s}"
            self.status_label.setText(error_msg)
            QMessageBox.critical(self, "Removal Error", error_msg)
            _itk_log.error(f"Error in remove_sample: {e!s}")

    def remove_all_samples(self):
        """Remove all samples and reset application."""
        reply = QMessageBox.question(
            self,
            'Remove All Samples',
            'Are you sure you want to remove ALL samples?\n\n'
            'This will permanently delete all data and reset the application.\n'
            'This action cannot be undone.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                _removed_count = len(self.sample_to_folder_map)
                self.user_action_logger.log_action(
                    'DATA_OP', f'Removed all samples ({_removed_count})',
                    {'count': _removed_count,
                     'samples': list(self.sample_to_folder_map.keys())})
                self.reset_data_structures()

                self.status_label.setText("All samples removed. Application reset.")

                self.unsaved_changes = True

                QMessageBox.information(self, "All Samples Removed",
                                        "All samples have been removed and the application has been reset.")

            except Exception as e:
                error_msg = f"Error removing all samples: {e!s}"
                self.status_label.setText(error_msg)
                QMessageBox.critical(self, "Removal Error", error_msg)

    def sample_table_key_press(self, event):
        """Handle keyboard navigation in sample table."""
        current_row = self.sample_table.currentRow()

        if event.key() == Qt.Key.Key_Up:
            if current_row > 0:
                self.sample_table.setCurrentCell(current_row - 1, 0)
                item = self.sample_table.item(current_row - 1, 0)
                self.on_sample_selected(item)
        elif event.key() == Qt.Key.Key_Down:
            if current_row < self.sample_table.rowCount() - 1:
                self.sample_table.setCurrentCell(current_row + 1, 0)
                item = self.sample_table.item(current_row + 1, 0)
                self.on_sample_selected(item)
        elif event.key() == Qt.Key.Key_Tab:
            self.parameters_table.setFocus()
            if self.parameters_table.currentRow() < 0 and self.parameters_table.rowCount() > 0:
                self.parameters_table.setCurrentCell(0, 0)
                self.parameters_table_clicked(0, 0)
        else:
            QTableWidget.keyPressEvent(self.sample_table, event)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------element isotope selection--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def _refresh_periodic_table_sample(self):
        """Point the periodic table at the sample that is open.

        This takes a while, so it is only done for a table that is on screen
        or about to be shown.
        """
        ptw = self.periodic_table_widget
        if ptw is None or not hasattr(ptw, 'set_sample_context'):
            return
        name = self.current_sample
        if not name and self.sample_to_folder_map:
            name = next(iter(self.sample_to_folder_map))
        sample = self.samples.get(name)
        if sample is not None:
            sample_info.complete(sample)
        ptw.set_sample_context(name, sample_info.masses(sample), sample_info.blanking(sample),
                               acquisition=sample_info.acquisition(sample))

    @log_user_action('DIALOG_OPEN', 'Opened periodic table')
    def show_periodic_table(self):
        """Display periodic table for element selection."""
        self.user_action_logger.log_dialog_open('Periodic Table', 'Element Selection')
        if self.all_masses is None or len(self.all_masses) == 0:
            QMessageBox.warning(
                self,
                "No Data Loaded",
                "Please load data files first before opening the periodic table."
            )
            return

        if not self.periodic_table_widget:
            self.periodic_table_widget = PeriodicTableWidget()
            self.periodic_table_widget.selection_confirmed.connect(self.handle_isotopes_selected)

            self.periodic_table_widget.update_available_masses(self.all_masses)

            if self.selected_isotopes:
                self._update_periodic_table_selections()

        self._refresh_periodic_table_sample()
        self.periodic_table_widget.show()
        self.periodic_table_widget.raise_()

    def show_periodic_table_after_load(self):
        """Show periodic table after data is loaded.

        Someone who works in a calibration window sees it on coming back to
        the main window, and not at all after choosing the isotopes there.
        """
        if not self.periodic_table_widget:
            self.periodic_table_widget = PeriodicTableWidget()
            self.periodic_table_widget.selection_confirmed.connect(self.handle_isotopes_selected)
        if hasattr(self, 'all_masses') and self.all_masses:
            self.periodic_table_widget.update_available_masses(self.all_masses)
        self.update_sample_table()

        sensitivity = self.ionic_calibration_window
        if sensitivity is not None and self.all_masses:
            sensitivity.all_masses = self.all_masses
            sensitivity.update_periodic_table()
        if self._isotopes_waiting is not None:
            return
        self._periodic_table_waiting = True
        if not self._works_in_calibration():
            self._show_waiting_periodic_table()

    def _works_in_calibration(self):
        """Whether a calibration window is open and the main window is not in front."""
        return not self.isActiveWindow() and any(
            window is not None and window.isVisible() and not window.isMinimized()
            for window in (self.ionic_calibration_window, self.transport_rate_window))

    def _show_periodic_table_soon(self):
        """Show the waiting periodic table once this event is handled."""
        if self._window_alive():
            QTimer.singleShot(0, self._show_waiting_periodic_table)

    def _show_waiting_periodic_table(self):
        """Show the periodic table that waited for the user to come back."""
        if self._window_alive() and self._periodic_table_waiting and self.periodic_table_widget:
            self._periodic_table_waiting = False
            self._refresh_periodic_table_sample()
            self.periodic_table_widget.show()
            self.periodic_table_widget.raise_()

    def _add_isotopes_from_reserve(self, newly_added):
        """Add newly selected isotopes without going back to the raw data when possible.

        For every sample, each new isotope is taken from a channel already in
        memory when one lies within 0.5 Da (isobars such as 58Fe/58Ni), then
        from a channel deselected earlier in this session, otherwise from the
        reserve stored in the open project file.

        Args:
            newly_added (set): (element, isotope) pairs that were just selected.

        Returns:
            dict: Sample name -> list of (element, isotope) pairs that still have
            to be read from the raw data. Samples with no data loaded yet (a
            fresh session) always get every pair.
        """
        from save_export.isotope_reserve import match_reserve_masses, read_reserve_channels

        pairs = sorted(newly_added, key=lambda pair: pair[1])
        targets = [isotope for _element, isotope in pairs]
        project_path = getattr(self, '_project_filepath', None)
        reserve = getattr(self, 'sample_reserve_masses', None) or {}
        raw_needed = {}

        sample_names = list(self.data_by_sample.keys())
        sample_names += [name for name in self.sample_to_folder_map if name not in self.data_by_sample]

        for sample_name in sample_names:
            if sample_name not in self.data_by_sample:
                raw_needed[sample_name] = list(pairs)
                continue
            sample_data = self.data_by_sample[sample_name]
            new_data = {}

            in_memory = match_reserve_masses(list(sample_data.keys()), targets)
            for target, mass in in_memory.items():
                new_data[target] = sample_data[mass]

            still = [t for t in targets if t not in new_data]
            kept = self.session_reserve.get(sample_name) or {}
            if still and kept:
                for target, mass in match_reserve_masses(list(kept.keys()), still).items():
                    new_data[target] = kept.pop(mass)
                still = [t for t in targets if t not in new_data]
            stored = reserve.get(sample_name, [])
            if still and project_path and stored:
                mapping = match_reserve_masses(stored, still)
                if mapping:
                    try:
                        channels = read_reserve_channels(project_path, sample_name, set(mapping.values()))
                        for target, mass in mapping.items():
                            new_data[target] = channels[mass]
                    except Exception:
                        self.logger.exception(f"Could not read reserve isotopes for {sample_name}")

            if new_data:
                self.handle_new_elements_finished(new_data, None, None, sample_name)

            missing = [(element, isotope) for element, isotope in pairs if isotope not in new_data]
            if missing:
                raw_needed[sample_name] = missing

        return raw_needed

    def _progress_ui_alive(self):
        """Whether the status-bar progress bar and label still exist.

        They are deleted with the window, which can be closed while samples
        are processed in a nested event loop.

        Returns:
            bool: True while both widgets are alive.
        """
        bar = getattr(self, 'progress_bar', None)
        label = getattr(self, 'status_label', None)
        return (bar is not None and label is not None
                and shiboken6.isValid(bar) and shiboken6.isValid(label))

    def _set_progress(self, value=None, visible=None):
        """Update the status-bar progress bar unless it was already deleted.

        Args:
            value (int | None): New value.
            visible (bool | None): New visibility.
        """
        if not self._progress_ui_alive():
            return
        if visible is not None:
            self.progress_bar.setVisible(visible)
        if value is not None:
            self.progress_bar.setValue(value)

    def _set_status(self, text):
        """Show a status-bar message unless the label was already deleted.

        Args:
            text (str): Message.
        """
        if self._progress_ui_alive():
            self.status_label.setText(text)

    @busy_while("Loading elements", delay=0.25, beside=WHILE_LOADING)
    def handle_isotopes_selected(self, selected_isotopes):
        """Handle confirmed isotope selections from periodic table."""
        self._change_isotopes(selected_isotopes)

    def _isotopes_chosen_in_calibration(self, selected_isotopes):
        """Use the isotopes chosen in the sensitivity window for the samples too.

        While samples load, this waits until they are loaded.

        Args:
            selected_isotopes (dict): ``{element: [mass, ...]}``.
        """
        self._isotopes_waiting = {e: list(m) for e, m in selected_isotopes.items()}

        def use_them():
            if self._window_alive() and self._isotopes_waiting is not None:
                chosen, self._isotopes_waiting = self._isotopes_waiting, None
                self.handle_isotopes_selection_from_calibration(chosen)

        when_free("isotopes from the sensitivity window", use_them)

    @busy_while("Loading elements", delay=0.25, beside=WHILE_LOADING)
    def handle_isotopes_selection_from_calibration(self, selected_isotopes):
        """Handle isotope selections from ionic calibration window."""
        self._periodic_table_waiting = False
        self._change_isotopes(selected_isotopes, from_calibration=True)
        if self._window_alive() and self.periodic_table_widget:
            self._update_periodic_table_selections()

    def _keep_old_isotopes(self, old_isotopes, from_calibration):
        """Go back to the isotopes selected before a change that did not work out.

        Args:
            old_isotopes (dict): ``{element: [mass, ...]}`` before the change.
            from_calibration (bool): The change came from the sensitivity window.
        """
        self.selected_isotopes = old_isotopes.copy()
        self._set_progress(visible=False)
        self.detection_panel.refresh()
        if not from_calibration:
            if self.periodic_table_widget:
                self._update_periodic_table_selections()
        elif self.ionic_calibration_window:
            self.ionic_calibration_window.selected_isotopes = old_isotopes.copy()
            self.ionic_calibration_window.update_periodic_table()

    def _change_isotopes(self, selected_isotopes, from_calibration=False):
        """Load the isotopes that were added and take out the ones that were removed.

        Args:
            selected_isotopes (dict): ``{element: [mass, ...]}`` from now on.
            from_calibration (bool): They were chosen in the sensitivity window.
        """
        try:
            is_project_loading = (
                    hasattr(self, '_loading_project') and
                    getattr(self, '_loading_project', False)
            )

            if self.pending_csv_processing and self.csv_config and not from_calibration:
                self.process_csv_files_with_isotopes(selected_isotopes)

            if not is_project_loading:
                self._set_progress(visible=True)
                self._set_progress(value=0)
                self._set_status("Processing element changes...")
                QApplication.processEvents()

            old_isotopes = set()
            old_isotopes_dict = {}
            for element, isotopes in self.selected_isotopes.items():
                old_isotopes_dict[element] = list(isotopes)
                for isotope in isotopes:
                    old_isotopes.add((element, isotope))

            new_isotopes = set()
            for element, isotopes in selected_isotopes.items():
                for isotope in isotopes:
                    new_isotopes.add((element, isotope))

            newly_added = new_isotopes - old_isotopes
            removed_isotopes = old_isotopes - new_isotopes

            self.selected_isotopes = selected_isotopes.copy()

            if removed_isotopes:
                self._set_status("Removing deselected elements...")
                QApplication.processEvents()

                for sample_name in self.data_by_sample:
                    sample_data = self.data_by_sample[sample_name]
                    kept = self.session_reserve.setdefault(sample_name, {})
                    for element, isotope in removed_isotopes:
                        mass_to_remove = None
                        for mass in list(sample_data.keys()):
                            if abs(mass - isotope) < 0.001:
                                mass_to_remove = mass
                                break
                        if mass_to_remove is not None:
                            kept[mass_to_remove] = sample_data.pop(mass_to_remove)
                detection.drop_isotopes(
                    self, [Isotope(mass, element).name for element, mass in removed_isotopes])

            raw_needed = {}
            if newly_added and not self.pending_csv_processing:
                raw_needed = self._add_isotopes_from_reserve(newly_added)

            if raw_needed and self.folder_paths and not self.pending_csv_processing:
                all_accessible, inaccessible_samples = self.verify_all_data_sources(raw_needed.keys())

                if not all_accessible:
                    self._set_status("Data sources not accessible. Please reconnect external drives.")
                    self._set_progress(visible=False)

                    while not all_accessible:
                        retry = self.prompt_reconnect_data_source(inaccessible_samples)

                        if not retry:
                            QMessageBox.warning(
                                self,
                                "Operation Cancelled",
                                "New elements were not added because data sources are not accessible.\n\n"
                                "Please reconnect your data sources and try again."
                            )
                            self._keep_old_isotopes(old_isotopes_dict, from_calibration)
                            self._set_status("Element addition cancelled - data sources not accessible")
                            return

                        all_accessible, inaccessible_samples = self.verify_all_data_sources(raw_needed.keys())

                        if all_accessible:
                            self._set_status("All data sources are now accessible. Proceeding...")
                            self._set_progress(visible=True)
                            QApplication.processEvents()
                            break

                self._set_progress(value=20)
                self._set_status(f"Processing {len(newly_added)} new elements...")
                QApplication.processEvents()

                jobs = [
                    (sample_name, self.sample_to_folder_map[sample_name],
                     [isotope for _element, isotope in pairs])
                    for sample_name, pairs in raw_needed.items()
                    if sample_name in self.sample_to_folder_map
                    and not str(self.sample_to_folder_map[sample_name]).endswith('.csv')
                ]
                try:
                    if jobs and not self._read_signals(jobs, begin=20, stop_when_lost=True):
                        return
                except SourceLostError as lost:
                    QMessageBox.critical(
                        self,
                        "Data Source Lost",
                        f"Lost access to data source for sample '{lost.sample}' during processing.\n\n"
                        f"Path: {lost.path}\n\n"
                        "Please reconnect the drive and try again."
                    )
                    self._keep_old_isotopes(old_isotopes_dict, from_calibration)
                    return

            if not self.pending_csv_processing:
                self._set_progress(value=100)
                self._set_progress(visible=False)

                if newly_added:
                    self._set_status(f"Added {len(newly_added)} new elements")
                elif removed_isotopes:
                    self._set_status(f"Removed {len(removed_isotopes)} elements")
                else:
                    self._set_status("Element selection updated")
            else:
                self._set_status("Processing CSV files with selected isotopes...")

            QApplication.processEvents()

            if not self.current_sample and self.data_by_sample:
                first_sample = next(iter(self.data_by_sample.keys()))
                self.current_sample = first_sample

            if self.current_sample and self.sample_table.rowCount() > 0:
                self.sample_table.selectRow(0)
                self.on_sample_selected(self.sample_table.item(0, 0))
                if self.parameters_table.rowCount() > 0:
                    self.parameters_table.selectRow(0)
                    self.parameters_table_clicked(0, 0)
            else:
                self.detection_panel.refresh()

        except Exception as e:
            self.logger.exception("Error while changing the isotopes")
            self._set_progress(visible=False)

        if (newly_added or removed_isotopes) and not is_project_loading:
            self._mark_results_changed()
        self.unsaved_changes = True

    ISOTOPE_MATCH_TOLERANCE = 0.5

    def find_closest_isotope(self, target_mass, data=None, tolerance=None):
        """Find the channel in a sample's data that carries one isotope.

        The channel is looked up in ``data`` when given, and in the sample on
        screen otherwise. Passing the sample's own data matters whenever
        several samples are processed in a row: resolving every sample against
        the one currently displayed returns that sample's masses, so a sample
        holding different channels appears to hold none at all.

        A match must also be within ``tolerance`` atomic mass units. Taking the
        nearest key unconditionally always returns something, so an isotope
        that is simply absent would silently bind to the closest other element.

        Args:
            target_mass (float): Isotope mass being looked for.
            data (dict | None): Channels to search, or None for the open sample.
            tolerance (float | None): Largest accepted difference in amu.

        Returns:
            float or None: The matching mass key, or None when there is none.
        """
        source = self.data if data is None else data
        if not source:
            return None
        limit = self.ISOTOPE_MATCH_TOLERANCE if tolerance is None else tolerance
        closest = min(source.keys(), key=lambda x: abs(x - target_mass))
        if abs(closest - target_mass) > limit:
            return None
        return closest

    @property
    def data(self):
        """The signals of the open sample, by mass."""
        return self.data_by_sample.get(self.current_sample) or {}

    @property
    def time_array(self):
        """The time of each point of the open sample in seconds, or None."""
        return self.time_array_by_sample.get(self.current_sample)

    @property
    def detected_peaks(self):
        """The detected peaks of the open sample, by isotope."""
        return self.sample_detected_peaks.get(self.current_sample) or {}

    @property
    def multi_element_particles(self):
        """The particles of the open sample."""
        return self.sample_particle_data.get(self.current_sample) or []

    @property
    def isotopes(self):
        """list[Isotope]: The selected isotopes, in the order of the selection."""
        return isotopes_of(self.selected_isotopes)

    def isotope_named(self, name):
        """The selected isotope with a name.

        Args:
            name (str): Such as ``"56Fe"``.

        Returns:
            Isotope | None: None when no selected isotope has this name.
        """
        return isotopes_by_name(self.selected_isotopes).get(name)

    def _update_periodic_table_selections(self):
        """Update periodic table with current isotope selections.

        Every selected isotope of an element is marked, not only the last
        one: the first is selected on its own, the others are added to it.
        """
        for element_symbol, isotopes in self.selected_isotopes.items():
            if element_symbol in self.periodic_table_widget.buttons:
                button = self.periodic_table_widget.buttons[element_symbol]
                display = button.isotope_display
                if not display:
                    continue
                for n, isotope in enumerate(isotopes):
                    if n == 0:
                        display.select_preferred_isotope(isotope)
                    elif ((element_symbol, isotope) not in display.selected_isotopes
                          and isotope in display.mass_labels):
                        display.on_isotope_clicked(display.mass_labels[isotope], isotope)

                        # ----------------------------------------------------------------------------------------------------------

    # ------------------------------------detection parameters--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def open_isotope_named(self, name):
        """Open an isotope, and select its row in the detection settings.

        Args:
            name (str): Such as ``"56Fe"``.
        """
        row = self.parameters_table.row_of(name)
        if row >= 0:
            self.parameters_table.selectRow(row)
            self.parameters_table_clicked(row, 0)

    def parameters_table_clicked(self, row, _column):
        """Open the isotope in a row of the detection settings."""
        item = self.parameters_table.item(row, 0) if row >= 0 else None
        isotope = self.isotope_named(item.text()) if item else None
        if isotope is None:
            return
        self.open_isotope = isotope
        self.results_panel.show_peaks()
        self.summary_panel.refresh()
        self.plot_panel.refresh()

    def detect_particles(self):
        """Detect the isotopes that wait, see :meth:`ui.panels.detection.DetectionPanel.detect`."""
        self.detection_panel.detect()

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------results display--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def _show_results(self, row=-1):
        """Show the particles of the open sample and one of its isotopes.

        Args:
            row (int): Row of the isotope in the detection settings, -1 when
                there is none to plot.
        """
        self.results_panel.show_particles()
        if row >= 0:
            self.parameters_table_clicked(row, 0)
        else:
            self.results_panel.show_peaks()
            self.summary_panel.refresh()
            self.plot_panel.refresh()

    @log_user_action('CLICK', 'Opened results dialog')
    def show_results(self):
        """Display particle detection results in canvas dialog."""
        if not self.current_sample or not self.sample_particle_data.get(self.current_sample):
            self.user_action_logger.log_action('ERROR', 'Attempted to show results with no data')
            QMessageBox.warning(self, "No Data", "No particle data available. Please run particle detection first.")
            return

        for sample_name in list(self.sample_particle_data.keys()):
            if self.sample_particle_data[sample_name]:
                update_amounts(self, sample_name)

        self.sample_mean_signal = mean_signals(self)

        if self.canvas_results_dialog is None:
            self.canvas_results_dialog = CanvasResultsDialog(self)
            self.take_changed_samples()
        elif getattr(self, '_results_attention', False):
            self.canvas_results_dialog.refresh_data(self.take_changed_samples())
        self.canvas_results_dialog.showMaximized()
        self.canvas_results_dialog.raise_()
        self.canvas_results_dialog.activateWindow()
        self.maybe_prompt_dilution()
        self._set_results_attention(False)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------visualization--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def show_signal_selector(self):
        """Display signal selector dialog for multi-signal view."""
        self.user_action_logger.log_dialog_open('Signal Selector', 'Multi-Signal View')
        if not self.selected_isotopes:
            QMessageBox.warning(self, "No Elements", "Please select elements first.")
            return

        if not self.current_sample or not self.data:
            QMessageBox.warning(self, "No Data", "Please load data first.")
            return

        dialog = SignalSelectorDialog(self, self)
        dialog.exec()
        release_window(dialog)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------calibration--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def open_transport_rate_calibration(self):
        """Open the transport rate window (see :mod:`ui.dialogs.calibration`)."""
        calibration_ui.open_transport_rate(self)

    def open_ionic_calibration(self):
        """Open the sensitivity window (see :mod:`ui.dialogs.calibration`)."""
        calibration_ui.open_sensitivity(self)

    def show_calibration_info(self):
        """Show the results of every calibration, and use the methods chosen there."""
        if calibration_ui.show_information(self):
            self._calibration_changed()

    def handle_calibration_result(self, method, calibration_data):
        """Use the result of a calibration window (see :func:`app.calibration.take_result`)."""
        take_result(self, method, calibration_data)
        self._calibration_changed()

    def _calibration_changed(self):
        """Show what depends on the calibration again, and ask to save it."""
        self.summary_panel.refresh()
        self._mark_results_changed()
        self.unsaved_changes = True

    def calculate_mass_limits(self):
        """Work out the detection limits again (see :func:`app.calibration.update_limits`)."""
        update_limits(self)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------mass fraction and calculation--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def open_mass_fraction_calculator(self):
        """Open the mass fraction calculator (see :mod:`ui.dialogs.calibration`)."""
        calibration_ui.open_mass_fractions(self)

    def handle_mass_fractions_updated(self, data):
        """Use the compounds of the calculator (see :func:`app.calibration.take_compounds`)."""
        take_compounds(self, data)
        samples = data.get('selected_samples', [])
        used_for = "all samples" if data['apply_to_all'] else f"{len(samples)} selected samples"
        self.status_label.setText(
            f"Mass fractions of {len(data['mass_fractions'])} elements updated for {used_for}")
        self._calibration_changed()

    def mass_to_diameter(self, mass_fg, density):
        """Diameter of a sphere (see :func:`core.calibration.amounts.sphere_diameter`)."""
        return sphere_diameter(mass_fg, density)

    def get_sample_dilution(self, sample_name):
        """
        Return the dilution factor stored for a sample.

        Args:
            sample_name (str): Sample identifier.

        Returns:
            float: Dilution factor, defaulting to 1.0 when unset.
        """
        return utils.dilution.get_sample_dilution(self, sample_name)

    def set_sample_dilution(self, sample_name, factor):
        """Store the dilution factor for a sample.

        Args:
            sample_name (str): Sample identifier.
            factor (float): Dilution factor to store.
        """
        utils.dilution.set_sample_dilution(self, sample_name, factor)

    def effective_volume_ml(self, sample_name, element_key=None):
        """
        Return the analyzed sample volume in millilitres for a sample.

        Args:
            sample_name (str): Sample identifier.
            element_key (str): Optional isotope, such as ``"56Fe"``, for element scope exclusions.

        Returns:
            float: Effective analyzed volume in millilitres. Manual
            exclusion regions and the time windows flagged by the
            detector linear-range filter are both subtracted exactly
            inside utils.dilution.
        """
        return utils.dilution.effective_volume_ml(self, sample_name, element_key)

    def particles_per_ml(self, sample_name, particle_count, element_key=None, apply_dilution=True):
        """
        Return the particle number concentration in particles per millilitre.

        Args:
            sample_name (str): Sample identifier.
            particle_count (int): Number of particles for the quantity of interest.
            element_key (str): Optional isotope, such as ``"56Fe"``, for element scope exclusions.
            apply_dilution (bool): Multiply by the sample dilution factor when True.

        Returns:
            float: Concentration in particles per millilitre.
        """
        return utils.dilution.particles_per_ml(
            self, sample_name, particle_count, element_key, apply_dilution)

    def has_transport_rate(self):
        """
        Report whether a transport rate calibration is available.

        Returns:
            bool: True when an average transport rate greater than zero exists.
        """
        return utils.dilution.has_transport_rate(self)

    def open_dilution_factor_dialog(self):
        """Open the per sample dilution factor editor dialog."""
        tools.dilution_utils.open_dilution_factor_dialog(self)

    def _units_changed(self, *_):
        """Show the summary in the units that were chosen."""
        self.summary_panel.refresh()

    def open_settings(self):
        """Open the Settings window (theme, units, auto save, updates and privacy)."""
        from ui.dialogs.settings_dialog import open_settings
        open_settings(self)

    def maybe_prompt_dilution(self):
        """Show the one time dilution correction prompt when appropriate."""
        tools.dilution_utils.maybe_prompt_dilution(self)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------progress and status--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def update_progress(self, value):
        """Update progress bar value."""
        self.progress_bar.setValue(value)

    def update_sample_progress(self, thread_progress, sample_name, current_sample, total_samples):
        """Update progress bar for sample processing."""
        sample_increment = 100 / total_samples
        thread_contribution = (thread_progress / 100) * sample_increment
        base_progress = sample_increment * (current_sample - 1)
        overall_progress = int(base_progress + thread_contribution)
        self.progress_bar.setValue(overall_progress)
        self.status_label.setText(
            f"Processing sample {current_sample}/{total_samples}: {sample_name} ({thread_progress}%)")
        QApplication.processEvents()

    def update_element_progress(self, thread_progress, sample_name, current_sample, total_samples):
        """Update progress bar during element processing."""
        sample_increment = 100 / total_samples
        thread_contribution = (thread_progress / 100) * sample_increment
        base_progress = sample_increment * (current_sample - 1)
        overall_progress = int(base_progress + thread_contribution)
        self.progress_bar.setValue(overall_progress)
        self.status_label.setText(
            f"Processing elements for sample {current_sample}/{total_samples}: {sample_name} ({thread_progress}%)")
        QApplication.processEvents()

    def log_status(self, message, level='info', context=None):
        """Update status bar and log message with context."""
        self.status_label.setText(message)

        if hasattr(self, 'logger'):
            if context is None:
                context = {}
                if hasattr(self, 'current_sample') and self.current_sample:
                    context['current_sample'] = self.current_sample
                if hasattr(self, 'selected_isotopes') and self.selected_isotopes:
                    context['element_count'] = sum(len(isotopes) for isotopes in self.selected_isotopes.values())

            if level == 'error':
                record = logging.LogRecord(
                    name=self.logger.name, level=logging.ERROR, pathname='', lineno=0,
                    msg=message, args=(), exc_info=None
                )
            elif level == 'warning':
                record = logging.LogRecord(
                    name=self.logger.name, level=logging.WARNING, pathname='', lineno=0,
                    msg=message, args=(), exc_info=None
                )
            elif level == 'debug':
                record = logging.LogRecord(
                    name=self.logger.name, level=logging.DEBUG, pathname='', lineno=0,
                    msg=message, args=(), exc_info=None
                )
            else:
                record = logging.LogRecord(
                    name=self.logger.name, level=logging.INFO, pathname='', lineno=0,
                    msg=message, args=(), exc_info=None
                )

            record.context = context
            self.logger.handle(record)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------project management--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    @log_user_action('MENU', 'File -> Save Project')
    def save_project(self):
        """Save the current project.

        Writes silently over the project's current file when it has already been
        saved once; falls back to a Save-As dialog for a never-saved project.

        Returns:
            bool: True if save was successful
        """
        self.user_action_logger.log_menu_action('File', 'Save Project')

        def _after(success):
            self.user_action_logger.log_file_operation(
                'Project Save',
                'project.itp',
                success=success
            )
            if success:
                self.notify("Project saved", "success")

        self.project_manager.save_project(on_complete=_after)

    def save_project_as(self):
        """Save the current project under a new filename (always prompts)."""
        self.user_action_logger.log_menu_action('File', 'Save Project As')

        def _after(success):
            self.user_action_logger.log_file_operation(
                'Project Save As',
                'project.itp',
                success=success
            )
            if success:
                self.notify("Project saved", "success")

        self.project_manager.save_project(on_complete=_after, save_as=True)

    def _do_undo(self):
        """Step back to the previous editable-input state (Cmd/Ctrl+Z)."""
        mgr = getattr(self, '_undo_manager', None)
        if mgr is not None:
            mgr.undo()

    def _do_redo(self):
        """Step forward again after an undo (Cmd/Ctrl+Shift+Z)."""
        mgr = getattr(self, '_undo_manager', None)
        if mgr is not None:
            mgr.redo()

    @log_user_action('MENU', 'File -> Load Project')
    def load_project(self, filepath: str | None = None):
        """Load project from file.

        Returns:
            bool: True if load was successful
        """
        # self.user_action_logger.log_menu_action('File', 'Load Project')
        result = self.project_manager.load_project(filepath=filepath)

        self.user_action_logger.log_file_operation(
            'Project Load',
            'project file',
            success=result
        )
        if result:
            self.notify("Project loaded", "success")
        return result

    # ------------------------------------------------------------------
    # Detector linear-range (saturation) filter
    # ------------------------------------------------------------------
    def _sync_saturation_filter_ui(self):
        """Match the linear-range filter button to its state, e.g. after loading a project."""
        saturation_ui.sync_button(self)

    def on_saturation_filter_toggled(self, checked):
        """Switch the linear-range filter on or off from its button.

        Args:
            checked (bool): New button state.
        """
        saturation_ui.on_toggled(self, checked)

    def configure_saturation_filter(self):
        """Open the linear-range filter settings dialog."""
        saturation_ui.configure(self)

    def show_open_sample(self):
        """Show the open isotope and the particles again, after the peaks of the sample changed."""
        shown = self.open_isotope
        self._show_results(self.parameters_table.row_of(shown.name) if shown is not None else -1)

    def export_data(self):
        """Export all data using external export utility."""
        self.user_action_logger.log_action(
            'FILE_OP', 'Export data triggered',
            {'sample_count': len(self.sample_to_folder_map),
             'current_sample': self.current_sample})
        from save_export.export_utils import export_data
        export_data(self)

    def _offer_crash_recovery(self):
        """Offer to reload an autosave snapshot left behind by a crashed session."""
        try:
            from save_export.autosave import AutosaveManager
            found = AutosaveManager.find_recovery_files()
        except Exception:
            _itk_log.exception("Handled exception in _offer_crash_recovery")
            return
        if not found:
            return

        path, when = found[0]
        leftovers = [p for p, _ in found]
        ts = when.strftime("%Y-%m-%d %H:%M")
        reply = QMessageBox.question(
            self,
            "Recover unsaved session?",
            "IsotopeTrack didn't close normally last time.\n\n"
            f"An autosaved session from {ts} was found. Recover it?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.project_manager.load_project(filepath=str(path))
                AutosaveManager.apply_light_overlay(self, str(path))
                self.unsaved_changes = True
            except Exception:
                _itk_log.exception("Handled exception in _offer_crash_recovery")
                QMessageBox.warning(
                    self, "Recovery failed",
                    "The autosaved session could not be loaded.")
                return
        from save_export.autosave import AutosaveManager
        AutosaveManager.discard_recovery_files(leftovers)

    def closeEvent(self, event):
        """Handle application close event with unsaved changes check."""
        if self.unsaved_changes:
            reply = QMessageBox.question(
                self,
                'Save Project?',
                'You have unsaved changes. Would you like to save your project before closing?',
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                QMessageBox.Save
            )
            if reply == QMessageBox.Save:
                saved = self.project_manager.save_project(blocking=True)
                if not saved:
                    event.ignore()
                    return
            elif reply == QMessageBox.Cancel:
                event.ignore()
                return
        self.logger.info("Window closing")
        export_thread = getattr(self, '_export_thread', None)
        if export_thread is not None and export_thread.isRunning():
            # Half-written CSVs are worse than a moment's wait, so let the
            # current file finish rather than killing the thread outright.
            export_thread.cancel()
            if not export_thread.wait(10000):
                _itk_log.warning("Export thread did not stop before shutdown")

        if getattr(self, '_autosave', None) is not None:
            self._autosave.stop()
            self._autosave.clear()

        if getattr(self, '_undo_manager', None) is not None:
            self._undo_manager.stop()

        for timer in self.findChildren(QTimer):
            timer.stop()

        try:
            theme.themeChanged.disconnect(self.apply_theme)
        except (RuntimeError, TypeError):
            _itk_log.exception("Handled exception in closeEvent")
        try:
            units.unitsChanged.disconnect(self._units_changed)
        except (RuntimeError, TypeError):
            _itk_log.exception("Handled exception in closeEvent")

        if getattr(self, 'periodic_table_widget', None) is not None:
            self.periodic_table_widget.close()
            self.periodic_table_widget = None

        if getattr(self, 'transport_rate_window', None) is not None:
            self.transport_rate_window.close()
            self.transport_rate_window = None

        if getattr(self, 'ionic_calibration_window', None) is not None:
            self.ionic_calibration_window.close()
            self.ionic_calibration_window = None

        if getattr(self, 'canvas_results_dialog', None):
            self.canvas_results_dialog.close()
            self.canvas_results_dialog = None

        if getattr(self, 'csv_thread', None) is not None:
            if self.csv_thread.isRunning():
                self.csv_thread.quit()
                self.csv_thread.wait(3000)
            self.csv_thread = None

        app = QApplication.instance()
        if hasattr(app, 'main_windows'):
            try:
                app.main_windows.remove(self)
            except ValueError:
                _itk_log.exception("Handled exception in closeEvent")

        try:
            self.reset_data_structures()
        except Exception:
            _itk_log.exception("Error releasing data on close")

        if not getattr(app, 'main_windows', []):
            app.quit()

        event.accept()

        self.deleteLater()
        QTimer.singleShot(0, gc.collect)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------help and documentation--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def show_user_guide(self):
        """Display user guide dialog."""
        self.help_manager.show_user_guide()

    def show_detection_methods(self):
        """Display detection methods information dialog."""
        self.help_manager.show_detection_methods()

    def show_calibration_methods(self):
        """Display calibration methods information dialog."""
        self.help_manager.show_calibration_methods()

    def show_about_dialog(self):
        """Display about application dialog."""
        from tools.help_dialogs import AboutDialog
        dialog = AboutDialog(self)
        dialog.exec()
        release_window(dialog)

    def show_log_window(self):
        """Open the application log viewer window."""
        try:
            logging_manager.show_log_window(self)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not open log window: {e!s}")

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------utility functions--------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    def eventFilter(self, obj, event):
        """Handle keyboard navigation for tables.

        Returns:
            bool: True if event was handled, False otherwise
        """
        if event.type() == QEvent.Type.KeyPress:
            if obj == self.sample_table:
                if (event.key() == Qt.Key.Key_Up
                        or event.key() == Qt.Key.Key_Down):
                    current_row = self.sample_table.currentRow()
                    new_row = current_row

                    if event.key() == Qt.Key.Key_Up and current_row > 0:
                        new_row = current_row - 1
                    elif (event.key() == Qt.Key.Key_Down
                          and current_row < self.sample_table.rowCount() - 1):
                        new_row = current_row + 1

                    if new_row != current_row:
                        self.sample_table.setCurrentCell(new_row, 0)
                        item = self.sample_table.item(new_row, 0)
                        if item:
                            self.on_sample_selected(item)
                        return True

                elif event.key() == Qt.Key.Key_Tab:
                    self.parameters_table.setFocus()
                    if self.parameters_table.currentRow() < 0 and self.parameters_table.rowCount() > 0:
                        self.parameters_table.setCurrentCell(0, 0)
                        self.parameters_table_clicked(0, 0)
                    return True

            elif obj == self.parameters_table:
                if (event.key() == Qt.Key.Key_Up
                        or event.key() == Qt.Key.Key_Down):
                    current_row = self.parameters_table.currentRow()
                    new_row = current_row

                    if event.key() == Qt.Key.Key_Up and current_row > 0:
                        new_row = current_row - 1
                    elif (event.key() == Qt.Key.Key_Down
                          and current_row
                          < self.parameters_table.rowCount() - 1):
                        new_row = current_row + 1

                    if new_row != current_row:
                        self.parameters_table.setCurrentCell(new_row, 0)
                        self.parameters_table_clicked(new_row, 0)
                        return True

                elif (event.key() == Qt.Key.Key_Tab
                      and Qt.KeyboardModifier.ShiftModifier
                      & event.modifiers()):
                    self.sample_table.setFocus()
                    return True

        return super().eventFilter(obj, event)

    def clear_all_displays(self):
        """Clear all display elements when no samples available."""
        self.parameters_table.setRowCount(0)
        self._show_results()
        self.status_label.setText("No samples available. Please load data to continue.")


if __name__ == "__main__":
    """
    initializes MainWindow, and starts event loop.
    """
    from PySide6.QtCore import QCoreApplication

    QCoreApplication.setAttribute(
        Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

    app = QApplication(sys.argv)
    theme.sync_with_system()
    main_window = MainWindow()
    main_window.showMaximized()
    sys.exit(app.exec())
