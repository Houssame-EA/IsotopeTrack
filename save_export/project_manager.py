from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mainwindow import MainWindow

import sys
import numpy as np
import pickle
import gzip
import datetime
import platform
import os
import subprocess
from pathlib import Path
from PySide6.QtWidgets import QMessageBox, QFileDialog, QApplication
from PySide6.QtCore import QPointF, QThread, Signal
from save_export.fast_project_io import (
    particles_as_tables, save_project_v2, load_project_auto
)
from core.model import ParticleTable
from calibration_methods import calibration_registry
from save_export.calibration_store import refresh_calibration_snapshot
from ui.busy_lock import busy, busy_until_done, finished
import logging
_itk_log = logging.getLogger("IsotopeTrack.save_export.project_manager")



SAME_MASS_TOLERANCE = 0.3
"""Two masses closer than this (Da) are the same mass channel."""


def merged_instrument_masses(saved, selected_isotopes, reserve=None):
    """The instrument's mass list after loading a project.

    ``all_masses`` is the list of masses the instrument measured, and the
    sensitivity calibration compares it with the calibration folders one by
    one. The selected isotopes are stored with their tabulated masses
    (``22.98977``) while the instrument reports its own calibrated ones
    (``22.98665``), so adding them as they are put a second entry next to
    every selected mass and the calibration folders no longer matched.

    A selected isotope mass is therefore added only when no measured mass
    lies within :data:`SAME_MASS_TOLERANCE`. Lists saved by earlier versions
    that already hold such pairs are cleaned the same way: a tabulated mass
    that sits next to a measured one is dropped.

    Args:
        saved: Masses stored in the project (may be ``None``).
        selected_isotopes: ``{element: [tabulated masses]}``.
        reserve: ``{sample: [measured masses]}`` kept for the samples.

    Returns:
        list[float]: Sorted masses, one per mass channel.
    """
    import numpy as _np
    tabulated = {float(m) for ms in (selected_isotopes or {}).values() for m in ms}
    measured = {float(m) for m in (saved or [])}
    for ms in (reserve or {}).values():
        measured.update(float(m) for m in ms)
    instrument = sorted(m for m in measured if m not in tabulated)
    arr = _np.asarray(instrument, dtype=float)

    def near_instrument(m):
        return arr.size > 0 and float(_np.min(_np.abs(arr - m))) < SAME_MASS_TOLERANCE

    out = list(instrument)
    for m in sorted(tabulated | (measured & tabulated)):
        if not near_instrument(m) and m not in out:
            out.append(m)
    return sorted(out)


class ProjectLoadCancelled(Exception):
    """Raised when the target window is closed while a project is loading."""


def _alive(obj):
    """Return True when ``obj``'s underlying C++ object still exists.

    Closing a window destroys its widgets while the Python wrappers survive,
    so any callback still running against that window must check this before
    touching it or PySide6 raises ``Internal C++ object already deleted``.

    Args:
        obj (QObject | None): Candidate widget or window.
    Returns:
        bool: True when the object is safe to touch.
    """
    if obj is None:
        return False
    try:
        from shiboken6 import isValid
    except Exception:
        return True
    try:
        return bool(isValid(obj))
    except Exception:
        return False


class SaveProjectThread(QThread):
    """Run the heavy project-save work off the UI thread."""

    progress = Signal(int, str)
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, filepath, main_window, include_reserve=True):
        """Store the destination path and the window whose state is saved.

        Args:
            filepath (str): Destination .itproj path.
            main_window: The MainWindow whose project state is written.
            include_reserve (bool): Also write the reserve of unselected isotopes.
        """
        super().__init__()
        self._filepath = filepath
        self._main_window = main_window
        self._include_reserve = include_reserve

    def run(self) -> None:
        """Write the project, emitting progress and a final success/failure signal."""
        try:
            save_project_v2(
                self._filepath,
                self._main_window,
                lambda pct, msg="": self.progress.emit(int(pct), msg),
                include_reserve=self._include_reserve,
            )
            self.succeeded.emit(self._filepath)
        except Exception as exc:
            _itk_log.exception("Handled exception in SaveProjectThread.run")
            self.failed.emit(str(exc))


def samples_waiting_for_spectrum(mw) -> set:
    """Samples of a just-opened project whose resolved spectrum was not saved with it.

    Projects saved before spectra were stored, or saved while a run folder
    was out of reach, have none. Their spectrum is read from the run folder
    only when the user asks for it in the Spectrum view, never on its own:
    the folder may be on a drive that is gone, and reading every snapshot of
    a run takes a while.

    Args:
        mw: The main window, after the project's data was restored.

    Returns:
        set: Names of the samples whose spectrum waits for the user.
    """
    stored = getattr(mw, 'sample_raw_spectrum', None) or {}
    return {name for name in (getattr(mw, 'sample_to_folder_map', None) or {})
            if (stored.get(name) or {}).get('spectrum') is None}


