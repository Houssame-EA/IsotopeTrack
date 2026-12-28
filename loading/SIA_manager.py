"""The single-ion distribution of a main window: loading it, σ that follows from it, and its history.

:mod:`loading.sia_reader` reads it and :mod:`loading.sia_stats` works with σ of
the masses. The windows are in :mod:`ui.dialogs.sia`.
"""
import logging
import weakref

import qtawesome as qta
from PySide6.QtCore import QObject, Qt, QThread
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox, QPushButton

from app import detection
from core.detection.settings import DEFAULT_SIGMA, change
from core.model import Isotope, element_data, isotopes_of
from loading import sia_stats
from loading.sia_reader import SIAWorker
from tools.theme import dialog_qss, theme
from ui.busy_lock import busy_until_done
from widget.windows import delete_on_close, is_alive, release_window

_itk_log = logging.getLogger("IsotopeTrack.loading.SIA_manager")

_unfinished = []
"""Threads that still read when their window closed; they must not be deleted."""


class SingleIonDistributionManager(QObject):
    """Unified SIA Manager — Nu Vitesse + TOFWERK."""

    def __init__(self, main_window):
        """Initialise the SIA manager.

        Args:
            main_window (object): Reference to the application main window.
        """
        super().__init__(main_window)

        self._main_window_ref = weakref.ref(main_window)

        self.single_ion_distribution_data = None
        self.single_ion_source_folder     = None
        self.single_ion_info              = {}
        self.per_mass_distributions       = {}

        self._overlay_info              = None
        self._overlay_per_mass          = {}
        self._overlay_distribution_data = None

        self.upload_sid_button = None
        self.info_sid_button   = None
        self.clear_sid_button  = None

        self.sia_thread     = None
        self.sia_worker     = None
        self._is_processing = False

        self._loading_overlay = False

        self._exclude_outliers = False
        self._effective_sigma  = None
        self._sigma_source     = "overall"

        self._window_ref = None

        self._isotope_index = None
        self._history       = None
        self.sigma_source_label = None

        self._theme_disconnect = theme.connect_theme(self._apply_theme)

    # ── weak-reference property ───────────────────────────────────────────────

    @property
    def main_window(self):
        """Return the parent MainWindow, or None if it has been destroyed."""
        return self._main_window_ref()

    # ── themed message box helper ─────────────────────────────────────────────

    def _themed_msgbox(self, kind: str, parent, title: str, text: str,
                       buttons=None, default_button=None):
        """Show a QMessageBox styled to the active theme palette.
        Args:
            kind (str): The kind.
            parent (Any): Parent widget or object.
            title (str): Window or dialog title.
            text (str): Text string.
            buttons (Any): The buttons.
            default_button (Any): The default button.
        """
        box = QMessageBox(parent)
        box.setWindowTitle(title)
        box.setText(text)
        icon_map = {
            'information': QMessageBox.Information,
            'warning'    : QMessageBox.Warning,
            'critical'   : QMessageBox.Critical,
            'question'   : QMessageBox.Question,
        }
        box.setIcon(icon_map.get(kind, QMessageBox.NoIcon))
        box.setStyleSheet(dialog_qss(theme.palette))
        if buttons is not None:
            box.setStandardButtons(buttons)
        if default_button is not None:
            box.setDefaultButton(default_button)
        result = box.exec()
        release_window(box)
        return result

    # ── theme helpers ─────────────────────────────────────────────────────────

    def _apply_theme(self, *_):
        """Use the colours of the current theme for the buttons and the text beside them."""
        if self.upload_sid_button is not None:
            self._style_upload_button(self.is_sia_loaded())
        self.refresh_source_label()

    @staticmethod
    def _loaded_button_qss() -> str:
        """QSS for the upload button once a SIA has been loaded."""
        p = theme.palette
        ok = QColor(p.success)
        soft = f"rgba({ok.red()}, {ok.green()}, {ok.blue()}, 40)"
        strong = f"rgba({ok.red()}, {ok.green()}, {ok.blue()}, 70)"
        return f"""
            QPushButton {{
                background-color: {soft};
                border: 1px solid {p.success};
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: {strong};
            }}
        """

    def _style_upload_button(self, loaded):
        """Show the upload button in its loaded or empty state.

        Args:
            loaded (bool): True when a SIA is loaded.
        """
        p = theme.palette
        if loaded:
            self.upload_sid_button.setStyleSheet(self._loaded_button_qss())
            self.upload_sid_button.setIcon(qta.icon('fa6s.folder-open', color=p.success))
        else:
            self.upload_sid_button.setStyleSheet("")
            self.upload_sid_button.setIcon(qta.icon('fa6s.folder-open', color=p.accent))

    # ── UI buttons ────────────────────────────────────────────────────────────

    def create_sia_buttons(self, parent_layout):
        """Create and add the three SIA control buttons to a layout.

        Args:
            parent_layout (QLayout): Layout to which the buttons are added.
        """
        self.upload_sid_button = QPushButton()
        self.upload_sid_button.setIcon(qta.icon('fa6s.folder-open', color="#2196F3"))
        self.upload_sid_button.setToolTip("Upload single-ion distribution from Nu Vitesse or TOFWERK")
        self.upload_sid_button.setFixedSize(32, 32)
        self.upload_sid_button.clicked.connect(self.upload_single_ion_distribution)

        self.info_sid_button = QPushButton()
        self.info_sid_button.setIcon(qta.icon('fa6s.circle-info', color="#4CAF50"))
        self.info_sid_button.setToolTip("Show single-ion distribution information")
        self.info_sid_button.setFixedSize(32, 32)
        self.info_sid_button.setEnabled(False)
        self.info_sid_button.clicked.connect(self.show_single_ion_info)

        self.clear_sid_button = QPushButton()
        self.clear_sid_button.setIcon(qta.icon('fa6s.trash', color="#f44336"))
        self.clear_sid_button.setToolTip("Clear loaded single-ion distribution")
        self.clear_sid_button.setFixedSize(32, 32)
        self.clear_sid_button.setEnabled(False)
        self.clear_sid_button.clicked.connect(self.clear_single_ion_distribution)

        for btn in (self.upload_sid_button, self.info_sid_button, self.clear_sid_button):
            parent_layout.addWidget(btn)

        self.sigma_source_label = QLabel("")
        self.sigma_source_label.setObjectName("sigmaSourceLabel")
        self.sigma_source_label.setVisible(False)
        parent_layout.addWidget(self.sigma_source_label)

    # ── sigma in use ──────────────────────────────────────────────────────────

    def get_effective_sigma(self) -> float:
        """Return the sigma the application should use from the loaded SIA.

        This is the overall SIA sigma, or the weighted mean of the per-mass
        sigma values when outliers are excluded.

        Returns:
            float: Sigma in use, or ``DEFAULT_SIGMA`` without a SIA.
        """
        if not self.is_sia_loaded():
            return DEFAULT_SIGMA
        sigma, source = sia_stats.effective_sigma(
            self.single_ion_info.get('calculated_sigma', DEFAULT_SIGMA),
            self.per_mass_distributions, self._exclude_outliers)
        self._effective_sigma = sigma
        self._sigma_source = source
        return sigma

    def _sigma_mode_is_per_isotope(self) -> bool:
        """Whether the main window is in per-isotope sigma mode."""
        return getattr(self.main_window, '_sigma_mode', 'global') == 'per_isotope'

    def _apply_sigma(self, value: float):
        """Put a sigma into the Sigma box and push it to every sample.

        Args:
            value (float): Sigma to apply.
        """
        self.main_window.detection_panel.use_sigma(float(value))
        if self._sigma_mode_is_per_isotope() and self.per_mass_distributions:
            self._assign_per_mass_sigma(quiet=True)
        self.refresh_source_label()

    def set_exclude_outliers(self, exclude: bool):
        """Exclude or include per-mass outliers and update the sigma in use.

        Args:
            exclude (bool): True to exclude outliers.
        """
        self._exclude_outliers = bool(exclude)
        if self.is_sia_loaded():
            self._apply_sigma(self.get_effective_sigma())

    def _source_label_qss(self) -> str:
        """QSS for the small label that says where sigma comes from."""
        p = theme.palette
        return (f"QLabel#sigmaSourceLabel {{ color: {p.text_muted}; "
                f"background: transparent; font-size: 11px; }}")

    def _source_text(self) -> str:
        """Short text describing where the sigma in the Sigma box comes from."""
        if not self.is_sia_loaded():
            return ""
        info = self.single_ion_info
        sigma = self.get_effective_sigma()
        date = sia_stats.parse_datetime(info.get('analysis_datetime'))
        parts = [f"SIA {info.get('sample_name', '')}"]
        if date is not None:
            parts.append(date.strftime('%Y-%m-%d'))
        if self._sigma_source == 'per_mass_mean':
            summary = sia_stats.summarize_per_mass(self.per_mass_distributions, True)
            n_out = summary['n_outliers'] if summary else 0
            parts.append(f"per-mass mean, {n_out} outlier{'s' if n_out != 1 else ''} excluded")
        if abs(self.main_window._global_sigma - round(sigma, 3)) > 0.0005:
            return f"σ edited by hand (SIA σ = {sigma:.3f})"
        return " · ".join(parts)

    def refresh_source_label(self):
        """Update the label next to the SIA buttons that says where sigma comes from."""
        lbl = self.sigma_source_label
        if lbl is None:
            return
        try:
            text = self._source_text()
            lbl.setStyleSheet(self._source_label_qss())
            lbl.setText(text)
            lbl.setToolTip("Where the σ in the Sigma box comes from" if text else "")
            lbl.setVisible(bool(text))
        except RuntimeError:
            self.sigma_source_label = None

    # ── isotope labels ────────────────────────────────────────────────────────

    def _isotopes(self):
        """Natural isotopes of the periodic table, built once."""
        if self._isotope_index is None:
            try:
                info = getattr(self.main_window, 'periodic_table_info', None)
                if info is not None:
                    elements = list(info.elements.values())
                else:
                    elements = element_data()
                self._isotope_index = sia_stats.isotope_index(elements)
            except Exception:
                _itk_log.exception("Handled exception in _isotopes")
                self._isotope_index = []
        return self._isotope_index

    def _selected_labels(self):
        """Labels such as ``'56Fe'`` for the isotopes selected for analysis."""
        return [i.name for i in isotopes_of(getattr(self.main_window, 'selected_isotopes', None))]

    def mass_label(self, mass: float) -> str:
        """Label an m/z value with its isotopes, analysed isotopes first.

        Args:
            mass (float): m/z.

        Returns:
            str: For example ``'⁵⁶Fe'``.
        """
        return sia_stats.mass_label(mass, self._isotopes(), self._selected_labels())

    def isotope_text(self, mass: float) -> str:
        """Plain isotope list for an m/z value, e.g. ``'58Ni / 58Fe'``.

        Args:
            mass (float): m/z.

        Returns:
            str: Isotope labels joined by ``' / '``, or an empty string.
        """
        return " / ".join(sia_stats.isotopes_at_mass(
            self._isotopes(), mass, preferred=self._selected_labels()))

    # ── history ───────────────────────────────────────────────────────────────

    def history(self):
        """The SIA history store, opened on first use."""
        if self._history is None:
            self._history = sia_stats.SIAHistory()
        return self._history

    def _record_history(self):
        """Add the loaded SIA to the history.

        Returns:
            dict | None: Result of :meth:`sia_stats.SIAHistory.record`.
        """
        try:
            entry = sia_stats.history_entry(
                self.single_ion_info, self.per_mass_distributions,
                self.single_ion_source_folder)
            return self.history().record(entry)
        except Exception:
            _itk_log.exception("Handled exception in _record_history")
            return None

    @staticmethod
    def _history_message(result) -> str:
        """Sentence for the load message about how this SIA compares to earlier ones."""
        if not result:
            return ""
        n_prev = result.get('n_previous', 0)
        if n_prev < sia_stats.MIN_HISTORY_FOR_LIMITS:
            return (f"\n\nSIA history: {n_prev} earlier session(s); limits need at least "
                    f"{sia_stats.MIN_HISTORY_FOR_LIMITS}.")
        names = {'sigma': 'σ', 'average_single_ion_area': 'Mean single-ion area'}
        lines = []
        for key, name in names.items():
            status = result.get(key)
            if status == 'action':
                lines.append(f"{name} is beyond ±3 SD of the earlier sessions.")
            elif status == 'warn':
                lines.append(f"{name} is beyond ±2 SD of the earlier sessions.")
        if not lines:
            return f"\n\nSIA history: within the usual range of {n_prev} earlier sessions."
        return "\n\nSIA history: " + " ".join(lines) + " Open History in the SIA window to check."

    # ── project state ─────────────────────────────────────────────────────────

    def export_state(self):
        """SIA data to store in a project file.

        Returns:
            dict | None: State dictionary, or None without a SIA.
        """
        if not self.is_sia_loaded():
            return None
        return {
            'version': 1,
            'single_ion_distribution_data': self.single_ion_distribution_data,
            'single_ion_source_folder': self.single_ion_source_folder,
            'single_ion_info': self.single_ion_info,
            'per_mass_distributions': self.per_mass_distributions,
            'exclude_outliers': self._exclude_outliers,
        }

    def import_state(self, state):
        """Restore SIA data saved with a project.

        The Sigma box and the per-element sigma values come from the
        project itself, so they are not changed here.

        Args:
            state (dict | None): Output of :meth:`export_state`.
        """
        if not state:
            return
        try:
            self.single_ion_distribution_data = state['single_ion_distribution_data']
            self.single_ion_source_folder     = state.get('single_ion_source_folder')
            self.single_ion_info              = dict(state.get('single_ion_info') or {})
            self.per_mass_distributions       = dict(state.get('per_mass_distributions') or {})
            self._exclude_outliers            = bool(state.get('exclude_outliers', False))
            if self.info_sid_button is not None:
                self._update_ui_after_load()
        except (KeyError, TypeError):
            _itk_log.exception("Handled exception in import_state")

    # ── windows ───────────────────────────────────────────────────────────────

    def info_window(self):
        """The open window of the SIA, None when there is none or while it closes."""
        window = self._window_ref and self._window_ref()
        return window if is_alive(window) and window.isVisible() else None

    def show_single_ion_info(self):
        """Open the window of the SIA, or bring it to the front."""
        if not self.is_sia_loaded():
            self._themed_msgbox('warning', self.main_window, "No Data", "No single-ion distribution loaded.")
            return
        window = self.info_window()
        if window is None:
            from ui.dialogs.sia.window import SiaWindow
            window = SiaWindow(self, self.main_window)
            delete_on_close(window)
            self._window_ref = weakref.ref(window)
        window.show()
        window.raise_()

    def show_history_dialog(self, parent=None):
        """Open the window with the sessions that were loaded so far.

        Args:
            parent (QWidget | None): The window that it is shown over.

        Returns:
            SiaHistoryWindow: The window.
        """
        from ui.dialogs.sia.history import SiaHistoryWindow
        current = sia_stats.history_entry(self.single_ion_info, self.per_mass_distributions,
                                          self.single_ion_source_folder)['key'] if self.is_sia_loaded() else None
        window = SiaHistoryWindow(self.history(), current, parent or self.main_window)
        delete_on_close(window)
        window.show()
        return window

    def clear_overlay(self):
        """Stop comparing with another SIA."""
        self._overlay_info              = None
        self._overlay_per_mass          = {}
        self._overlay_distribution_data = None
        self.main_window.status_label.setText("The other SIA was removed.")
        if self.info_window() is not None:
            self.info_window().show_comparison()

    # ── upload flow ───────────────────────────────────────────────────────────

    def upload_single_ion_distribution(self):
        """Let the user choose an SIA and use it."""
        self._ask_and_read("Load Single-Ion Distribution", False)

    def upload_overlay_distribution(self):
        """Let the user choose another SIA to compare the loaded one with."""
        self._ask_and_read("Compare with Another SIA", True)

    def _ask_and_read(self, title, overlay):
        """Ask for the instrument and the data, and read them in the background.

        Args:
            title (str): Title of the question.
            overlay (bool): The SIA is only for a comparison.
        """
        if self._is_processing:
            self._themed_msgbox('information', self.main_window, title,
                                "An SIA is being read already. Please wait.")
            return
        parent = self.info_window() if overlay and self.info_window() else self.main_window
        box = QMessageBox(parent)
        box.setWindowTitle(title)
        box.setText("Which data do you want to load?")
        box.setInformativeText("Nu Vitesse: the folder with run.info\nTOFWERK: one .h5 file")
        box.setStyleSheet(dialog_qss(theme.palette))
        nu_button = box.addButton("Nu Vitesse Folder", QMessageBox.ActionRole)
        tofwerk_button = box.addButton("TOFWERK .h5 File", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        for button in box.buttons():
            button.ensurePolished()
            button.setMinimumWidth(button.sizeHint().width())
        box.exec()
        clicked = box.clickedButton()
        release_window(box)
        path, kind = "", "nu"
        if clicked is nu_button:
            path = QFileDialog.getExistingDirectory(parent, "Nu Vitesse Folder with run.info", "",
                                                    QFileDialog.ShowDirsOnly)
        elif clicked is tofwerk_button:
            path, _ = QFileDialog.getOpenFileName(parent, "TOFWERK File", "",
                                                  "HDF5 files (*.h5 *.hdf5);;All files (*)")
            kind = "tofwerk"
        if path:
            self._loading_overlay = overlay
            self._start_sia_processing(path, kind)

    def _start_sia_processing(self, data_path: str, file_type: str = "nu"):
        """Spawn a QThread, move a SIAWorker onto it, and start processing.

        Args:
            data_path (str): Path to the Nu Vitesse folder or TOFWERK .h5 file.
            file_type (str): ``'nu'`` or ``'tofwerk'``.
        """
        try:
            self._is_processing = True
            self.upload_sid_button.setEnabled(False)
            self.upload_sid_button.setText("Processing...")
            self.main_window.progress_bar.setVisible(True)
            self.main_window.progress_bar.setValue(0)

            self.sia_thread = QThread()
            self.sia_worker = SIAWorker(data_path, file_type)
            self.sia_worker.moveToThread(self.sia_thread)

            self.sia_thread.started.connect(self.sia_worker.run)
            self.sia_worker.progress.connect(self._on_progress,      Qt.QueuedConnection)
            self.sia_worker.status_update.connect(self._on_status,   Qt.QueuedConnection)
            self.sia_worker.finished.connect(self._on_finished,      Qt.QueuedConnection)
            self.sia_worker.error.connect(self._on_error,            Qt.QueuedConnection)

            self.sia_worker.finished.connect(self.sia_thread.quit,   Qt.QueuedConnection)
            self.sia_worker.error.connect(self.sia_thread.quit,      Qt.QueuedConnection)
            self.sia_thread.finished.connect(self._on_thread_cleanup)

            self.sia_thread.start()
            busy_until_done(self.main_window, "Processing SIA", self.sia_thread)

        except Exception as e:
            _itk_log.exception("Handled exception in _start_sia_processing")
            self._reset_processing_state()
            msg = f"Error starting SIA thread: {e}"
            self.main_window.status_label.setText(msg)
            self._themed_msgbox('critical', self.main_window, "Thread Error", msg)

    # ── thread callbacks ──────────────────────────────────────────────────────

    def _on_progress(self, value: int):
        """Forward a progress value to the main-window progress bar.

        Args:
            value (int): Progress percentage (0–100).
        """
        self.main_window.progress_bar.setValue(value)

    def _on_status(self, text: str):
        """Forward a status string to the main-window status label.

        Args:
            text (str): Status message to display.
        """
        self.main_window.status_label.setText(text)

    def _on_finished(self, result: dict):
        """Store results, update UI, and notify the user on successful processing.
        Routes to overlay storage if ``_loading_overlay`` is True.

        Args:
            result (dict): Result dictionary emitted by SIAWorker.finished.
        """
        try:
            if self._loading_overlay:
    
                self._overlay_distribution_data = None
                self._overlay_info              = None
                self._overlay_per_mass          = {}

                self._overlay_distribution_data = result['single_ion_distribution_data']
                self._overlay_info              = result['single_ion_info']
                self._overlay_per_mass          = result.get('per_mass_distributions', {})
                self._loading_overlay           = False

                ov = self._overlay_info
                self.main_window.status_label.setText(
                    f"Compared with {ov['sample_name']}, σ = {ov['calculated_sigma']:.3f}"
                )
                if self.info_window() is not None:
                    self.info_window().show_comparison()
            else:
                self.single_ion_distribution_data = result['single_ion_distribution_data']
                self.single_ion_source_folder     = result['single_ion_source_folder']
                self.single_ion_info              = result['single_ion_info']
                self.per_mass_distributions       = result.get('per_mass_distributions', {})
                self._exclude_outliers            = False

                self._update_ui_after_load()
                self._apply_sigma(self.get_effective_sigma())
                self._apply_sia_to_all_samples()
                history = self._record_history()
                if self.info_window() is not None:
                    self.info_window().refresh()
                self._show_success_message(history)

                info = self.single_ion_info
                self.main_window.status_label.setText(
                    f"SIA loaded from {info['instrument_type']}: {info['sample_name']}, "
                    f"σ = {info['calculated_sigma']:.3f}"
                )
        except Exception as e:
            _itk_log.exception("Handled exception in _on_finished")
            msg = f"Error processing SIA results: {e}"
            self.main_window.status_label.setText(msg)
            self._themed_msgbox('critical', self.main_window, "Results Error", msg)
        finally:
            self._reset_processing_state()

    def _on_error(self, msg: str):
        """Handle a processing error emitted by the worker.

        Args:
            msg (str): Human-readable error message.
        """
        self._loading_overlay = False
        self._reset_processing_state()
        self.main_window.status_label.setText(f"SIA Error: {msg}")
        self._themed_msgbox('critical', self.main_window, "SIA Processing Error", msg)

    def _on_thread_cleanup(self):
        """Let go of the worker and its thread after the thread has finished.

        Both are deleted here, on the main thread, and nowhere else. A
        ``deleteLater`` of the worker would run in its own thread at the same
        time, and deleting it twice crashes the app.
        """
        thread, worker = self.sia_thread, self.sia_worker
        self.sia_thread = self.sia_worker = None
        if thread is not None and not thread.wait(3000):
            _unfinished.append((thread, worker))
        if worker is not None:
            for signal in (worker.finished, worker.error, worker.progress, worker.status_update):
                try:
                    signal.disconnect()
                except RuntimeError:
                    _itk_log.exception("Could not disconnect the SIA worker")

    def _reset_processing_state(self):
        """Restore the upload button and hide the progress bar.

        Args:
            None
        """
        self._is_processing = False
        self.upload_sid_button.setEnabled(True)
        self.upload_sid_button.setText("")
        self.main_window.progress_bar.setVisible(False)

    # ── post-load UI helpers ──────────────────────────────────────────────────

    def _update_ui_after_load(self):
        """Enable the SIA buttons and show where sigma comes from.

        Args:
            None
        """
        self.info_sid_button.setEnabled(True)
        self.clear_sid_button.setEnabled(True)
        self._style_upload_button(True)
        self.refresh_source_label()

    def _apply_sia_to_all_samples(self):
        """Trigger a parameters-table refresh so all samples reflect the new SIA.

        Args:
            None
        """
        self.main_window.detection_panel.refresh()

    def _show_success_message(self, history=None):
        """Display a QMessageBox summarising the loaded SIA.

        Args:
            history (dict | None): Result of recording the SIA in the history.
        """
        info = self.single_ion_info
        kind = 'information'
        if history and 'action' in (history.get('sigma'), history.get('average_single_ion_area')):
            kind = 'warning'

        self._themed_msgbox(
            kind, self.main_window, "Success",
            f"Single-ion distribution loaded successfully!\n\n"
            f"Instrument: {info['instrument_type']}\n"
            f"Source: {info['sample_name']}\n"
            f"Distribution points: {info['distribution_points']}\n"
            f"Calculated σ: {info['calculated_sigma']:.3f}\n"
            f"Mean signal: {info['mean_signal']:.1f} counts\n\n"
            f"Applied real single-ion distribution to analysis"
            f"{self._history_message(history)}"
        )

    # ── per-mass sigma assignment ─────────────────────────────────────────────

    def _assign_per_mass_sigma(self, quiet: bool = False):
        """Assign each element's sigma from its closest per-mass SIA.

        An element takes the σ of the nearest per-mass distribution within
        ``sia_stats.MASS_MATCH_TOL`` m/z. It gets the σ in use instead (see
        :meth:`get_effective_sigma`) when no mass is close enough, or when
        the closest mass is an outlier and outliers are excluded.

        Updates the ``sample_parameters`` dict on the main window and
        refreshes the parameters table.

        Args:
            quiet (bool): Skip the message boxes.
        """
        if not self.per_mass_distributions:
            if not quiet:
                self._themed_msgbox('warning', self.main_window, "No Per-Mass Data", "No per-mass distributions available for assignment.")
            return

        if not hasattr(self.main_window, 'sample_parameters'):
            if not quiet:
                self._themed_msgbox('warning', self.main_window, "No Samples", "No samples loaded to assign sigma values to.")
            return

        summary      = sia_stats.summarize_per_mass(self.per_mass_distributions, self._exclude_outliers)
        outlier_keys = {k for k, o in zip(summary['keys'], summary['outliers']) if o}
        global_sigma = self.get_effective_sigma()
        assigned     = 0
        fallback     = 0

        for sample in self.main_window.sample_parameters.values():
            for el_name, el_params in sample.items():
                try:
                    target_mass = Isotope.named(el_name).mass
                except ValueError:
                    _itk_log.exception("Handled exception in _assign_per_mass_sigma")
                    target_mass = None

                match = None
                if target_mass is not None:
                    match = sia_stats.nearest_per_mass(self.per_mass_distributions, target_mass)
                if match is not None and self._exclude_outliers and match[0] in outlier_keys:
                    match = None

                if match is None:
                    change(el_params, {'sigma': global_sigma, '_sigma_from_sia': False})
                    fallback += 1
                else:
                    change(el_params, {'sigma': float(match[1]['sigma']), '_sigma_from_sia': True})
                    assigned += 1

        self.main_window.unsaved_changes = True
        self.main_window.detection_panel.refresh()

        if quiet:
            return

        msg = QMessageBox(self.main_window)
        msg.setWindowTitle("Per-Mass σ Assigned")
        msg.setText(
            f"Assigned per-mass σ to {assigned} element(s).\n"
            f"Fell back to global σ ({global_sigma:.3f}) for {fallback} element(s)."
        )
        msg.setIcon(QMessageBox.Information)
        msg.setStyleSheet(dialog_qss(theme.palette))
        msg.exec()
        release_window(msg)

    # ── clear ─────────────────────────────────────────────────────────────────

    def clear_single_ion_distribution(self):
        """Prompt the user to confirm, then clear all SIA data and reset sigma.

        Args:
            None
        """
        if self._is_processing:
            self._themed_msgbox('information', self.main_window, "Processing in Progress", "Cannot clear SIA while processing.")
            return

        confirm = self._themed_msgbox(
            'question', self.main_window, "Clear Single-Ion Distribution",
            f"Are you sure you want to clear the loaded single-ion distribution?\n\n"
            f"This will reset σ to default value ({DEFAULT_SIGMA})",
            buttons=QMessageBox.Yes | QMessageBox.No,
            default_button=QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return

        self._clear_sia_data()
        self._update_ui_after_clear()
        if self.info_window() is not None:
            self.info_window().close()
        self._themed_msgbox('information', self.main_window, "Cleared", f"Single-ion distribution cleared.\n\nσ reset to {DEFAULT_SIGMA}")

    def _clear_sia_data(self):
        """Reset all stored SIA data (primary and overlay) and restore sigma to
        ``DEFAULT_SIGMA`` for every sample/element in the parameters table.

        Args:
            None
        """
        self.single_ion_distribution_data = None
        self.single_ion_source_folder     = None
        self.single_ion_info              = {}
        self.per_mass_distributions       = {}
        self._exclude_outliers            = False

        self._overlay_info              = None
        self._overlay_per_mass          = {}
        self._overlay_distribution_data = None

        detection.use_sigma(self.main_window, DEFAULT_SIGMA)
        self._apply_sigma(DEFAULT_SIGMA)

    def _update_ui_after_clear(self):
        """Disable info/clear buttons and reset the upload button style after clear.

        Args:
            None
        """
        self.info_sid_button.setEnabled(False)
        self.clear_sid_button.setEnabled(False)
        self._style_upload_button(False)
        self.main_window.status_label.setText(f"SIA cleared. σ reset to {DEFAULT_SIGMA}")

    # ── public API ────────────────────────────────────────────────────────────

    def is_sia_loaded(self) -> bool:
        """
        Check whether a single-ion distribution is currently loaded.

        Args:
            None

        Returns:
            bool: ``True`` if distribution data is loaded, ``False`` otherwise.
        """
        return self.single_ion_distribution_data is not None

    def get_sia_info(self) -> dict:
        """
        Return a copy of the current SIA info dictionary.

        Args:
            None

        Returns:
            dict: Copy of ``single_ion_info``, or an empty dict if not loaded.
        """
        return self.single_ion_info.copy() if self.single_ion_info else {}

    def get_calculated_sigma(self) -> float:
        """
        Return the sigma value derived from the loaded SIA.

        Args:
            None

        Returns:
            float: Calculated sigma, or ``DEFAULT_SIGMA`` if no SIA is loaded.
        """
        return self.single_ion_info.get('calculated_sigma', DEFAULT_SIGMA)

    def get_per_mass_sigma(self, target_mass: float,
                           tolerance: float = sia_stats.MASS_MATCH_TOL) -> float:
        """
        Look up the per-mass sigma for a given target mass.
        Falls back to the sigma in use (see :meth:`get_effective_sigma`)
        when no per-mass distribution lies within ``tolerance`` m/z, or when
        the closest one is an excluded outlier.

        Args:
            target_mass (float): Target mass in amu (m/z).
            tolerance   (float): Maximum mass difference to accept a match.

        Returns:
            float: Per-mass sigma if a match exists, otherwise the sigma in
                   use or ``DEFAULT_SIGMA``.
        """
        match = sia_stats.nearest_per_mass(self.per_mass_distributions, target_mass, tolerance)
        if match is None:
            return self.get_effective_sigma()
        if self._exclude_outliers:
            summary = sia_stats.summarize_per_mass(self.per_mass_distributions, True)
            if match[0] in {k for k, o in zip(summary['keys'], summary['outliers']) if o}:
                return self.get_effective_sigma()
        return float(match[1]['sigma'])

    def is_overlay_loaded(self) -> bool:
        """
        Check whether overlay SIA data is loaded.

        Args:
            None

        Returns:
            bool: ``True`` if overlay data is loaded, ``False`` otherwise.
        """
        return self._overlay_info is not None

    def stop_processing(self):
        """Request the background worker to stop and reset the UI.

        Args:
            None
        """
        if self._is_processing and self.sia_worker:
            self.sia_worker.stop_processing()
            self._reset_processing_state()

    def cleanup(self):
        """Gracefully stop the worker thread and release all references.
        Should be called when the parent window is closing.

        Args:
            None
        """
        if self.sia_thread and self.sia_thread.isRunning():
            if self.sia_worker:
                self.sia_worker.stop_processing()
            self.sia_thread.quit()

        self._on_thread_cleanup()

        self._theme_disconnect()

        self._is_processing = False
