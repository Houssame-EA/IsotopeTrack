"""The main window: it holds the open project and puts the parts of the app together.

The parts are the menus (:mod:`ui.menu_bar`), the sidebar (:mod:`ui.sidebar`),
the panels (:mod:`ui.panels`) and the status bar (:mod:`ui.status_bar`). What the
user starts is passed on to them, to the dialogs (:mod:`ui.dialogs`) and to
:mod:`app`. How a window begins and ends is in :mod:`ui.session`.
"""
from __future__ import annotations

import gc
from pathlib import Path

import pyqtgraph as pg
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app import coincidence
from app.calibration import (
    install_window_attributes as install_calibration_attributes,
)
from app.calibration import take_compounds, take_result, update_limits
from app.isobaric import IsobaricCorrector
from app.isobaric import install_window_attributes as install_isobaric_attributes
from app.saturation import SaturationFilter
from app.saturation import install_window_attributes as install_saturation_attributes
from app.window_attributes import forward_attributes
from calibration_methods import calibration_registry
from core.calibration.amounts import sphere_diameter
from core.detection.settings import DEFAULT_SIGMA
from core.model import (
    Calibration,
    MassRules,
    install_legacy_attributes,
    isotopes_by_name,
    isotopes_of,
)
from loading.SIA_manager import SingleIonDistributionManager
from processing.peak_detection import PeakDetection
from results.insights.context import invalidate_context_cache
from save_export.autosave import AutosaveManager
from save_export.export_utils import export_data
from save_export.project_manager import ProjectManager
from tools import window_glass
from tools.help_dialogs import HelpManager
from tools.home_panel import HomePanel
from tools.logging_utils import log_user_action, logging_manager, set_current_window
from tools.mass_fraction_utils import CompoundDatabase, MassFractionService
from tools.periodic_table_utils.periodic_table_info import PeriodicTableInfo
from tools.theme import glass_window_qss, main_window_qss, theme
from tools.toast import ToastManager
from tools.undo_manager import UndoManager
from tools.update_checker import UpdateChecker
from tools.welcome import add_recent_project
from ui import importing, session
from ui.busy_lock import when_free
from ui.dialogs import calibration as calibration_ui
from ui.isotope_chooser import IsotopeChooser
from ui.laser import entry as laser
from ui.menu_bar import MenuBar
from ui.panels.detection import DetectionPanel
from ui.panels.detection import (
    install_window_attributes as install_detection_attributes,
)
from ui.panels.plots import PlotPanel
from ui.panels.plots import install_window_attributes as install_plot_attributes
from ui.panels.results import ResultsPanel
from ui.panels.summary import SummaryPanel
from ui.results_canvas import ResultsCanvas
from ui.results_canvas import install_window_attributes as install_canvas_attributes
from ui.sidebar import Sidebar
from ui.sidebar import install_window_attributes as install_sidebar_attributes
from ui.status_bar import StatusBar
from ui.status_bar import install_window_attributes as install_status_attributes
from ui.warnings.main_window import MainWarnings
from utils import dilution
from utils.unit import units
from widget.plot_look import redraw_axes