class ProjectManager:
    """
    Handles saving and loading of IsotopeTrack project files.
    Manages project state serialization/deserialization including canvas workflows.
    """
    
    def __init__(self, main_window: MainWindow):
        """Initialize the ProjectManager with a reference to the main window.

        Args:
            main_window (object): Reference to the MainWindow instance
        """
        self.main_window: MainWindow = main_window
        self.project_version = '1.15.0'
        
        if getattr(sys, 'frozen', False):
            base_path = sys._MEIPASS
        else:
            base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        
        self.icon_path = os.path.join(base_path, 'images', 'save_icon.ico')
        self.icon_path_mac = os.path.join(base_path, 'images', 'save_icon.icns')
        
    def _set_file_icon_cross_platform(self, file_path):
        """
        Set custom icon for the saved project file on both Windows and macOS.
        
        Args:
            file_path (str): Path to the saved project file
            
        Returns:
            bool: True if successful, False otherwise
        """
        if not Path(self.icon_path).exists():
            _itk_log.warning(f"Icon file not found at: {self.icon_path}")
            return False
        
        system = platform.system()
        
        try:
            if system == "Darwin":  
                return self._set_icon_macos(file_path)
            elif system == "Windows":
                return self._set_icon_windows(file_path)
            else:  
                return self._set_icon_linux(file_path)
        except Exception as e:
            _itk_log.exception("Handled exception in _set_file_icon_cross_platform")
            _itk_log.error(f"Error setting file icon: {e!s}")
            return False
    
    def _set_icon_macos(self, file_path):
        """
        Set custom icon for macOS using native tools.
        
        Args:
            file_path (str): Path to the saved project file
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            try:
                from Foundation import NSWorkspace, NSImage
                
                workspace = NSWorkspace.sharedWorkspace()
                image = NSImage.alloc().initWithContentsOfFile_(self.icon_path)
                
                if image:
                    success = workspace.setIcon_forFile_options_(
                        image,
                        str(file_path),
                        0
                    )
                    if success:
                        return True
            except ImportError:
                _itk_log.debug("Handled exception in _set_icon_macos")
            
            applescript = f'''
            use framework "Foundation"
            use framework "AppKit"
            
            set sourcePath to "{self.icon_path}"
            set destPath to "{file_path!s}"
            
            set sourceImage to current application's NSImage's alloc()'s initWithContentsOfFile:sourcePath
            if sourceImage is not missing value then
                set workspace to current application's NSWorkspace's sharedWorkspace()
                set success to workspace's setIcon:sourceImage forFile:destPath options:0
                return success as boolean
            else
                return false
            end if
            '''
            
            result = subprocess.run(
                ['osascript', '-e', applescript],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            return result.returncode == 0
            
        except Exception as e:
            _itk_log.exception("Handled exception in _set_icon_macos")
            _itk_log.error(f"macOS icon setting error: {e!s}")
            return False
    
    def _set_icon_windows(self, file_path):
        """
        Set custom icon for Windows by registering file type.
        
        Args:
            file_path (str): Path to the saved project file
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            import winreg
            
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.itproj") as key:
                winreg.SetValue(key, "", winreg.REG_SZ, "IsotopeTrackProject")
            
            icon_key_path = r"Software\Classes\IsotopeTrackProject\DefaultIcon"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, icon_key_path) as key:
                winreg.SetValue(key, "", winreg.REG_SZ, f"{self.icon_path},0")
            
            name_key_path = r"Software\Classes\IsotopeTrackProject"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, name_key_path) as key:
                winreg.SetValue(key, "", winreg.REG_SZ, "IsotopeTrack Project File")
            
            try:
                import ctypes
                SHCNE_ASSOCCHANGED = 0x08000000
                SHCNF_IDLIST = 0x0000
                ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
            except Exception:
                _itk_log.exception("Handled exception in _set_icon_windows")
            
            return True
            
        except Exception as e:
            _itk_log.exception("Handled exception in _set_icon_windows")
            _itk_log.error(f"Windows icon setting error: {e!s}")
            return False
    
    def _set_icon_linux(self, file_path):
        """
        Set custom icon for Linux.
        
        Args:
            file_path (str): Path to the saved project file
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            desktop_file = Path(file_path).with_suffix('.desktop')
            
            desktop_content = f"""[Desktop Entry]
