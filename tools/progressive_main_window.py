"""Progressive loading system for main window with splash screen support."""
import sys
import threading
from argparse import ArgumentParser

from PySide6.QtCore import QObject, Signal, QTimer
from PySide6.QtWidgets import QApplication
from ui.main_window import MainWindow
from tools.cli_utils import get_selected_isotopes, CliArguments
from tools.logging_utils import logging_manager
from widget.periodic_table_widget import PeriodicTableWidget
import logging
_itk_log = logging.getLogger("IsotopeTrack.tools.progressive_main_window")


class ProgressiveMainWindow(QObject):
    """
    Progressive main window loader with step-by-step initialization and progress reporting.
    """

    progress_updated = Signal(int, str)
    loading_complete = Signal()

    def __init__(self, cli_parser: ArgumentParser):
        """Initialize the progressive main window loader.

        Args:
            cli_parser (argparse.ArgumentParser): Parser used to get the Cli arguments.
        """
        super().__init__()
        self.cli_parser = cli_parser
        if not hasattr(self, 'logger'):
            self.logger = logging_manager.get_logger('ProgressiveMainWindow')
        self.main_window = None
        self.current_step = 0
        self.loading_steps = [
            (80, "Building the main window...", self.step_init_core),
            (95, "Opening...", self.step_preload_mass_fraction_db),
            (95, "Opening...", self.step_parse_cli_arguments),
        ]

    def start_loading(self):
        """Start the progressive loading process."""
        self.current_step = 0
        self.process_next_step()

    def process_next_step(self):
        """Do the next step, and let the start screen draw itself before the one after it."""
        if self.current_step < len(self.loading_steps):
            progress, status, step_func = self.loading_steps[self.current_step]
            self.progress_updated.emit(progress, status)
            QApplication.processEvents()

            try:
                step_func()
                self.current_step += 1

                QTimer.singleShot(0, self.process_next_step)

            except Exception as e:
                _itk_log.exception("Handled exception in process_next_step")
                self.progress_updated.emit(100, f"Error: {e!s}")
                self.loading_complete.emit()
        else:
            self.loading_complete.emit()

    def step_init_core(self):
        """Build the main window."""
        self.main_window = MainWindow()

    def step_parse_cli_arguments(self):
        """Parse the command line arguments, and do what they say."""
        if len(sys.argv) <= 1 or not isinstance(self.main_window, MainWindow):
            return

        self.log_status("Parsing cli arguments")

        # Parsing arguments
        arguments: CliArguments = CliArguments.from_args_parser_namespace(self.cli_parser.parse_args())

        self.log_status(f"Arguments : {arguments}")

        if arguments.project_file:
            self.log_status("Project loading via CLI")
            self.main_window.load_project(filepath=str(arguments.project_file))
            return

        loaded_files = False

        if arguments.nu_files:
            self.log_status("Nu data loading via CLI")
            self.main_window.import_samples(
                [str(path) for path in arguments.nu_files
                 if path.exists() and path.is_dir()]
            )
            loaded_files = True

        if arguments.tofwerk_files:
            has_h5_extention = lambda path: ".h5" == path.suffix.lower()

            self.log_status("TOFWERK (.H5) data loading via CLI")
            self.main_window.import_samples(
                [str(path) for path in arguments.tofwerk_files
                 if path.exists() and has_h5_extention(path)]
            )
            loaded_files = True

        periodic_table = self.main_window.periodic_table_widget
        if loaded_files and isinstance(periodic_table, PeriodicTableWidget):
            periodic_table.hide()
            selected_isotopes_by_element = get_selected_isotopes(arguments.isotopes, arguments.presets)
            if selected_isotopes_by_element:
                # Tries to load the isotopes
                selected_isotopes_count = sum([len(masses) for masses in selected_isotopes_by_element.values()])
                self.log_status(f"Selecting {selected_isotopes_count} isotopes(s) via CLI")
                updated_element_cout, not_loaded_elements = periodic_table.update_selection(
                    selected_isotopes_by_element)

                # Automatically confirms the loaded isotopes
                self.log_status(f"Selected {updated_element_cout} / {selected_isotopes_count} isotopes. "
                                f"Missing elements/isotopes: {not_loaded_elements}")
                periodic_table.confirm_selections()
        else:
            if not loaded_files:
                self.log_status("No files loaded --> No isotope loaded")
            else:
                self.log_status("No periodic table loaded --> No isotope loaded")

    def get_main_window(self):
        """
        Get the loaded main window.
        
        Returns:
            MainWindow: The initialized main window instance
        """
        return self.main_window

    def step_preload_mass_fraction_db(self):
        """Load the database of mass fractions in a second thread, so that the main window does not wait for it.

        A dialog that needs it earlier waits until it is there.
        """
        if not isinstance(self.main_window, MainWindow):
            return
        threading.Thread(target=self.main_window.compound_db.auto_load_csv, name="mass-fractions", daemon=True).start()

    def log_status(self, message: str):
        """
        Logs the message that's given.

        Notes: This method is made to be extended as needed.

        Args:
            message (str): String that will be displayed in the log.
        """
        self.logger.info(message)