@install_legacy_attributes
@install_saturation_attributes
@install_isobaric_attributes
@install_calibration_attributes
@install_sidebar_attributes
@install_plot_attributes
@install_detection_attributes
@install_canvas_attributes
@install_status_attributes
@forward_attributes("isotope_chooser", {"periodic_table_widget": "table"})
class MainWindow(QMainWindow):
    """A window with one project: its samples, their isotopes and what was found in them.

    Attributes:
        samples (SampleStore): Everything that belongs to one sample.
        current_sample (str | None): Name of the sample that is open.
        selected_isotopes (dict[str, list[float]]): The isotopes that are
            analysed, as masses by element.
        open_isotope (Isotope | None): The one that the plot and the tables show.
        all_masses (list[float] | None): Every mass that was measured.
        mass_rules (MassRules): Which measured mass each isotope takes.
        calibration (Calibration): Transport rate and sensitivities.
        unsaved_changes (bool): Something changed since the project was saved.
    """

    isotope_chooser = None
    laser_window = None
    _isotopes_waiting = None
    _glass_active = False
    _was_shown = False

    def __init__(self):
        """Open a window with an empty project."""
        super().__init__()
        app = QApplication.instance()
        app._window_counter = getattr(app, "_window_counter", 0) + 1
        self.window_number = app._window_counter
        self.window_id = f"W{self.window_number}"
        set_current_window(self.window_id)
        self.logger = logging_manager.get_logger("MainWindow")
        self.user_action_logger = logging_manager.get_user_action_logger()
        self.logger.info("MainWindow initialization starting")
        self.user_action_logger.log_action("STARTUP", "Application started")

        self._start_project()
        window_glass.prepare(self)
        self._place_on_screen()
        self._build()
        self.apply_theme()
        theme.themeChanged.connect(self.apply_theme)
        units.unitsChanged.connect(self._units_changed)

        session.main_windows().append(self)
        self.take_project_file(None)
        self._autosave = AutosaveManager(self)
        self._autosave.start()
        self._undo_manager = UndoManager(self)
        self._undo_manager.start()
        laser.listen(self)
        self._update_checker = UpdateChecker(self)
        if hasattr(app, "flush_pending_opens"):
            QTimer.singleShot(0, app.flush_pending_opens)
        if self.window_number == 1:
            session.plan_first_steps(self)

    def _start_project(self):
        """Hold a project without samples, and what works on it."""
        self.unsaved_changes = False
        self.current_sample = None
        self.selected_isotopes = {}
        self.open_isotope = None
        self.all_masses = None
        self._global_sigma = DEFAULT_SIGMA
        self._sigma_mode = "global"
        self.coincidence_method = coincidence.OVERLAP
        self.coincidence_rules = {}
        self.overlap_threshold_percentage = coincidence.DEFAULT_PERCENTAGE
        self.mass_rules = MassRules()
        self.transport_rate_methods = calibration_registry.default_transport_labels()
        self.calibration = Calibration()
        self.periodic_table_info = PeriodicTableInfo()
        self.compound_db = CompoundDatabase()
        self.mass_fraction_service = MassFractionService(self.periodic_table_info)
        self.peak_detector = PeakDetection()
        self.saturation_filter = SaturationFilter(self)
        self.isobaric_corrector = IsobaricCorrector(self)
        self.sia_manager = SingleIonDistributionManager(self)
        self.project_manager = ProjectManager(self)
        self.isotope_chooser = IsotopeChooser(self)
        self.transport_rate_window = None
        self.ionic_calibration_window = None

    def _place_on_screen(self):
        """Take most of the screen, in the middle of it."""
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(int(screen.width() * 0.8), int(screen.height() * 0.8))
        frame = self.frameGeometry()
        frame.moveCenter(screen.center())
        self.move(frame.topLeft())

    def _build(self):
        """Put the parts in their places: the sidebar on the left, the panels next to it."""
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        self.sidebar = Sidebar(self)
        self.sidebar.sliding.connect(self._hold_plot)
        self.results_canvas = ResultsCanvas(self)
        self.plot_panel = PlotPanel(self)
        self.plot_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.summary_panel = SummaryPanel(self)
        self.detection_panel = DetectionPanel(self)
        self.detection_panel.show_choices()
        self.detection_panel.refresh()
        self.results_panel = ResultsPanel(self)

        page = QWidget()
        layout = QVBoxLayout(page)
        for panel, stretch in ((self.plot_panel, 3), (self.summary_panel, 0),
                               (self.detection_panel, 1), (self.results_panel, 1)):
            layout.addWidget(panel, stretch)
        scroll_area = QScrollArea()
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(page)
        content = QWidget()
        self._content_layout = QVBoxLayout(content)
        self._content_layout.addWidget(scroll_area)
        self._title = None

        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.sidebar)
        row.addWidget(content, 1)

        self.menus = MenuBar(self)
        self.setMenuBar(self.menus)
        self.status_bar = StatusBar(self)
        self.setStatusBar(self.status_bar)
        self.toasts = ToastManager(self)
        self.warnings = MainWarnings(self)
        self.help_manager = HelpManager(self)
        self.home_panel = HomePanel(
            self.plot_widget, on_open_project=self.load_project,
            on_recover=lambda path: session.recover(self, path))
        self.home_panel.follow(self.sample_table)

    def apply_theme(self):
        """Use the colours of the current theme in every part of the window."""
        size = None if self.isMaximized() or self.isFullScreen() else self.size()
        p = theme.palette
        if self._glass_active:
            window_glass.apply(self, theme.is_dark)
        self.setStyleSheet(main_window_qss(p) + (glass_window_qss(p) if self._glass_active else ""))
        pg.setConfigOption("background", p.plot_bg)
        pg.setConfigOption("foreground", p.plot_fg)
        self.sidebar.apply_theme(self._glass_active)
        for part in (self.menus, self.status_bar, self.plot_panel, self.summary_panel,
                     self.detection_panel, self.results_panel):
            part.apply_theme()
        if self._title is not None:
            self._title.setStyleSheet(f"color: {p.text_secondary}; font-size: 13px; font-weight: 600;")
        if size is not None:
            self.resize(size)
        self.logger.info(f"Theme applied: {p.name}")

    def _hold_plot(self, sliding):
        """Leave the plot as it is while the sidebar slides, and draw it once after that.

        Drawing it for every step of the way made the sidebar stutter.
        """
        self.plot_widget.setUpdatesEnabled(not sliding)

    def showEvent(self, event):
        """Finish the look of the window as soon as it is on screen.

        Qt makes the native window anew while it shows it, so anything done
        here at once would be lost.
        """
        super().showEvent(event)
        QTimer.singleShot(0, self._finish_look)

    def _finish_look(self):
        """Let the desktop show through the sidebar, and close the sidebar if it was closed last time."""
        if not self._glass_active and window_glass.apply(self, theme.is_dark):
            self._glass_active = True
            self._join_title_bar()
            self.apply_theme()
        if not self._was_shown:
            self._was_shown = True
            self.sidebar.close_as_last_time()

    def _join_title_bar(self):
        """Let the window run up under its title bar, where macOS merges the two."""
        height = window_glass.titlebar_inset(self)
        if not height:
            return
        window_glass.ignore_safe_area_tree(self)
        self.sidebar.join_title_bar(height)
        margins = self._content_layout.contentsMargins()
        margins.setTop(0)
        self._content_layout.setContentsMargins(margins)
        self._title = QLabel(self.windowTitle())
        self._title.setFixedHeight(height)
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._content_layout.insertWidget(0, self._title)
        self.windowTitleChanged.connect(self._title.setText)

    def changeEvent(self, event):
        """Log under the name of the window that is in front, and show it the periodic table that waits."""
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            set_current_window(getattr(self, "window_id", None))
            if self.isotope_chooser is not None and self.isotope_chooser.waiting:
                when_free("periodic table", self.isotope_chooser.show_soon)
        super().changeEvent(event)

    def keyPressEvent(self, event):
        """Leave the full screen with Escape or F11."""
        if self.isFullScreen() and event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F11):
            self.showNormal()
            self.set_status("Exited fullscreen mode")
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        """Offer to save the project, then close the window for good."""
        if not session.may_close(self):
            event.ignore()
            return
        session.end(self)
        event.accept()
        self.deleteLater()
        QTimer.singleShot(0, gc.collect)

    def notify(self, message, level="info", duration=3500):
        """Show a short message over the window, which goes away by itself.

        Args:
            message (str): The text.
            level (str): ``"success"``, ``"info"``, ``"warning"`` or ``"error"``.
            duration (int): How long it stays, in milliseconds.
        """
        self.toasts.show(message, level, duration)

    def set_progress(self, value=None, visible=None):
        """Change the progress bar, see :meth:`ui.status_bar.StatusBar.set_progress`."""
        self.status_bar.set_progress(value, visible)

    def set_status(self, text):
        """Show a text in the status bar, see :meth:`ui.status_bar.StatusBar.set_text`."""
        self.status_bar.set_text(text)

    @log_user_action("MENU", "File -> Open Folder")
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
            "SAMPLE_SELECT", f"Selected sample: {name}",
            context={"previous_sample": self.current_sample, "new_sample": name})
        self.current_sample = name
        self.isotope_chooser.follow_sample_on_screen()
        self.detection_panel.refresh()
        row = -1
        if name in self.data_by_sample and self.parameters_table.rowCount() > 0:
            shown = self.open_isotope
            row = max(self.parameters_table.row_of(shown.name), 0) if shown is not None else 0
            self.parameters_table.selectRow(row)
        self._show_results(row)

    def show_open_sample(self):
        """Show the open isotope and the particles again, after the peaks of the sample changed."""
        shown = self.open_isotope
        self._show_results(self.parameters_table.row_of(shown.name) if shown is not None else -1)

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
            self.warnings.refresh()

    def clear_all_displays(self):
        """Show nothing any more, after the last sample was removed."""
        self.parameters_table.setRowCount(0)
        self._show_results()
        self.set_status("No samples available. Please load data to continue.")

    @property
    def data(self):
        """dict[str, ndarray]: The signals of the open sample, by isotope."""
        return self.data_by_sample.get(self.current_sample) or {}

    @property
    def time_array(self):
        """ndarray | None: The time of each point of the open sample, in seconds."""
        return self.time_array_by_sample.get(self.current_sample)

    @property
    def detected_peaks(self):
        """dict[str, list[dict]]: The detected peaks of the open sample, by isotope."""
        return self.sample_detected_peaks.get(self.current_sample) or {}

    @property
    def multi_element_particles(self):
        """ParticleTable | list: The particles of the open sample."""
        return self.sample_particle_data.get(self.current_sample) or []

    @log_user_action("DIALOG_OPEN", "Opened periodic table")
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
        self.warnings.refresh()

    def detect_particles(self):
        """Detect the isotopes that wait, see :meth:`ui.panels.detection.DetectionPanel.detect`."""
        self.detection_panel.detect()

    @log_user_action("CLICK", "Opened results dialog")
    def show_results(self):
        """Open the results canvas, see :class:`ui.results_canvas.ResultsCanvas`."""
        if any(self.sample_particle_data.values()):
            self.results_canvas.show()
            return
        self.user_action_logger.log_action("ERROR", "Attempted to show results with no data")
        QMessageBox.warning(self, "No Data",
                            "No particle data available. Please run particle detection first.")

    def export_data(self):
        """Export the results to files, see :mod:`save_export.export_utils`."""
        self.user_action_logger.log_action(
            "FILE_OP", "Export data triggered",
            {"sample_count": len(self.sample_to_folder_map), "current_sample": self.current_sample})
        export_data(self)

    open_new_window = session.open_another
    open_transport_rate_calibration = calibration_ui.open_transport_rate
    open_ionic_calibration = calibration_ui.open_sensitivity
    calculate_mass_limits = update_limits

    def show_calibration_info(self):
        """Show the results of every calibration, and use the methods chosen there."""
        if calibration_ui.show_information(self):
            self.amounts_changed()

    def handle_calibration_result(self, method, calibration_data):
        """Use the result of a calibration window (see :func:`app.calibration.take_result`)."""
        take_result(self, method, calibration_data)
        self.amounts_changed()

    def handle_mass_fractions_updated(self, data):
        """Use the compounds of the calculator (see :func:`app.calibration.take_compounds`)."""
        take_compounds(self, data)
        samples = data.get("selected_samples", [])
        used_for = "all samples" if data["apply_to_all"] else f"{len(samples)} selected samples"
        self.set_status(
            f"Mass fractions of {len(data['mass_fractions'])} elements updated for {used_for}")
        self.amounts_changed()

    @property
    def unsaved_changes(self):
        """bool: Something changed since the project was saved."""
        return self._unsaved_changes

    @unsaved_changes.setter
    def unsaved_changes(self, changed):
        self._unsaved_changes = changed
        if changed:
            self._undo_manager.look_soon()

    def amounts_changed(self):
        """Show what depends on the calibration again, and ask to save it."""
        self.summary_panel.refresh()
        self.results_canvas.mark()
        self.unsaved_changes = True

    def _units_changed(self, *_):
        """Show the numbers in the units and with the decimals that were chosen."""
        self.summary_panel.refresh()
        self.results_panel.show_peaks()
        self.results_panel.show_particles()
        redraw_axes()

    mass_to_diameter = staticmethod(sphere_diameter)
    get_sample_dilution = dilution.get_sample_dilution
    set_sample_dilution = dilution.set_sample_dilution
    effective_volume_ml = dilution.effective_volume_ml
    particles_per_ml = dilution.particles_per_ml
    has_transport_rate = dilution.has_transport_rate
    """What figures and exports ask the window for, see :mod:`utils.dilution`."""

    @log_user_action("MENU", "File -> Save Project")
    def save_project(self):
        """Save the project in its file, and ask for a file when it has none."""
        self._save("Project Save")

    @log_user_action("MENU", "File -> Save Project As")
    def save_project_as(self):
        """Save the project in another file."""
        self._save("Project Save As", save_as=True)

    def _save(self, name, save_as=False):
        def tell(saved):
            self.user_action_logger.log_file_operation(name, "project.itp", success=saved)
            if saved:
                self.notify("Project saved", "success")

        self.project_manager.save_project(on_complete=tell, save_as=save_as)

    @log_user_action("MENU", "File -> Load Project")
    def load_project(self, filepath=None):
        """Open a project in place of the one in this window.

        Args:
            filepath (str | None): Its file; the user chooses one when None.

        Returns:
            bool: True when the project is open.
        """
        opened = self.project_manager.load_project(filepath=filepath)
        self.user_action_logger.log_file_operation("Project Load", "project file", success=opened)
        if opened:
            self.notify("Project loaded", "success")
            self.warnings.look()
        return opened

    def take_project_file(self, path):
        """Say which file the project is in. It is saved there, and it names the window.

        Args:
            path (str | None): The file, None for a project that was never saved.
        """
        self._project_filepath = path
        if path:
            add_recent_project(path)
        name = Path(path).stem if path else "Unnamed"
        self.setWindowTitle(f"IsotopeTrack — Window {self.window_number} ({name})")

    def reset_data_structures(self):
        """Take out every sample, and what is known about them."""
        self.selected_isotopes = {}
        self.samples.clear()
        self.all_masses = None
        self.mass_rules = MassRules()
        self.current_sample = None
        self.saturation_limit_overrides = {}
        self.saturation_sample_limits = {}
        self.saturation_calculated_limits = {}
        self.saturation_filter.measured.forget()
        self.saturation_remove = True
        self.mass_fraction_service.reset()
        self._calibration_snapshot = None
        self._ionic_saved_state = None
        self._ionic_saved_entries = {}
        self._ionic_saved_fingerprint = None
        self._te_saved_state = None
        self._te_saved_index = {}
        for name in ("transport_rate_window", "ionic_calibration_window"):
            window = getattr(self, name)
            if window is not None:
                window.hide()
                window.deleteLater()
                setattr(self, name, None)
        invalidate_context_cache()
        self.warnings.clear()
        self.sample_table.setRowCount(0)
        self.parameters_table.setRowCount(0)
        self._show_results()
