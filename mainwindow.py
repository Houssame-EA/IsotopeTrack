from __future__ import annotations
import sys
import gc
from pathlib import Path
import shiboken6

from PySide6.QtWidgets import (QApplication, QMainWindow, QPushButton, QVBoxLayout, QScrollArea,
                               QProgressBar, QLabel, QHBoxLayout, QSizePolicy, QMessageBox, QGroupBox)

from tools.mass_fraction_utils import MassFractionService, CompoundDatabase
from PySide6.QtCore import (Qt, QTimer, QParallelAnimationGroup, QPropertyAnimation, QEasingCurve, QSize, QPoint,
                            QEvent, QSettings)
from PySide6.QtGui import QGuiApplication
import pyqtgraph as pg
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QWidget
import tools.dilution_utils
import utils.dilution
from utils.unit import units
from tools.periodic_table_utils.periodic_table_info import PeriodicTableInfo
from calibration_methods import calibration_registry
from processing.peak_detection import PeakDetection
from core.calibration.amounts import sphere_diameter
from core.model import (
    Calibration,
    install_legacy_attributes,
    isotopes_by_name,
    isotopes_of,
)
from core.detection.settings import DEFAULT_SIGMA
from app.amounts import update_amounts
from app.results import mean_signals
from app.calibration import (
    install_window_attributes as install_calibration_attributes,
    take_compounds,
    take_result,
    update_limits,
)
from app.saturation import SaturationFilter, install_window_attributes as install_saturation_attributes
from app.window_attributes import forward_attributes
from ui import importing
from ui.dialogs import saturation as saturation_ui
from app.isobaric import IsobaricCorrector, install_window_attributes as install_isobaric_attributes
from ui.dialogs import calibration as calibration_ui
from ui.dialogs import isobaric as isobaric_ui
from ui.attention import set_attention
from ui.busy_lock import unless_busy, when_free
from ui.isotope_chooser import IsotopeChooser
from ui.panels.detection import DetectionPanel, install_window_attributes as install_detection_attributes
from ui.panels.plots import PlotPanel, install_window_attributes as install_plot_attributes
from ui.panels.results import ResultsPanel
from ui.panels.samples import SampleList
from ui.panels.summary import SummaryPanel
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
    sidebar_toggle_button_qss,
    progress_bar_qss,
)

_itk_log = logging.getLogger("IsotopeTrack.mainwindow")


@install_legacy_attributes
@install_saturation_attributes
@install_isobaric_attributes
@install_calibration_attributes
@install_detection_attributes
@install_plot_attributes
@forward_attributes("isotope_chooser", {"periodic_table_widget": "table"})
class MainWindow(QMainWindow):
    isotope_chooser = None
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
        self.current_sample = None
        self.all_masses = None
        self.isotope_chooser = IsotopeChooser(self)
        self.selected_isotopes = {}
        self.open_isotope = None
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
        self.all_masses = None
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

        self.sample_table = SampleList(self)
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
        """Open another main window, for a project of its own.

        Returns:
            MainWindow: The new window.
        """
        self.user_action_logger.log_action('NEW_WINDOW', 'Opened new analysis window')

        new_window = MainWindow()
        new_window.showMaximized()
        new_window.raise_()
        new_window.activateWindow()

        self.status_label.setText("Opened new analysis window")
        return new_window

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
        self.sample_table.apply_theme(glass)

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
            if self.isotope_chooser is not None and self.isotope_chooser.waiting:
                when_free("periodic table", self.isotope_chooser.show_soon)
        super().changeEvent(event)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------samples --------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    @log_user_action('MENU', 'File -> Open Folder')
    def select_folder(self):
        """Import samples that the user chooses, see :mod:`ui.importing`."""
        importing.choose_and_import(self)

    def import_samples(self, paths):
        """Import samples, then ask for their isotopes.

        Args:
            paths (list[str]): Run folders, TOFWERK files or data files, all of
                the same kind.
        """
        importing.import_samples(self, paths)

    def on_sample_selected(self, item):
        """Open the sample in a row of the sample list."""
        if item:
            self.open_sample(self.sample_table.item(item.row(), 0).text())

    def open_sample(self, name):
        """Show a sample, with the isotope that is open when it is selected.

        Args:
            name (str): Its name.
        """
        self.user_action_logger.log_action(
            'SAMPLE_SELECT', f"Selected sample: {name}",
            context={'previous_sample': self.current_sample, 'new_sample': name})
        self.current_sample = name
        self.isotope_chooser.follow_sample_on_screen()
        self.detection_panel.refresh()
        row = -1
        if name in self.data_by_sample and self.parameters_table.rowCount() > 0:
            shown = self.open_isotope
            row = max(self.parameters_table.row_of(shown.name), 0) if shown is not None else 0
            self.parameters_table.selectRow(row)
        self._show_results(row)

    # ----------------------------------------------------------------------------------------------------------
    # ------------------------------------isotopes --------------------------------------------
    # ----------------------------------------------------------------------------------------------------------

    @log_user_action('DIALOG_OPEN', 'Opened periodic table')
    def show_periodic_table(self):
        """Show the periodic table, to choose other isotopes."""
        self.isotope_chooser.show()

    def handle_isotopes_selected(self, selected_isotopes):
        """Use the isotopes chosen in the periodic table.

        Args:
            selected_isotopes (dict): ``{element: [mass, ...]}``.
        """
        importing.change_isotopes(self, selected_isotopes)

    def handle_isotopes_from_calibration(self, selected_isotopes):
        """Use the isotopes chosen in the sensitivity window for the samples too.

        Args:
            selected_isotopes (dict): ``{element: [mass, ...]}``.
        """
        importing.isotopes_from_calibration(self, selected_isotopes)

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

    def set_progress(self, value=None, visible=None):
        """Change the progress bar in the status bar, unless the window was closed.

        Args:
            value (int | None): New value.
            visible (bool | None): New visibility.
        """
        if not shiboken6.isValid(self.progress_bar):
            return
        if visible is not None:
            self.progress_bar.setVisible(visible)
        if value is not None:
            self.progress_bar.setValue(value)

    def set_status(self, text):
        """Show a message in the status bar, unless the window was closed.

        Args:
            text (str): The message.
        """
        if shiboken6.isValid(self.status_label):
            self.status_label.setText(text)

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

        self.isotope_chooser.close()

        if getattr(self, 'transport_rate_window', None) is not None:
            self.transport_rate_window.close()
            self.transport_rate_window = None

        if getattr(self, 'ionic_calibration_window', None) is not None:
            self.ionic_calibration_window.close()
            self.ionic_calibration_window = None

        if getattr(self, 'canvas_results_dialog', None):
            self.canvas_results_dialog.close()
            self.canvas_results_dialog = None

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
        """Handle keyboard navigation in the detection settings.

        Returns:
            bool: True if event was handled, False otherwise
        """
        if event.type() == QEvent.Type.KeyPress:
            if obj == self.parameters_table:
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
