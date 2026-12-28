"""What the windows of the number and the mass method have in common.

Both methods get the transport rate from detected particles, so that both
windows begin in the same way: the samples, the isotope, the detection settings,
the plot and what was detected. :class:`ParticleMethod` has these parts. What
follows, and the calculation, is in :mod:`calibration_methods.TE_number` and
:mod:`calibration_methods.TE_mass`.
"""
from __future__ import annotations

import logging
from collections import Counter

import pyqtgraph as pg
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.samples import free_name
from calibration_methods import calibration_registry
from calibration_methods.te_common import (
    action_button,
    base_stylesheet,
    confirm_remove_samples,
    export_table_to_csv,
    hint_label,
    make_remove_button,
    mark_project_unsaved,
    panel_header,
    remove_menu_icon,
    remove_menu_label,
    row_of,
    scroll_to,
    section_stylesheet,
    show_status,
    style_remove_button,
)
from calibration_methods.te_detection import detect_sample
from calibration_methods.te_parameters import DetectionSettingsTable
from calibration_methods.te_runs import (
    add_runs,
    arrays_of,
    choose_runs,
    each_with_progress,
    notes_of,
    read_signals,
    run_from,
)
from core.detection.settings import AUTOMATIC
from core.model import Isotope, element_data, isotopes_of
from processing import detection_registry
from processing.peak_detection import PeakDetection
from tools.theme import theme
from ui import icons
from ui.busy_lock import busy_while
from ui.dialogs.open_data import show_not_read
from ui.widgets.amounts import UnitFollower
from ui.widgets.closed_bands import show_closed
from ui.widgets.collapsible import CollapsibleSection
from ui.widgets.no_wheel import NoWheelComboBox
from ui.widgets.signal_curves import add_legend, add_line, draw_detection, label_plot
from utils.unit import units
from widget.custom_plot_widget import EnhancedPlotWidget
from widget.periodic_table_widget import PeriodicTableWidget
from widget.results_table_view import ResultsTableView

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.te_window")

ICONS = {"nu": "📁", "tofwerk": "⚗️", "data": "📄"}
"""The icon of each kind of run."""

KINDS = {"nu": "folders", "data": "CSV files", "tofwerk": "TOFWERK files"}
"""How the samples of each kind are called."""