Version=1.15.0
Type=Application
Name=IsotopeTrack Project
Icon={self.icon_path}
Terminal=false
"""
            
            with open(desktop_file, 'w', encoding='utf-8') as f:
                f.write(desktop_content)
            
            desktop_file.chmod(0o755)
            return True
            
        except Exception as e:
            _itk_log.exception("Handled exception in _set_icon_linux")
            _itk_log.error(f"Linux icon setting error: {e!s}")
            return False
    
    def save_project(self, on_complete=None, blocking=False, save_as=False):
        """
        Save the current project state to a compressed file.

        Interactive saves run on a background thread so the UI stays responsive;
        the quit-before-close path passes blocking=True for a synchronous result.

        "Save" (``save_as=False``) writes silently to the project's current file
        when one exists, and only opens a file dialog for a project that has
        never been saved. "Save As" (``save_as=True``) always opens the dialog so
        the user can write a fresh copy under a new name.

        Args:
            on_complete (callable | None): Called with a single bool (success)
                when the save finishes.
            blocking (bool): When True, save synchronously and return the result.
            save_as (bool): When True, always prompt for a new filename.

        Returns:
            bool | None: The success flag when blocking; None when threaded.
        """
        current = getattr(self.main_window, '_project_filepath', None)
        if save_as or not current:
            filepath, _ = QFileDialog.getSaveFileName(
                self.main_window,
                "Save Project As" if save_as else "Save Project",
                current or "",
                "IsotopeTrack Project (*.itproj)"
            )
            if not filepath:
                if on_complete:
                    on_complete(False)
                return False if blocking else None

            if not filepath.endswith('.itproj'):
                filepath += '.itproj'
        else:
            # Silent save over the already-open project file.
            filepath = current

        self.main_window.save_current_parameters()
        refresh_calibration_snapshot(self.main_window)
        self._ui_progress(pct=0, visible=True)

        if blocking:
            with busy(self.main_window, "Saving project"):
                return self._save_blocking(filepath, on_complete)

        if getattr(self, '_save_thread', None) is not None and self._save_thread.isRunning():
            self._ui_progress(msg="A save is already in progress…")
            if on_complete:
                on_complete(False)
            return None

        self._save_on_complete = on_complete
        self._save_thread = SaveProjectThread(filepath, self.main_window)
        self._save_thread.progress.connect(self._on_save_progress)
        self._save_thread.succeeded.connect(self._on_save_succeeded)
        self._save_thread.failed.connect(self._on_save_failed)
        self._save_thread.start()
        self._save_job = busy_until_done(
            self.main_window, "Saving project", self._save_thread, delay=0.3)
        return None

    def _ui_progress(self, pct=None, msg=None, visible=None):
        """Drive the window's progress widgets, skipping destroyed ones.

        Every field is optional so callers can update any combination without
        touching widgets they do not care about. Returns early and reports
        failure when the owning window has already been closed.

        Args:
            pct (int | None): Progress percentage to display, if any.
            msg (str | None): Status text to display, if any.
            visible (bool | None): Progress bar visibility to apply, if any.
        Returns:
            bool: True when the owning window was still alive.
        """
        mw = self.main_window
        if not _alive(mw):
            return False
        bar = getattr(mw, 'progress_bar', None)
        if _alive(bar):
            if visible is not None:
                bar.setVisible(visible)
            if pct is not None:
                bar.setValue(int(pct))
        label = getattr(mw, 'status_label', None)
        if msg is not None and _alive(label):
            label.setText(msg)
        return True

    def _on_save_progress(self, pct, msg):
        """Update the progress bar and status label during a threaded save.

        Args:
            pct (int): Progress percentage (0–100).
            msg (str): Status message.
        """
        self._ui_progress(pct=pct, msg=msg)

    def _finalize_save_success(self, filepath):
        """Apply the post-save UI updates after a successful write."""
        self._set_file_icon_cross_platform(filepath)
        if not self._ui_progress(msg=f"Project saved: {filepath}", visible=False):
            return
        self.main_window.unsaved_changes = False
        self.main_window.update_window_title(filepath)
        try:
            from save_export.te_store import apply_te_store_after_save
            apply_te_store_after_save(self.main_window, filepath)
        except Exception:
            _itk_log.exception("Could not point the TE window at the saved project")
        # The project is now safely on disk; drop the autosave recovery snapshot.
        autosave = getattr(self.main_window, '_autosave', None)
        if autosave is not None:
            autosave.clear()

    def _on_save_succeeded(self, filepath):
        """Handle the worker thread's success signal on the UI thread."""
        self._finalize_save_success(filepath)
        self._end_save_job()
        callback, self._save_on_complete = getattr(self, '_save_on_complete', None), None
        if callback:
            callback(True)

    def _end_save_job(self):
        """Unlock the app after a threaded save."""
        job, self._save_job = getattr(self, '_save_job', None), None
        finished(job)

    def _on_save_failed(self, message):
        """Handle the worker thread's failure signal on the UI thread."""
        self._ui_progress(visible=False)
        self._end_save_job()
        QMessageBox.critical(
            self.main_window if _alive(self.main_window) else None, "Save Error",
            f"Error saving project: {message}"
        )
        callback, self._save_on_complete = getattr(self, '_save_on_complete', None), None
        if callback:
            callback(False)

    def _save_blocking(self, filepath, on_complete):
        """Save synchronously on the calling thread and return the result.

        Args:
            filepath (str): Destination .itproj path.
            on_complete (callable | None): Called with the success flag.
        Returns:
            bool: True on success, False on failure.
        """
        def progress_callback(pct, msg=""):
            """Update progress widgets during the blocking save.

            Args:
                pct (int): Progress percentage (0–100).
                msg (str): Status message.
            """
            self._ui_progress(pct=pct, msg=msg)
            QApplication.processEvents()

        try:
            save_project_v2(filepath, self.main_window, progress_callback)
            self._finalize_save_success(filepath)
            if on_complete:
                on_complete(True)
            return True
        except Exception as e:
            self._ui_progress(visible=False)
            _itk_log.exception("Handled exception in _save_blocking")
            QMessageBox.critical(
                self.main_window if _alive(self.main_window) else None, "Save Error",
                f"Error saving project: {e!s}"
            )
            if on_complete:
                on_complete(False)
            return False
        
    def load_project(self, filepath=None):
        """
        Load a previously saved project.
        
        Args:
            filepath: Filepath of the project. If None, user input will be taken via a file dialog

        Returns:
            bool: True if load was successful, False otherwise
        """
        if not filepath:
            filepath, _ = QFileDialog.getOpenFileName(
                self.main_window,
                "Load Project",
                "",
                "IsotopeTrack Project (*.itproj)"
            )

        if not filepath:
            return False

        with busy(self.main_window, "Opening project", can_close=True):
            return self._load_project(filepath)

    def _load_project(self, filepath):
        """Load a project file, reporting its progress.

        Args:
            filepath (str): Project file to open.

        Returns:
            bool: True if load was successful, False otherwise
        """
        try:
            self.main_window.reset_data_structures()

            self._ui_progress(pct=0, visible=True)

            def progress_callback(pct, msg):
                """Report load progress, aborting if the window has closed.

                ``processEvents`` below lets the user act mid-load, including
                closing this window, so the callback must verify the target
                still exists on every tick.

                Args:
                    pct (int): Progress percentage (0–100).
                    msg (str): Status message.
                """
                if not self._ui_progress(pct=pct, msg=msg):
                    raise ProjectLoadCancelled()
                QApplication.processEvents()

            result = load_project_auto(filepath, self.main_window, progress_callback)

            if not _alive(self.main_window):
                raise ProjectLoadCancelled()

            if isinstance(result, dict):
                self._restore_project_data(result)

            self._finalize_load()

            if not self._ui_progress(msg=f"Project loaded: {filepath}",
                                     visible=False):
                return False
            self.main_window.unsaved_changes = False
            self.main_window.update_window_title(filepath)
            return True

        except ProjectLoadCancelled:
            _itk_log.info("Project load abandoned: window closed during load")
            return False

        except Exception as e:
            self._ui_progress(visible=False)
            QMessageBox.critical(
                self.main_window if _alive(self.main_window) else None,
                "Load Error",
                f"Error loading project: {e!s}"
            )
            return False
        
    def _finalize_load(self):
        """Common post-load setup for both v1 and v2 formats."""
        mw = self.main_window
        mw._raw_spectrum_missing = set()
        mw._raw_spectrum_on_request = samples_waiting_for_spectrum(mw)

        mw.update_sample_table()

        if mw.current_sample and mw.current_sample in mw.data_by_sample:
            mw.data = mw.data_by_sample[mw.current_sample].copy()
            mw.time_array = mw.time_array_by_sample[mw.current_sample].copy()
            if mw.current_sample in mw.sample_detected_peaks:
                mw.detected_peaks = mw.sample_detected_peaks[mw.current_sample].copy()

        if mw.selected_isotopes:
            mw.all_masses = merged_instrument_masses(
                mw.all_masses, mw.selected_isotopes,
                getattr(mw, 'sample_reserve_masses', None))

            if not mw.periodic_table_widget:
                from widget.periodic_table_widget import PeriodicTableWidget
                mw.periodic_table_widget = PeriodicTableWidget()
                mw.periodic_table_widget.selection_confirmed.connect(
                    mw.handle_isotopes_selected
                )
            mw.periodic_table_widget.update_available_masses(mw.all_masses)
            mw._update_periodic_table_selections()

        mw.update_parameters_table()

        if hasattr(mw, '_global_sigma') and hasattr(mw, 'sigma_spinbox'):

            mw.sigma_spinbox.blockSignals(True)
            mw.sigma_spinbox.setValue(mw._global_sigma)
            mw.sigma_spinbox.blockSignals(False)
            sia_manager = getattr(mw, 'sia_manager', None)
            if sia_manager is not None and hasattr(sia_manager, '_refresh_source_label'):
                sia_manager._refresh_source_label()
        sigma_mode = getattr(mw, '_sigma_mode', 'global')
        if hasattr(mw, 'sigma_global_radio') and hasattr(mw, 'sigma_per_isotope_radio'):

            mw.sigma_global_radio.blockSignals(True)
            mw.sigma_per_isotope_radio.blockSignals(True)
            if sigma_mode == 'per_isotope':
                mw.sigma_per_isotope_radio.setChecked(True)
            else:
                mw.sigma_global_radio.setChecked(True)
            mw.sigma_global_radio.blockSignals(False)
            mw.sigma_per_isotope_radio.blockSignals(False)

        self._migrate_sample_parameters()

        if mw.current_sample:
            for row in range(mw.sample_table.rowCount()):
                item = mw.sample_table.item(row, 0)
                if item and item.text() == mw.current_sample:
                    mw.sample_table.selectRow(row)
                    mw.on_sample_selected(item)
                    break

        canvas_state = getattr(mw, '_pending_canvas_workflow', None)
        if canvas_state:
            try:
                self._deserialize_canvas_state(canvas_state)
            except Exception as e:
                _itk_log.exception("Handled exception in _finalize_load")
                _itk_log.error(f"Warning: Could not restore canvas workflow: {e}")
            finally:
                mw._pending_canvas_workflow = None

        mw._build_element_lookup_cache()
            
    def _migrate_sample_parameters(self):
        """
        Ensure all per-element parameter dicts contain every field that the
        current version of the app expects.  Fields that are absent (because
        the project was saved by an older version) are filled in with safe
        defaults so the UI and detection code never encounter KeyError /
        unexpected None values.

        New fields and their defaults
        ──────────────────────────────
        sigma            → current _global_sigma   (per-isotope CPLN sigma)
        split_method     → "1D Watershed"           (particle-splitting mode)
        valley_ratio     → 0.50                     (watershed valley depth)
        share_split_counts → True                   (split-count correction)
        use_window_size  → False                    (custom background window)
        window_size      → 5000                     (background window length)
        integration_method → "Background"           (peak-area integration)
        iterative        → True                     (iterative background est.)
        """
        global_sigma = getattr(self.main_window, '_global_sigma', 0.55)
        for sample_params in self.main_window.sample_parameters.values():
            for elem_params in sample_params.values():
                if not isinstance(elem_params, dict):
                    continue
                elem_params.setdefault('sigma', global_sigma)
                elem_params.setdefault('split_method', '1D Watershed')
                elem_params.setdefault('valley_ratio', 0.50)
                elem_params.setdefault('share_split_counts', True)
                elem_params.setdefault('use_window_size', False)
                elem_params.setdefault('window_size', 5000)
                elem_params.setdefault('integration_method', 'Background')
                elem_params.setdefault('iterative', True)

    def _collect_project_data(self, canvas_state):
        """
        Collect all project data for saving.
        
        Args:
            canvas_state (dict): Serialized canvas state
            
        Returns:
            dict: Project data dictionary
        """
        return {
            'selected_isotopes': self.main_window.selected_isotopes,
            'data_by_sample': self.main_window.data_by_sample,
            'time_array_by_sample': self.main_window.time_array_by_sample,
            'sample_parameters': self.main_window.sample_parameters,
            'sample_detected_peaks': self.main_window.sample_detected_peaks,
            'sample_dwell_times': self.main_window.sample_dwell_times,
            'sample_results_data': self.main_window.sample_results_data,
            'isotope_method_preferences': self.main_window.isotope_method_preferences,
            'sample_particle_data': self.main_window.sample_particle_data,
            'sample_analysis_dates': self.main_window.sample_analysis_dates,
            'sample_to_folder_map': self.main_window.sample_to_folder_map,
            'element_thresholds': self.main_window.element_thresholds,
            'element_limits': getattr(self.main_window, 'element_limits', {}),
            'sample_run_info': self.main_window.sample_run_info,
            'sample_method_info': getattr(self.main_window, 'sample_method_info', {}),
            
            'calibration_results': self.main_window.calibration_results,
            'average_transport_rate': self.main_window.average_transport_rate,
            'selected_transport_rate_methods': self.main_window.selected_transport_rate_methods,
            'transport_rate_methods': getattr(self.main_window, 'transport_rate_methods', calibration_registry.default_transport_labels()),

            'element_mass_fractions': self.main_window.mass_fraction_service.element_mass_fractions,
            'element_densities': self.main_window.mass_fraction_service.element_densities,
            'element_molecular_weights': self.main_window.mass_fraction_service.element_molecular_weights,
            'sample_mass_fractions': self.main_window.mass_fraction_service.sample_mass_fractions,
            'sample_densities': self.main_window.mass_fraction_service.sample_densities,
            'sample_molecular_weights': self.main_window.mass_fraction_service.sample_molecular_weights,

            'sample_dilutions': getattr(self.main_window, 'sample_dilutions', {}),
            
            'overlap_threshold_percentage': getattr(self.main_window, 'overlap_threshold_percentage', 75.0),
            '_global_sigma': getattr(self.main_window, '_global_sigma', 0.55),
            '_sigma_mode': getattr(self.main_window, '_sigma_mode', 'global'),
            '_exclusion_regions_by_sample': getattr(self.main_window, '_exclusion_regions_by_sample', {}),
            'multi_element_particles': getattr(self.main_window, 'multi_element_particles', []),
            'detection_states': getattr(self.main_window, 'detection_states', {}),
            'needs_initial_detection': list(getattr(self.main_window, 'needs_initial_detection', set())),
            
            'sidebar_width': getattr(self.main_window, 'sidebar_width', 200),
            'sidebar_visible': getattr(self.main_window, 'sidebar_visible', True),
            'current_sample': self.main_window.current_sample,
            
            'csv_config': getattr(self.main_window, 'csv_config', None),
            'saturation_filter_enabled': getattr(self.main_window, 'saturation_filter_enabled', False),
            'saturation_remove': getattr(self.main_window, 'saturation_remove', True),
            'saturation_limit_overrides': getattr(self.main_window, 'saturation_limit_overrides', {}),
            'saturation_filtered_peaks': getattr(self.main_window, 'saturation_filtered_peaks', {}),
            'saturation_filtered_multi': getattr(self.main_window, 'saturation_filtered_multi', {}),
            'saturation_windows': getattr(self.main_window, 'saturation_windows', {}),
            'saturation_excluded_time_s': getattr(self.main_window, 'saturation_excluded_time_s', {}),
            'sample_flow_rate_ul_s': getattr(self.main_window, 'sample_flow_rate_ul_s', None),
            'sample_flow_rate_unit': getattr(self.main_window, 'sample_flow_rate_unit', 'µL/min'),
            'pending_csv_processing': getattr(self.main_window, 'pending_csv_processing', False),
            
            'element_parameter_hashes': getattr(self.main_window, 'element_parameter_hashes', {}),
            '_display_label_to_element': getattr(self.main_window, '_display_label_to_element', {}),
            
            'all_masses': self.main_window.all_masses,
            'folder_paths': getattr(self.main_window, 'folder_paths', []),
            
            'canvas_state': canvas_state,
            
            'version': self.project_version,
            'save_timestamp': datetime.datetime.now().isoformat(),
            'application_version': '1.15.0',
        }
    
    def _restore_project_data(self, project_data):
        """Restore project data from loaded file.

        Args:
            project_data (dict): Dictionary containing project data
        """
        self.main_window.selected_isotopes = project_data.get('selected_isotopes', {})
        self.main_window.data_by_sample = project_data.get('data_by_sample', {})
        self.main_window.time_array_by_sample = project_data.get('time_array_by_sample', {})
        self.main_window.sample_parameters = project_data.get('sample_parameters', {})
        self.main_window.sample_detected_peaks = project_data.get('sample_detected_peaks', {})
        self.main_window.sample_dwell_times = project_data.get('sample_dwell_times', {})
        self.main_window.sample_results_data = project_data.get('sample_results_data', {})
        self.main_window.isotope_method_preferences = project_data.get('isotope_method_preferences', {})
        self.main_window.sample_particle_data = project_data.get('sample_particle_data', {})
        self.main_window.sample_analysis_dates = project_data.get('sample_analysis_dates', {})
        self.main_window.sample_to_folder_map = project_data.get('sample_to_folder_map', {})
        self.main_window.element_thresholds = project_data.get('element_thresholds', {})
        self.main_window.element_limits = project_data.get('element_limits', {})
        self.main_window.sample_run_info = project_data.get('sample_run_info', {})
        self.main_window.sample_method_info = project_data.get('sample_method_info', {})
        
        self.main_window.calibration_results = project_data.get('calibration_results', {})
        self.main_window.average_transport_rate = project_data.get('average_transport_rate', 0)
        self.main_window.selected_transport_rate_methods = project_data.get('selected_transport_rate_methods', [])
        self.main_window.transport_rate_methods = project_data.get('transport_rate_methods', calibration_registry.default_transport_labels())
        
        self.main_window.mass_fraction_service.element_mass_fractions = project_data.get('element_mass_fractions', {})
        self.main_window.mass_fraction_service.element_densities = project_data.get('element_densities', {})
        self.main_window.mass_fraction_service.element_molecular_weights = project_data.get('element_molecular_weights', {})
        self.main_window.mass_fraction_service.sample_mass_fractions = project_data.get('sample_mass_fractions', {})
        self.main_window.mass_fraction_service.sample_densities = project_data.get('sample_densities', {})
        self.main_window.mass_fraction_service.sample_molecular_weights = project_data.get('sample_molecular_weights', {})

        self.main_window.sample_dilutions = project_data.get('sample_dilutions', {})
        
        self.main_window.overlap_threshold_percentage = project_data.get('overlap_threshold_percentage', 75.0)
        self.main_window._global_sigma = project_data.get('_global_sigma', 0.55)
        self.main_window._sigma_mode = project_data.get('_sigma_mode', 'global')
        self.main_window._exclusion_regions_by_sample = project_data.get('_exclusion_regions_by_sample', {})
        self.main_window.sample_status = project_data.get('sample_status', {})
        self.main_window.multi_element_particles = project_data.get('multi_element_particles', [])
        self.main_window.saturation_filter_enabled = project_data.get('saturation_filter_enabled', False)
        self.main_window.saturation_remove = project_data.get('saturation_remove', True)
        self.main_window.saturation_limit_overrides = project_data.get('saturation_limit_overrides', {})
        self.main_window.saturation_filtered_peaks = project_data.get('saturation_filtered_peaks', {})
        self.main_window.saturation_filtered_multi = project_data.get('saturation_filtered_multi', {})
        particles_as_tables(self.main_window)
        self.main_window.saturation_windows = project_data.get('saturation_windows', {})
        self.main_window.saturation_excluded_time_s = project_data.get('saturation_excluded_time_s', {})
        self.main_window.sample_flow_rate_ul_s = project_data.get('sample_flow_rate_ul_s')
        self.main_window.sample_flow_rate_unit = project_data.get('sample_flow_rate_unit', 'µL/min')
        if hasattr(self.main_window, '_sync_saturation_filter_ui'):
            self.main_window._sync_saturation_filter_ui()
        self.main_window.detection_states = project_data.get('detection_states', {})
        
        needs_initial_detection_list = project_data.get('needs_initial_detection', [])
        self.main_window.needs_initial_detection = set(needs_initial_detection_list)
        
        self.main_window.sidebar_width = project_data.get('sidebar_width', 200)
        self.main_window.sidebar_visible = project_data.get('sidebar_visible', True)
        self.main_window.current_sample = project_data.get('current_sample', None)
        
        self.main_window.csv_config = project_data.get('csv_config', None)
        self.main_window.pending_csv_processing = project_data.get('pending_csv_processing', False)
        
        self.main_window.element_parameter_hashes = project_data.get('element_parameter_hashes', {})
        self.main_window._display_label_to_element = project_data.get('_display_label_to_element', {})
        
        self.main_window._formatted_label_cache = {}
        self.main_window._element_data_cache = {}
        
        self.main_window.all_masses = project_data.get('all_masses', None)
        self.main_window.folder_paths = project_data.get('folder_paths', [])
        
        if self.main_window.current_sample:
            if self.main_window.current_sample in self.main_window.data_by_sample:
                self.main_window.data = self.main_window.data_by_sample[self.main_window.current_sample].copy()
            if self.main_window.current_sample in self.main_window.time_array_by_sample:
                self.main_window.time_array = self.main_window.time_array_by_sample[self.main_window.current_sample].copy()
            if self.main_window.current_sample in self.main_window.sample_detected_peaks:
                self.main_window.detected_peaks = self.main_window.sample_detected_peaks[self.main_window.current_sample].copy()
            else:
                self.main_window.detected_peaks = {}
        else:
            self.main_window.data = {}
            self.main_window.time_array = None
            self.main_window.detected_peaks = {}
        
        canvas_state = project_data.get('canvas_state', None)
        if canvas_state:
            self.main_window._pending_canvas_workflow = canvas_state
    
    def _serialize_canvas_state(self):
        """
        Serialize the current canvas state for saving.
        
        Args:
            None
            
        Returns:
            dict | None: Serialized canvas state or None if no canvas exists
        """
        if not hasattr(self.main_window, 'canvas_results_dialog') or not self.main_window.canvas_results_dialog:
            return None
        
        canvas_dialog = self.main_window.canvas_results_dialog
        scene = canvas_dialog.canvas.scene
        if not scene:
            return None

        try:
            from widget.canvas_widgets import StickyNoteItem
        except ImportError:
            _itk_log.debug("Handled exception in _serialize_canvas_state")
            StickyNoteItem = None
        
        canvas_state = {
            'workflow_nodes': [],
            'workflow_links': [],
            'sticky_notes': [],
            'zoom': getattr(canvas_dialog.canvas, '_zoom', 1.0),
            'scene_rect': {
                'x': scene.sceneRect().x(),
                'y': scene.sceneRect().y(),
                'width': scene.sceneRect().width(),
                'height': scene.sceneRect().height()
            }
        }
        
        node_id_map = {}
        
        for i, node in enumerate(scene.workflow_nodes):
            node_id = f"node_{i}"
            node_id_map[node] = node_id
            
            node_data = {
                'id': node_id,
                'title': node.title,
                'node_type': node.node_type,
                'position': {
                    'x': node.position.x(),
                    'y': node.position.y()
                }
            }
            
            self._serialize_node_config(node, node_data)
            canvas_state['workflow_nodes'].append(node_data)
        
        for link in scene.workflow_links:
            if link.source_node in node_id_map and link.sink_node in node_id_map:
                link_data = {
                    'source_node_id': node_id_map[link.source_node],
                    'source_channel': link.source_channel,
                    'sink_node_id': node_id_map[link.sink_node],
                    'sink_channel': link.sink_channel,
                    'enabled': link.enabled
                }
                canvas_state['workflow_links'].append(link_data)

        if StickyNoteItem is not None:
            for item in scene.items():
                if isinstance(item, StickyNoteItem):
                    note_data = {
                        'text': item._text,
                        'color_index': item._color_index,
                        'font_size': item._font_size,
                        'transparent': item._transparent,
                        'position': {
                            'x': item.pos().x(),
                            'y': item.pos().y()
                        },
                        'width': item.size().width(),
                        'height': item.size().height(),
                    }
                    canvas_state['sticky_notes'].append(note_data)
        
        return canvas_state
    
    def _serialize_node_config(self, node, node_data):
        """Serialize node-specific configuration.

        Args:
            node (object): Workflow node to serialize
            node_data (dict): Dictionary to store node data
        """
        config_attributes = [
            'selected_sample', 'selected_samples', 'selected_data_type',
            'selected_isotopes', 'sum_replicates', 'replicate_samples',
            'sample_config', 'sample_filters', 'selected_sources', 'merged_name',
            'merge_singles', 'sample_groups', 'duplicate_resolutions',
            'own_dilutions', 'insights_number',
            'config', '_has_input', '_has_output', 'input_channels', 'output_channels',
            # Particle Classifier (tools/particle_classifier_node.py)
            'definitions', 'groups', 'overlap_mode', 'unmatched_mode',
            'unclassified_color', 'group_pooling_policies',
            '_has_unresolved_issues', 'confound_dismissals',
            'saved_cluster_state',
            # Custom Cluster Test sweep snapshot (results/cluster/tools.py)
            '_cluster_test_state'
        ]

        for attr in config_attributes:
            if hasattr(node, attr):
                value = getattr(node, attr)
                if isinstance(value, set):
                    value = list(value)
                if attr in ('saved_cluster_state',
                            '_cluster_test_state') and value:
                    try:
                        import pickle
                        pickle.dumps(value)
                    except Exception:
                        _itk_log.exception("Handled exception in _serialize_node_config")
                        continue
                node_data[attr] = value

        if getattr(node, '_figures', None):
            try:
                from results.shared_plot_utils import serialize_node_figures
                node_data['figures'] = serialize_node_figures(node)
            except Exception:
                _itk_log.exception("Handled exception in _serialize_node_config")

        self._serialize_batch_output(node, node_data)

    def _serialize_batch_output(self, node, node_data):
        """Bake a Batch Windows node's combined output into its saved data.

        The Batch Windows node aggregates data from other windows, which a
        single-window project file cannot contain. Its computed output is stored
        as a static snapshot so the batch's results survive on their own and are
        replayed when the project is reopened. The raw signals of the windows
        are not stored a second time: the snapshot keeps the particle results
        and the mean signal of each isotope, which is what the isotope
        correction uses. The project's own raw signals are saved as usual.

        Args:
            node (object): Workflow node being serialized.
            node_data (dict): Destination dictionary for this node's saved data.
        """
        if not getattr(node, 'selected_windows', None) and not getattr(node, '_kept_parts', None):
            saved = getattr(node, '_saved_output_snapshot', None)
            if saved:
                node_data['batch_output_snapshot'] = self._batch_snapshot(saved)
            return
        if not hasattr(node, 'get_output_data'):
            return
        try:
            out = node.get_output_data()
            if out:
                node_data['batch_output_snapshot'] = self._batch_snapshot(out)
        except Exception:
            _itk_log.exception("Handled exception in _serialize_batch_output")
    
    def _batch_snapshot(self, output):
        """Return the part of a Batch Windows output that is stored in a project.

        The window reference and the raw signals are left out. A snapshot from
        an older project that still holds raw signals but no mean signals gets
        its means computed from them first.

        Args:
            output (dict): Output of the node, live or replayed from a snapshot.

        Returns:
            dict: The output without ``parent_window`` and ``data``, with ``mean_signal``.
        """
        snapshot = {k: v for k, v in output.items() if k not in ('parent_window', 'data')}
        raw = output.get('data') or {}
        if raw and not snapshot.get('mean_signal'):
            isotopes = output.get('available_isotopes') or {}
            snapshot['mean_signal'] = {sample: self._old_batch_means(arrays, isotopes)
                                       for sample, arrays in raw.items()}
        return snapshot

    def _old_batch_means(self, arrays, isotopes):
        """Return the mean signals of one sample of an older batch snapshot.

        The source window is not available, so blanked (non-finite) points are
        left out but exclusion regions cannot be.

        Args:
            arrays (dict): Signal arrays keyed by mass.
            isotopes (dict): ``{element: [isotope masses]}``.

        Returns:
            dict: ``{isotope label: mean counts}``.
        """
        means = {}
        keys = [k for k in arrays if isinstance(k, (int, float))]
        for element, masses in isotopes.items():
            for mass in masses:
                key = min(keys, key=lambda k: abs(k - mass)) if keys else None
                if key is None or abs(key - mass) > 0.5:
                    continue
                values = np.asarray(arrays[key], dtype=float)
                values = values[np.isfinite(values)]
                if values.size:
                    label = self.main_window.get_formatted_label(f"{element}-{mass:.4f}")
                    means[label] = float(np.mean(values))
        return means

    def _deserialize_canvas_state(self, canvas_state):
        """Recreate the canvas state from saved data.

        Args:
            canvas_state (dict): Serialized canvas state dictionary
        """
        if not canvas_state:
            return
        
        try:
            from widget.canvas_widgets import (BatchSampleSelectorNode,
                CanvasResultsDialog, SampleSelectorNode, MultipleSampleSelectorNode,
                HistogramPlotNode, ElementBarChartPlotNode, CorrelationPlotNode,
                PieChartPlotNode, ElementCompositionPlotNode, HeatmapPlotNode,
                IsotopicRatioPlotNode, TrianglePlotNode, ClusteringPlotNode, AIAssistantNode, MolarRatioPlotNode, BoxPlotNode,
                CorrelationMatrixNode, ConcentrationComparisonNode, NetworkDiagramNode,
                FigureBuilderNode,
                ParticleFilterNode,TempPassThroughNode, ParticleClassifierNode,
                StickyNoteItem,
            )
        except ImportError as e:
            QMessageBox.warning(
                self.main_window,
                "Canvas Import Error",
                f"Could not import canvas components: {e!s}\n"
                "Canvas workflow will not be restored."
            )
            return
        
        if not hasattr(self.main_window, 'canvas_results_dialog') or not self.main_window.canvas_results_dialog:
            self.main_window.canvas_results_dialog = CanvasResultsDialog(self.main_window)
        
        scene = self.main_window.canvas_results_dialog.canvas.scene
        
        scene.clear_workflow()
        
        scene_rect = canvas_state.get('scene_rect', {})
        if scene_rect:
            scene.setSceneRect(
                scene_rect.get('x', -1000),
                scene_rect.get('y', -1000), 
                scene_rect.get('width', 2000),
                scene_rect.get('height', 2000)
            )
        
        node_map = {}
        
        node_type_map = {
            "batch_sample_selector": BatchSampleSelectorNode,
            "sample_selector": SampleSelectorNode,
            "multiple_sample_selector": MultipleSampleSelectorNode,
            "particle_filter": ParticleFilterNode,
            "temp_pass_through": TempPassThroughNode,
            "particle_classifier": ParticleClassifierNode,
            "histogram_plot": HistogramPlotNode,
            "element_bar_chart_plot": ElementBarChartPlotNode,
            "correlation_plot": CorrelationPlotNode,
            "pie_chart_plot": PieChartPlotNode,
            "element_composition_plot": ElementCompositionPlotNode,
            "heatmap_plot": HeatmapPlotNode,
            "molar_ratio_plot": MolarRatioPlotNode,
            "box_plot": BoxPlotNode,
            "isotopic_ratio_plot": IsotopicRatioPlotNode,
            "triangle_plot": TrianglePlotNode,
            "clustering_plot": ClusteringPlotNode,
            "ai_assistant": AIAssistantNode,
            "correlation_matrix": CorrelationMatrixNode,
            "concentration_comparison": ConcentrationComparisonNode,    
            "network_diagram": NetworkDiagramNode,
            "figure_builder": FigureBuilderNode,
        }
        
        for node_data in canvas_state.get('workflow_nodes', []):
            node_type = node_data.get('node_type')
            node_id = node_data.get('id')
            
            if node_type in node_type_map:
                workflow_node = node_type_map[node_type](self.main_window)
                
                self._deserialize_node_config(workflow_node, node_data)
                
                position = node_data.get('position', {'x': 0, 'y': 0})
                pos = QPointF(position['x'], position['y'])
                
                scene.add_node(workflow_node, pos)
                node_map[node_id] = workflow_node
        
        # Restore saved links with interactive connection rules (type
        # compatibility + input cardinality) suspended — a project saved
        # before those rules existed must reload exactly as saved rather than
        # having any now-"invalid" link silently dropped. Also suppress the
        # per-link data push: pushing inside add_link recomputes each source
        # node's output once per outgoing link (a filter feeding N plots
        # would compute N times, re-pulling its own upstream each time),
        # which makes load time balloon as the workflow graph grows. A single
        # flush_data_flow() pass afterwards computes each node once instead.
        _prev_enforce = getattr(scene, '_enforce_connection_rules', True)
        scene._enforce_connection_rules = False
        scene._suppress_data_flow = True
        try:
            for link_data in canvas_state.get('workflow_links', []):
                source_node_id = link_data.get('source_node_id')
                sink_node_id = link_data.get('sink_node_id')

                if source_node_id in node_map and sink_node_id in node_map:
                    source_node = node_map[source_node_id]
                    sink_node = node_map[sink_node_id]
                    source_channel = link_data.get('source_channel', 'output')
                    sink_channel = link_data.get('sink_channel', 'input')

                    link = scene.add_link(source_node, source_channel, sink_node, sink_channel)
                    if link and 'enabled' in link_data:
                        link.enabled = link_data['enabled']
        finally:
            scene._enforce_connection_rules = _prev_enforce
            scene._suppress_data_flow = False
        scene.flush_data_flow()

        for note_data in canvas_state.get('sticky_notes', []):
            try:
                note = StickyNoteItem(text=note_data.get('text', 'Double-click to edit…'))
                note._color_index = note_data.get('color_index', 0)
                note._font_size = note_data.get('font_size', 9)
                note._transparent = note_data.get('transparent', False)
                pos = note_data.get('position', {'x': 0, 'y': 0})
                note.setPos(QPointF(pos['x'], pos['y']))
                w = note_data.get('width', StickyNoteItem.MIN_W)
                h = note_data.get('height', StickyNoteItem.MIN_H)
                note.resize(w, h)
                scene.addItem(note)
            except Exception as e:
                _itk_log.exception("Handled exception in _deserialize_canvas_state")
                _itk_log.error(f"Warning: Could not restore sticky note: {e}")

        saved_zoom = canvas_state.get('zoom', None)
        if saved_zoom is not None:
            try:
                canvas_view = self.main_window.canvas_results_dialog.canvas
                canvas_view.set_zoom(saved_zoom)
            except Exception as e:
                _itk_log.exception("Handled exception in _deserialize_canvas_state")
                _itk_log.error(f"Warning: Could not restore canvas zoom: {e}")
    
    def _deserialize_node_config(self, workflow_node, node_data):
        """Restore node configuration from saved data.

        Args:
            workflow_node (object): Node to configure
            node_data (dict): Saved node configuration
        """
        config_attributes = [
            'selected_sample', 'selected_samples', 'selected_data_type',
            'selected_isotopes', 'sum_replicates', 'replicate_samples',
            'sample_config', 'sample_filters', 'selected_sources', 'merged_name',
            'merge_singles', 'sample_groups', 'duplicate_resolutions',
            'own_dilutions', 'insights_number',
            'config', '_has_input', '_has_output', 'input_channels', 'output_channels',
            # Particle Classifier (tools/particle_classifier_node.py)
            'definitions', 'groups', 'overlap_mode', 'unmatched_mode',
            'unclassified_color', 'group_pooling_policies',
            '_has_unresolved_issues', 'confound_dismissals',
            'saved_cluster_state',
            # Custom Cluster Test sweep snapshot (results/cluster/tools.py)
            '_cluster_test_state'
        ]

        for attr in config_attributes:
            if attr in node_data:
                value = node_data[attr]
                if attr in ['needs_initial_detection'] and isinstance(value, list):
                    value = set(value)
                setattr(workflow_node, attr, value)

        upgrade = getattr(workflow_node, 'upgrade_restored_config', None)
        if callable(upgrade):
            try:
                upgrade()
            except Exception:
                _itk_log.exception("Handled exception upgrading a restored node config")

        figures = node_data.get('figures')
        if figures:
            workflow_node._restored_figure_configs = [
                dict(cfg) for cfg in figures if isinstance(cfg, dict)
            ]

        if 'batch_output_snapshot' in node_data:
            snapshot = self._batch_snapshot(node_data['batch_output_snapshot'])
            if 'particle_data' in snapshot:
                snapshot['particle_data'] = ParticleTable.of(snapshot['particle_data'] or [])
            workflow_node._saved_output_snapshot = snapshot

    def _reset_data_structures(self):
        """Reset all data structures before loading a saved project.

        Args:
            None
        """
        data_structures = [
            'selected_isotopes', 'data_by_sample', 'time_array_by_sample',
            'sample_parameters', 'sample_detected_peaks', 'sample_dwell_times',
            'sample_results_data', 'isotope_method_preferences', 'sample_particle_data',
            'sample_analysis_dates', 'sample_to_folder_map', 'element_thresholds',
            'element_limits', 'sample_run_info', 'sample_method_info', 'sample_tuning_info',
            'sample_raw_spectrum', '_interference_by_sample',
            'sample_dilutions'
        ]
        
        for attr in data_structures:
            setattr(self.main_window, attr, {})
        self.main_window.mass_fraction_service.reset()


        self.main_window.needs_initial_detection = set()
        
        self.main_window.multi_element_particles = []
        self.main_window.saturation_filter_enabled = False
        self.main_window.saturation_filtered_peaks = {}
        self.main_window.saturation_filtered_multi = {}
        self.main_window.saturation_windows = {}
        self.main_window.saturation_excluded_time_s = {}
        if hasattr(self.main_window, '_sync_saturation_filter_ui'):
            self.main_window._sync_saturation_filter_ui()
        self.main_window.folder_paths = []
        
        self.main_window._formatted_label_cache = {}
        self.main_window._element_data_cache = {}
        self.main_window._display_label_to_element = {}
        
        self.main_window.current_sample = None
        self.main_window.data = {}
        self.main_window.time_array = None
        self.main_window.detected_peaks = {}
        self.main_window.all_masses = None
        self.main_window.sample_reserve_masses = {}
        self.main_window.session_reserve = {}
        
        self.main_window.overlap_threshold_percentage = 50.0
        self.main_window._global_sigma = 0.55
        self.main_window._sigma_mode = 'global'
        self.main_window._exclusion_regions_by_sample = {}
        self.main_window.sample_status = {}
        self.main_window.sidebar_width = 200
        self.main_window.sidebar_visible = True
        self.main_window.csv_config = None
        self.main_window.pending_csv_processing = False
        
        self.main_window.calibration_results = {
            "Liquid weight": {},
            "Number based": {},
            "Mass based": {},
            "Ionic Calibration": {}
        }
        self.main_window.average_transport_rate = 0
        self.main_window.selected_transport_rate_methods = []
        self.main_window.transport_rate_methods = calibration_registry.default_transport_labels()
        
        self.main_window.sample_table.setRowCount(0)
        self.main_window.parameters_table.setRowCount(0)
        self.main_window.results_table.clear_rows()
        self.main_window.multi_element_table.clear_rows()
        
        self.main_window.plot_widget.clear()
        
        if hasattr(self.main_window, 'summary_label'):
            self.main_window.summary_label.setText("Select an element to view summary statistics")
    
    def _update_ui_after_load(self):
        """Update UI components after loading project.

        Args:
            None
        """
        if hasattr(self.main_window, 'sigma_spinbox'):
            self.main_window.sigma_spinbox.blockSignals(True)
            self.main_window.sigma_spinbox.setValue(self.main_window._global_sigma)
            self.main_window.sigma_spinbox.blockSignals(False)
        
        self.main_window._build_element_lookup_cache()
        
        if (self.main_window.selected_isotopes and 
            self.main_window.all_masses and 
            not self.main_window.periodic_table_widget):
            
            from widget.periodic_table_widget import PeriodicTableWidget
            self.main_window.periodic_table_widget = PeriodicTableWidget()
            self.main_window.periodic_table_widget.selection_confirmed.connect(
                self.main_window.handle_isotopes_selected
            )
        
        if self.main_window.periodic_table_widget and self.main_window.all_masses:
            self.main_window.periodic_table_widget.update_available_masses(self.main_window.all_masses)
            if self.main_window.selected_isotopes:
                self.main_window._update_periodic_table_selections()
        
        self.main_window.update_sample_table()
        
        if self.main_window.current_sample and self.main_window.sample_table.rowCount() > 0:
            for row in range(self.main_window.sample_table.rowCount()):
                item = self.main_window.sample_table.item(row, 0)
                if item and item.text() == self.main_window.current_sample:
                    self.main_window.sample_table.selectRow(row)
                    self.main_window.on_sample_selected(item)
                    break
        elif self.main_window.sample_table.rowCount() > 0:
            item = self.main_window.sample_table.item(0, 0)
            if item:
                self.main_window.sample_table.selectRow(0)
                self.main_window.on_sample_selected(item)
        
        if hasattr(self.main_window, 'update_calibration_display'):
            self.main_window.update_calibration_display()
        
        if hasattr(self.main_window, 'sidebar') and hasattr(self.main_window, 'sidebar_visible'):
            if not self.main_window.sidebar_visible:
                self.main_window.toggle_sidebar()
    
    def _check_version_compatibility(self, file_version):
        """
        Check if the file version is compatible with current version.
        
        Args:
            file_version (str): Version string from saved file
            
        Returns:
            bool: True if compatible, False if there might be issues
        """
        try:
            file_major, file_minor = map(float, file_version.split('.'))
            current_major, current_minor = map(float, self.project_version.split('.'))
            
            if file_major == current_major:
                return True
            
            if file_major > current_major:
                return False
                
            return True
            
        except (ValueError, AttributeError):
            _itk_log.exception("Handled exception in _check_version_compatibility")
            return True
    
    def get_project_info(self, file_path):
        """
        Get basic information about a project file without fully loading it.
        
        Args:
            file_path (str): Path to the project file
            
        Returns:
            dict | None: Project information dictionary or None if error
        """
        try:
            with gzip.open(file_path, 'rb') as f:
                project_data = pickle.load(f)
                
            return {
                'version': project_data.get('version', 'Unknown'),
                'save_timestamp': project_data.get('save_timestamp', 'Unknown'),
                'application_version': project_data.get('application_version', 'Unknown'),
                'sample_count': len(project_data.get('data_by_sample', {})),
                'element_count': len(project_data.get('selected_isotopes', {})),
                'has_canvas_state': project_data.get('canvas_state') is not None,
                'file_size_mb': Path(file_path).stat().st_size / (1024 * 1024)
            }
        except Exception as e:
            _itk_log.exception("Handled exception in get_project_info")
            _itk_log.error(f"Error reading project info: {e!s}")
            return None