class ParticleMethod(QMainWindow):
    """A method that gets the transport rate from detected particles.

    The samples are in ``samples``, by the path of their run. A method builds
    its own parts of the window and takes over what was detected:

    - :meth:`_build_samples` makes ``sample_view``, the widget with the samples,
      and :meth:`_list_samples` fills it.
    - :meth:`_build_results` adds the sections below the plot. One of them holds
      :meth:`_detected_particles`.
    - :meth:`fill_calibration_table` shows what the calculation starts from.
    - :meth:`_clear_results` takes away results that do not apply any more, and
      :meth:`_new_isotope` what was typed for another isotope.
    - :meth:`_more_state` and :meth:`_restore_results` keep the rest of the
      window in a project.
    """

    calibration_completed = Signal(str, float)
    """Name of the method and transport rate in µL/s, after a calculation."""

    signals_changed = Signal()
    """There are other signals, or other time ranges are left out of them."""

    fits_changed = Signal()
    """Particles were detected again, or a line was calculated again."""

    NAME = ""
    """Name of the method, in the progress while a project opens."""

    MEASURED = {"Total Counts": "total_counts"}
    """What the table shows of a particle besides its times, by the title of the column."""

    ELEMENT_HINT = ""
    """What stands next to the chosen isotope."""

    REMOVED = ""
    """What the user is told before samples are removed."""

    PATHS = "folder_paths"
    """Where a project keeps the paths of the samples."""

    def __init__(self, parent=None):
        """Build the window, still without samples.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.samples = {}
        self.selected_element = None
        self.restoring = False
        self.flow_rate_ul_s = lambda: None
        self.periodic_table_widget = None
        self._project = None
        self._marked_particle = None
        self._peak_detector = PeakDetection()
        self._build_page()
        self.apply_theme()
        self._theme_cleanup = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_cleanup())

    @property
    def isotope(self):
        """Isotope | None: The one that the particles are detected in."""
        element = self.selected_element
        return Isotope(element["selected_isotope"], element["symbol"]) if element else None

    @property
    def all_masses(self):
        """list[float]: Every mass that was measured in a sample."""
        return sorted({mass for run in self.samples.values() for mass in run.masses})

    def _ready(self):
        """list[Run]: The samples that have a signal."""
        return [run for run in self.samples.values() if run.signal is not None]

    def _shown(self):
        """Run | None: The sample that is chosen above the plot."""
        return self.samples.get(self.sample_combo.currentData())

    def _efficiency(self, transport_rate):
        """The transport efficiency in %, None without a sample flow rate."""
        return calibration_registry.transport_efficiency_percent(transport_rate, self.flow_rate_ul_s())

    def apply_theme(self, *_):
        """Use the colours of the theme."""
        p = theme.palette
        self.setStyleSheet(base_stylesheet(p) + section_stylesheet(p))
        style_remove_button(self.remove_samples_btn, p)

    def _build_page(self):
        page = QWidget()
        self._page = QVBoxLayout(page)
        self._page.setContentsMargins(16, 12, 16, 16)
        self._page.setSpacing(6)
        self.samples_section, layout = self._add_section("1 ·  Sample Data")
        self._build_samples(layout)
        self.element_section, layout = self._add_section("2 ·  Element Selection", QHBoxLayout)
        self._build_element(layout)
        self.detection_section, layout = self._add_section("3 ·  Detection Parameters")
        self._build_detection(layout)
        self._build_plot()
        self._build_results()
        UnitFollower(self, self._show_particles)
        self._page.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        self.setCentralWidget(scroll)
        self.setMinimumSize(1200, 900)

    def _add_section(self, title, layout_type=QVBoxLayout):
        """Add a section to the page.

        Args:
            title (str): Text of its header.
            layout_type (type): Layout of its content, a column or a row.

        Returns:
            tuple[CollapsibleSection, QBoxLayout]: The section, and the layout
            to put its content in.
        """
        section = CollapsibleSection(title)
        layout = layout_type(section.content_widget)
        row = layout_type is QHBoxLayout
        layout.setContentsMargins(12, 10 if row else 8, 12, 10)
        layout.setSpacing(10 if row else 8)
        self._page.addWidget(section)
        return section, layout

    def _build_samples(self, layout):
        raise NotImplementedError

    def _build_results(self):
        raise NotImplementedError

    def _sample_buttons(self, text, tip):
        """The buttons to add and to remove samples, and the label that counts them.

        Args:
            text (str): Text on the button to add samples.
            tip (str): What is removed with a sample.

        Returns:
            tuple[QPushButton, QPushButton, QLabel]: The three widgets.
        """
        self.remove_samples_btn = make_remove_button(self.remove_selected_samples, tip)
        self.folder_status_label = QLabel()
        show_status(self.folder_status_label, "No folders selected", False)
        return action_button(text, self.select_folders, width=230, icon=icons.IMPORT), self.remove_samples_btn, self.folder_status_label

    def _use_sample_view(self, view, lowest, highest):
        """Take a widget as the list of the samples.

        Args:
            view (QAbstractItemView): Table or list with a row for each sample.
            lowest (int): Its lowest height, in pixels.
            highest (int): Its largest height.
        """
        self.sample_view = view
        view.setAlternatingRowColors(True)
        view.setSelectionMode(view.SelectionMode.ExtendedSelection)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self._show_sample_menu)
        view.setMinimumHeight(lowest)
        view.setMaximumHeight(highest)

    def _build_element(self, layout):
        self.element_button = action_button("Open Periodic Table", self.show_periodic_table, width=210,
                                            icon=icons.ELEMENTS)
        self.element_button.setEnabled(False)
        self.element_selection_label = QLabel()
        show_status(self.element_selection_label, "Selected Element: None", False)
        layout.addWidget(QLabel("Element:"))
        layout.addWidget(self.element_button)
        layout.addWidget(self.element_selection_label)
        if self.ELEMENT_HINT:
            hint = hint_label(self.ELEMENT_HINT)
            hint.setWordWrap(False)
            layout.addSpacing(16)
            layout.addWidget(hint)
        layout.addStretch()

    def _build_detection(self, layout):
        layout.addWidget(hint_label("Configure detection parameters per sample. "
                                    "Click a row to preview its signal in the plot below."))
        methods = NoWheelComboBox()
        methods.addItems(detection_registry.selectable_labels())
        methods.setCurrentText(AUTOMATIC)
        self.detection_params_table = DetectionSettingsTable()
        self.detection_params_table.itemSelectionChanged.connect(self._show_chosen_row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Global Method:"))
        row.addWidget(methods)
        row.addWidget(action_button(
            "Apply to All Samples", lambda: self.detection_params_table.use_method(methods.currentText())))
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(self.detection_params_table)
        self.detect_button = action_button(
            "Detect Particles for All Samples", self.detect_particles_all_samples, main=True, height=36,
            icon=icons.DETECT)
        self.detect_button.setEnabled(False)
        layout.addLayout(row_of(self.detect_button))

    def _build_plot(self):
        group = QGroupBox("Signal Visualization")
        layout = QVBoxLayout(group)
        layout.setSpacing(6)
        self.sample_combo = NoWheelComboBox()
        self.sample_combo.currentIndexChanged.connect(lambda _index: self.show_sample())
        self.visualization_status_label = QLabel("Click on a sample row above to preview its signal")
        self.visualization_status_label.setObjectName("hintLabel")
        row = QHBoxLayout()
        row.addWidget(QLabel("Sample:"))
        row.addWidget(self.sample_combo)
        row.addWidget(self.visualization_status_label)
        row.addStretch()
        layout.addLayout(row)
        self.plot_widget = EnhancedPlotWidget()
        self.plot_widget.setMinimumHeight(280)
        self.plot_widget.exclusionRegionsChanged.connect(self._keep_regions)
        layout.addWidget(self.plot_widget)
        self._page.addWidget(group)

    def _detected_particles(self, height, export):
        """The table with the detected particles of the sample above the plot.

        Args:
            height (int): Its lowest height, in pixels.
            export (str): Text on the button that exports the particles.

        Returns:
            QWidget: The table, with its title and button.
        """
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(6)
        layout.addWidget(panel_header("Detection Results"))
        layout.addWidget(hint_label("Click a particle row to zoom in on it in the plot above."))
        self.results_table = ResultsTableView()
        self.results_table.set_table(self._titles(), [])
        self.results_table.horizontalHeader().setStretchLastSection(True)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.selectionModel().selectionChanged.connect(lambda *_: self._show_particle())
        self.results_table.setMinimumHeight(height)
        layout.addWidget(self.results_table)
        layout.addWidget(action_button(export, self.export_results_to_csv, icon=icons.EXPORT),
                         alignment=Qt.AlignmentFlag.AlignRight)
        return panel

    def select_folders(self):
        """Let the user choose samples, and add them."""
        choose_runs(self, "Load Particle Samples", self.add_samples)

    def add_samples(self, paths):
        """Add samples to those that are there.

        When the isotope is chosen already, they are ready to be detected.

        Args:
            paths (list[str]): Run folders, TOFWERK files or data files, all of
                the same kind.
        """
        if add_runs(self, self.samples, paths, self.isotope, self._project):
            self._show_samples()
            if self.isotope:
                self._show_signals()

    def _show_samples(self):
        """List the samples, and tell how many there are of each kind."""
        self._list_samples()
        self.element_button.setEnabled(bool(self.samples))
        with QSignalBlocker(self.sample_combo):
            shown = self.sample_combo.currentData()
            self.sample_combo.clear()
            for run in self.samples.values():
                self.sample_combo.addItem(run.name, run.path)
            self.sample_combo.setCurrentIndex(max(0, self.sample_combo.findData(shown)))
        names = [run.name for run in self.samples.values() if not run.error]
        kinds = Counter(run.kind for run in self.samples.values() if not run.error)
        parts = ", ".join(f"{kinds[kind]} {text}" for kind, text in KINDS.items() if kinds[kind])
        show_status(self.folder_status_label,
                    f"{len(names)} valid samples loaded" + (f" ({parts})" if parts else ""))
        if names:
            more = f"  +{len(names) - 3} more" if len(names) > 3 else ""
            self.samples_section.collapse(f"{len(names)} samples  —  {', '.join(names[:3])}{more}")
        else:
            self.samples_section.set_status("")

    def _list_samples(self):
        raise NotImplementedError

    def show_periodic_table(self):
        """Let the user choose the isotope of the particles."""
        table = self.periodic_table_widget
        if table is None:
            table = self.periodic_table_widget = PeriodicTableWidget()
            table.selection_confirmed.connect(self.handle_isotopes_selected)
            if self.isotope:
                display = table.buttons[self.isotope.element].isotope_display
                if display:
                    display.select_preferred_isotope(self.isotope.mass)
        if self.all_masses:
            table.update_available_masses(self.all_masses)
        table.show()
        table.raise_()

    def handle_isotopes_selected(self, selected):
        """Use the isotope that was chosen in the periodic table, the first one of several.

        Args:
            selected (dict[str, list[float]]): Masses of the isotopes, by element.
        """
        isotope = isotopes_of(selected)[0]
        element = next(e for e in element_data() if e["symbol"] == isotope.element)
        self.use_isotope({**element, "selected_isotope": isotope.mass})

    def use_isotope(self, element):
        """Read an isotope from all samples, to detect its particles.

        What was detected and calculated with another one is taken away.

        Args:
            element (dict): The element, as in :func:`core.model.element_data`,
                with the mass of the isotope as ``selected_isotope``.
        """
        before, self.selected_element = self.isotope, element
        isotope = self.isotope
        if before and isotope != before:
            self._new_isotope(before)
        abundance = next((other.get("abundance", 0) for other in element.get("isotopes", ())
                          if Isotope(other["mass"], isotope.element).name == isotope.name), 0)
        show_status(self.element_selection_label,
                    f"Selected Element: {isotope.element} - {isotope.name} ({abundance:.1f}%)")
        self.element_section.collapse(f"{isotope.element}  —  {isotope.name}  ({abundance:.1f}%)")
        self._clear_results()
        read_signals(self, self._runs(), isotope, self._project)
        self._show_samples()
        self._show_signals()

    def masses_changed(self, isotopes):
        """Read the signals again when the chosen isotope takes another measured mass now.

        Args:
            isotopes (Container[Isotope]): Those that take another one.
        """
        for run in self._runs():
            run.stored = None
        if self.isotope in isotopes:
            self.use_isotope(self.selected_element)

    def _new_isotope(self, before):
        """Take away what was typed for another isotope.

        Args:
            before (Isotope): The isotope that was chosen before.
        """

    def _runs(self):
        """list[Run]: Everything that the isotope is read from."""
        return list(self.samples.values())

    def _show_signals(self):
        """Show the samples that have a signal, in the tables and in the plot."""
        self.detection_params_table.show_samples(self._ready(), self.isotope)
        self.detect_button.setEnabled(True)
        self.fill_calibration_table()
        if self._shown() is None or self._shown().signal is None:
            self._choose(next(iter(self._ready()), None))
        self.show_sample()
        self.signals_changed.emit()

    def fill_calibration_table(self):
        """Show what the calculation starts from: the particles of each sample."""
        raise NotImplementedError

    def _clear_results(self):
        raise NotImplementedError

    def _choose(self, run):
        """Choose a sample above the plot, without showing it yet."""
        if run is not None:
            with QSignalBlocker(self.sample_combo):
                self.sample_combo.setCurrentIndex(self.sample_combo.findData(run.path))

    def _show_chosen_row(self):
        """Show the sample whose detection settings were clicked."""
        run = self.samples.get(self.detection_params_table.chosen())
        if run is not None:
            self._choose(run)
            self.show_sample()

    @busy_while("Detecting particles", own_progress=True, delay=0.4)
    def detect_particles_all_samples(self):
        """Detect the particles of every sample, each one with its own settings."""
        samples = self._ready()
        if not samples:
            QMessageBox.warning(self, "Detection Error", "No valid samples available." if self.isotope
                                else "Please select an element first.")
            return
        problems = []
        for run in samples:
            run.found = None
        for run in each_with_progress(self, samples, "Detecting particles in"):
            try:
                self._detect(run, self.detection_params_table.settings_of(run.path))
            except Exception as error:
                _itk_log.exception("Could not detect the particles of %s", run.name)
                problems.append((run.name, error))
        if self._shown() is None or self._shown().found is None:
            self._choose(next((run for run in samples if run.found), None))
        self.fill_calibration_table()
        self.show_sample()
        self.fits_changed.emit()
        if problems:
            show_not_read(self, problems, "Detection Error",
                          "The particles of these samples could not be detected:")

    def _detect(self, run, settings):
        """Detect the particles of a sample outside the ranges that are left out."""
        run.found = detect_sample(self._peak_detector, run.signal, run.time, settings, run.regions)

    def show_run(self, path):
        """Show a sample, and scroll to its plot.

        Args:
            path (str): Path of its run.

        Returns:
            EnhancedPlotWidget: The plot.
        """
        self._choose(self.samples[path])
        self.show_sample()
        scroll_to(self.plot_widget)
        return self.plot_widget

    def use_settings(self, path, settings):
        """Change detection settings of a sample, and detect it again when it was detected before.

        Args:
            path (str): Path of its run.
            settings (dict): The new values.
        """
        self.detection_params_table.change(path, settings)
        mark_project_unsaved(self)
        run = self.samples[path]
        if run.found is not None:
            self._detect(run, self.detection_params_table.settings_of(path))
            self.fill_calibration_table()
        self._draw_again()

    def show_sample(self):
        """Show the sample above the plot: its signal, and its particles once they were detected."""
        run = self._shown()
        self._show_particles()
        if run is None or run.signal is None:
            self.plot_widget.clear()
            self._show_regions([])
            if run is not None and self.isotope:
                self.visualization_status_label.setText(f"No signal data available for: {run.name}")
            return
        what = "detection results" if run.found else "raw signal preview"
        self.visualization_status_label.setText(f"Showing {what} for: {run.name}")
        self._draw(run)

    def _draw(self, run):
        """Draw a sample, and the time ranges that are left out of it."""
        plot = self.plot_widget
        plot.clear()
        self._marked_particle = None
        if run.found:
            draw_detection(plot, run.time, run.signal, run.particles, run.found["lambda_bkgd"],
                           run.found["threshold"], "Raw Signal")
            label_plot(plot, f"Particle Detection Results – {run.name}", legend_size=20)
        else:
            add_line(plot, run.time, run.signal, "Raw Signal")
            add_legend(plot)
            label_plot(plot, f"Raw Signal Preview - {run.name}")
        plot.enableAutoRange()
        self._show_regions(run.regions)
        show_closed(plot, run.time, run.signal)

    def _show_regions(self, regions):
        """Show the time ranges that are left out of the sample above the plot."""
        shown = [bounds for *bounds, _scope in self.plot_widget.get_exclusion_regions()]
        if shown != [list(region["bounds"]) for region in regions]:
            with QSignalBlocker(self.plot_widget):
                self.plot_widget.set_exclusion_regions(regions)

    def _keep_regions(self):
        """Keep the time ranges on the plot, and use the sample without them from now on."""
        run = self._shown()
        if run is None:
            return
        run.regions = [{"bounds": (start, end), "scope": "sample", "element_key": None}
                       for start, end, _scope in self.plot_widget.get_exclusion_regions()]
        mark_project_unsaved(self)
        self.signals_changed.emit()
        if run.found is None:
            return
        self._detect(run, run.found["params"])
        self.fill_calibration_table()
        self.visualization_status_label.setText(
            f"{run.left_out:.2f} s left out, {len(run.particles)} particles used. Calculate again.")
        QTimer.singleShot(0, self, self._draw_again)

    def _draw_again(self):
        """Draw the sample again after its particles changed, without moving the view."""
        run = self._shown()
        if run is None or run.signal is None:
            return
        across, up = self.plot_widget.getPlotItem().getViewBox().viewRange()
        self._show_particles()
        self._draw(run)
        self.plot_widget.setXRange(*across, padding=0)
        self.plot_widget.setYRange(*up, padding=0)

    def _titles(self):
        """list[str]: The titles of the table with the particles."""
        return ["Sample Name", "Peak Start (s)", "Peak End (s)", *self.MEASURED]

    def _formats(self):
        """list[str | None]: How the numbers of each column of that table are written."""
        return [None, ".4f", ".4f", *(units.form("counts", ".0f") for _ in self.MEASURED)]

    def _rows(self, runs):
        """The rows of the table with the particles; behind each row is its particle.

        Args:
            runs (Iterable[Run]): The samples to show.

        Returns:
            list[list]: The rows.
        """
        return [[run.name, float(run.time[particle["left_idx"]]), float(run.time[particle["right_idx"]]),
                 *(float(particle[key]) for key in self.MEASURED.values()), particle]
                for run in runs for particle in run.particles]

    def _show_particles(self):
        """Show the particles of the sample above the plot, and count those of all samples."""
        run = self._shown()
        detected = [other for other in self.samples.values() if other.found]
        rows = self._rows([run] if run else [])
        self.results_table.set_table(self._titles(), rows, self._formats())
        if self.results_table.horizontalHeader().sortIndicatorSection() < 0:
            self.results_table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        if not detected:
            self.results_section.set_status("")
            return
        self.results_section.expand()
        count = f"{len(rows)} particle{'' if len(rows) == 1 else 's'}"
        everywhere = sum(len(other.particles) for other in detected)
        self.results_section.set_status(
            f"{count} in this sample · {everywhere} in all samples" if len(detected) > 1
            else f"{count} detected")

    def _show_particle(self):
        """Zoom to the particle whose row was clicked, and draw it in red."""
        row, run = self.results_table.selected_row(), self._shown()
        particle = None if row is None else self.results_table.cell_value(row, len(self._titles()))
        if particle is None or run is None:
            return
        plot = self.plot_widget
        if self._marked_particle is not None:
            plot.removeItem(self._marked_particle)
        part = slice(particle["left_idx"], particle["right_idx"] + 1)
        start, end = run.time[particle["left_idx"]], run.time[particle["right_idx"]]
        beside = max(2 * (end - start), 5.0)
        plot.enableAutoRange()
        plot.setXRange(max(0, start - beside), min(run.time[-1], end + beside), padding=0)
        self._marked_particle = pg.PlotCurveItem(
            x=run.time[part], y=run.signal[part], pen=pg.mkPen("r", width=1), name="Highlighted Peak")
        plot.addItem(self._marked_particle)

    def export_results_to_csv(self):
        """Export the particles of all samples to a CSV file."""
        table = ResultsTableView()
        table.set_table(self._titles(), self._rows(self.samples.values()),
                        self._formats())
        table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        export_table_to_csv(table, self)
        table.deleteLater()

    def _chosen_samples(self):
        """list[Run]: The samples that are selected in the list."""
        rows = {index.row() for index in self.sample_view.selectedIndexes()}
        return [run for row, run in enumerate(self.samples.values()) if row in rows]

    def _show_sample_menu(self, position):
        """Offer to remove the selected samples.

        Args:
            position (QPoint): Where the user clicked in the list.
        """
        chosen = self._chosen_samples()
        if not chosen:
            return
        menu = QMenu(self)
        remove = menu.addAction(remove_menu_icon(), remove_menu_label(len(chosen)))
        if menu.exec(self.sample_view.viewport().mapToGlobal(position)) == remove:
            self.remove_selected_samples()
        menu.deleteLater()

    def remove_selected_samples(self):
        """Remove the samples that are selected in the list, after the user agreed.

        Results that were calculated with them are taken away.
        """
        chosen = self._chosen_samples()
        if not chosen:
            QMessageBox.information(self, "Remove Samples",
                                    "Select the samples you want to remove in the list of samples.")
            return
        if not confirm_remove_samples(self, [run.name for run in chosen], self.REMOVED):
            return
        for run in chosen:
            del self.samples[run.path]
            self.detection_params_table.remove(run.path)
        self._clear_results()
        self._show_samples()
        self.fill_calibration_table()
        self.show_sample()
        self.signals_changed.emit()
        mark_project_unsaved(self)

    def attach_project_store(self, project_path, index):
        """Read the signals of the samples from a project from now on.

        Args:
            project_path (str | None): The project.
            index (dict): Where the signal of each sample is in it, by path.
        """
        self._project = project_path
        for run in self.samples.values():
            run.stored = index.get(run.path)

    def export_memory_arrays(self):
        """The signals of the samples, to store them in a project.

        Returns:
            dict: See :func:`calibration_methods.te_runs.arrays_of`.
        """
        return arrays_of(self.samples.values(), self.isotope)

    def export_project_state(self):
        """What a project keeps of the window besides the signals.

        The particles are not kept: they are detected again when the project is
        opened. Version 1.15 reads the same state.

        Returns:
            dict: The state.
        """
        settings = self.detection_params_table.settings()
        return {
            "folder_meta": {run.path: notes_of(run) for run in self.samples.values()},
            "sample_name_to_folder": {run.name: run.path for run in self.samples.values()},
            "all_masses": [float(mass) for mass in self.all_masses],
            "selected_element": dict(self.selected_element) if self.selected_element else None,
            "detection_params": [{"sample_name": self.samples[path].name, "params": params}
                                 for path, params in settings.items()],
            "detected": any(run.found for run in self.samples.values()),
            "exclusions": {run.name: run.regions for run in self.samples.values() if run.regions},
            **self._more_state(),
        }

    def _more_state(self):
        raise NotImplementedError

    def restore_project_state(self, state, project_path, index, *more, progress=None):
        """Fill the window from a session that was saved in a project.

        Args:
            state (dict): From :meth:`export_project_state`.
            project_path (str | None): The project.
            index (dict): Where the signal of each sample is in it, by path.
            *more: What the method needs besides, see :meth:`_restore_runs`.
            progress (callable | None): Called with how much is done, from 0 to
                1, and a text.
        """
        report = progress or (lambda share, text: None)
        self.restoring = True
        try:
            report(0.05, f"{self.NAME}: restoring samples")
            names = self._restore_runs(state, project_path, index, *more)
            element = state.get("selected_element")
            if element and element.get("selected_isotope") is not None:
                report(0.2, f"{self.NAME}: loading signals")
                self.use_isotope(dict(element))
                self._restore_settings(state, names)
                if state.get("detected") and self._ready():
                    report(0.45, f"{self.NAME}: detecting particles")
                    self.detect_particles_all_samples()
                report(0.75, f"{self.NAME}: restoring results")
                self._restore_results(state, names)
            report(1.0, f"{self.NAME} restored")
        finally:
            self.restoring = False

    def _restore_runs(self, state, project_path, index):
        """Fill the list of samples from a project, without their signals.

        Returns:
            dict[str, str]: The name that each sample has in the project, by
            path. Samples with the same name get other ones.
        """
        notes = state.get("folder_meta") or {}
        regions = state.get("exclusions") or {}
        names = {}
        self.samples.clear()
        for path in state.get(self.PATHS) or ():
            run = run_from(path, notes.get(path) or {}, index.get(path), state.get("all_masses") or ())
            names[path] = run.name
            run.regions = list(regions.get(run.name) or ())
            run.name = free_name(run.name, {other.name for other in self.samples.values()})
            self.samples[path] = run
        self._project = project_path
        if self.samples:
            self._show_samples()
        return names

    def _restore_settings(self, state, names):
        """Give the samples the detection settings of a project."""
        for path, saved in rows_by_path(state.get("detection_params"), names, lambda row: row.get("sample_name")):
            if self.samples[path].signal is not None:
                self.detection_params_table.change(path, saved.get("params") or {})

    def _restore_results(self, state, names):
        raise NotImplementedError


def rows_by_path(rows, names, name_of):
    """The rows of a table in a project, with the sample that each one is about.

    Args:
        rows (list | None): The rows. Several may be of samples with the same
            name, these are in the order of the samples.
        names (dict[str, str]): The name of each sample in the project, by path.
        name_of (callable): Gives the name in a row.

    Yields:
        tuple[str, object]: Path of the sample, and its row.
    """
    waiting = {}
    for row in rows or ():
        waiting.setdefault(name_of(row), []).append(row)
    for path, name in names.items():
        if waiting.get(name):
            yield path, waiting[name].pop(0)
