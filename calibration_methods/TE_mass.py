"""The mass method: the transport rate from two calibrations of the same isotope.

Particles of a known size give the counts per fg that reach the detector. Ionic
standards give the counts per second at a concentration, see
:mod:`calibration_methods.te_standards`. The rate is the second divided by the
first.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QListWidget,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from scipy import stats

from calibration_methods.result_tiles import ResultTiles, number_text
from ui import icons
from ui.widgets.amounts import (
    UnitFollower,
    show_amounts,
    shown,
    unit_title,
)
from calibration_methods.te_common import (
    action_button,
    fixed_item,
    hint_label,
    mark_project_unsaved,
    panel_header,
    particle_mass_from_diameter,
    row_of,
    scroll_to,
    texts_of,
)
from calibration_methods.te_runs import arrays_of
from calibration_methods.te_standards import IonicStandards
from calibration_methods.te_window import ICONS, ParticleMethod
from tools.theme import theme
from utils.unit import units
from widget.custom_plot_widget import StyledPlotWidget

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.TE_mass")

FG_PER_UL = 1000.0
"""How many fg are in a µL at 1 ppb."""

LEFT_OUT = -1.0
"""The diameter of a sample that is not used."""

COLORS = ((30, 144, 255, 180), (50, 205, 50, 180), (255, 69, 0, 180), (147, 112, 219, 180),
          (255, 215, 0, 180), (0, 191, 255, 180), (255, 127, 80, 180), (32, 178, 170, 180))
"""The colours of the samples in the size distribution."""


class MassMethodWidget(ParticleMethod):
    """The window of the mass method."""

    NAME = "Mass method"
    MEASURED = {"Total Counts": "total_counts", "Peak Height (counts)": "max_height"}
    ELEMENT_HINT = "Right-click an element to select specific isotopes."
    REMOVED = "The regression and transport rate are cleared — calculate again."
    PATHS = "particle_folder_paths"

    DIAMETER = 100
    """Diameter of the particles until the user types another one, in nm."""

    _regression = None
    """The fit through the particles: its ``points``, ``slope`` in counts per fg, ``intercept`` and ``r2``."""
    _rate = None
    """The transport rate that was calculated last, in µL/s."""
    _source = ()
    """What it is from, see :meth:`_show_rate`."""
    _sizes = ()
    """Label, nominal and measured diameters of each sample, in nm."""

    _left_out = {}
    """The samples of each size that a warning left out, with their diameters, by diameter and density."""

    def __init__(self, parent=None):
        """Build the window, still without samples.

        Args:
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("Mass Method Calibration")

    def apply_theme(self, *_):
        """Use the colours of the theme."""
        super().apply_theme()
        self.ionic.apply_theme()
        self._draw_again()

    def _draw_again(self):
        """Show the results again, because the colours or the units changed."""
        if self._regression:
            self._draw_regression()
        if self._sizes:
            self._draw_sizes()
        self.refresh_efficiency()

    def _build_samples(self, layout):
        layout.addWidget(hint_label("Select multiple folders containing particle analysis data. "
                                    "Each folder represents one sample."))
        add, remove, status = self._sample_buttons(
            "Select Particle Folders",
            "Remove the selected particle samples: their data, detection results and table rows")
        row = QHBoxLayout()
        row.addWidget(add)
        row.addStretch()
        row.addWidget(remove)
        layout.addLayout(row)
        view = QListWidget()
        view.itemClicked.connect(self._open_settings)
        self._use_sample_view(view, 120, 180)
        layout.addWidget(view)
        layout.addWidget(status)

    def _list_samples(self):
        self.sample_view.clear()
        for run in self.samples.values():
            self.sample_view.addItem(
                f"{ICONS[run.kind]} {run.name} - {f'Error: {run.error}' if run.error else 'Loaded'}")

    def _open_settings(self, item):
        """Show the detection settings of the sample that was clicked.

        Args:
            item (QListWidgetItem): Its row in the list.
        """
        self.detection_params_table.choose(list(self.samples)[self.sample_view.row(item)])
        self.detection_section.expand()

    def _build_results(self):
        self.results_section, layout = self._add_section("4 ·  Detection Results")
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._detected_particles(200, "Export Data to CSV"))
        splitter.addWidget(self._files())
        splitter.setSizes([600, 400])
        layout.addWidget(splitter)
        self.calibration_section, layout = self._add_section("5 ·  Ionic Calibration")
        self.ionic = IonicStandards()
        self.ionic.removed.connect(self._clear_rate)
        self.ionic.signals_changed.connect(self.signals_changed)
        self.ionic.fit_changed.connect(self.fits_changed)
        layout.addWidget(self.ionic)
        self.analysis_section, layout = self._add_section("6 ·  Mass Analysis & Transport Rate")
        layout.setSpacing(10)
        self._build_analysis(layout)

    def _files(self):
        """The panel with the size of the particles of each sample."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(panel_header("File Information"))
        layout.addWidget(hint_label("Files with the same diameter are averaged into one point (mean ± SD). "
                                    "Type -1 as the diameter to leave a file out of the calibration."))
        self.file_info_table = QTableWidget(0, 4)
        show_amounts(self.file_info_table, (
            "File Name", "Diameter (nm)", "Density (g/cm³)", "Avg Total Count"), {1: "diameter", 3: "counts"})
        self.file_info_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.file_info_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.file_info_table.setAlternatingRowColors(True)
        self.file_info_table.setMinimumHeight(200)
        self.file_info_table.itemChanged.connect(self._keep_typed)
        layout.addWidget(self.file_info_table)
        return panel

    def _build_analysis(self, layout):
        self.regression_plot = StyledPlotWidget()
        self.regression_plot.setLabel("left", "Average Counts")
        self.regression_plot.setLabel("bottom", "Particle Mass", units=units.unit("mass"))
        self.regression_plot.setMinimumHeight(320)
        self.regression_plot.legend.anchor((1, 1), (1, 1), offset=(-20, -60))
        self.tiles = ResultTiles()
        self.diameter_distribution_plot = StyledPlotWidget()
        self.diameter_distribution_plot.setLabel("left", "Particles")
        self.diameter_distribution_plot.setLabel("bottom", "Diameter", units=units.unit("diameter"))
        self.diameter_distribution_plot.setMinimumHeight(320)
        self.diameter_distribution_plot.legend.hide()
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        for title, plot, button in (
                ("Particle Mass Analysis", self.regression_plot, action_button(
                    "Calculate Mass and Regression", self.calculate_mass_and_regression, main=True, height=36,
                    icon=icons.CALCULATE)),
                ("Particle Size Distribution", self.diameter_distribution_plot, action_button(
                    "Calculate Transport Rate", self.calculate_transport_rate, main=True, height=36,
                    icon=icons.CALCULATE))):
            panel = QWidget()
            column = QVBoxLayout(panel)
            column.setContentsMargins(4, 0, 4, 0)
            column.setSpacing(8)
            column.addWidget(panel_header(title))
            column.addWidget(plot)
            column.addLayout(row_of(button))
            splitter.addWidget(panel)
        layout.addWidget(splitter)
        layout.addWidget(self.tiles)
        UnitFollower(self, self._draw_again)

    def _runs(self):
        return [*self.samples.values(), *self.ionic.standards.values()]

    def _new_isotope(self, before):
        if before.element != self.isotope.element:
            for run in self.samples.values():
                run.density = None

    def _size_of(self, run):
        """The size of the particles of a sample.

        Args:
            run (Run): The sample.

        Returns:
            tuple[float, float]: Their diameter in nm and their density in
            g/cm³, as the user typed them, or else 100 nm and the density of
            the element.
        """
        density = (self.selected_element or {}).get("density") or 0
        return (self.DIAMETER if run.diameter is None else run.diameter,
                density if run.density is None else run.density)

    def use_isotope(self, element):
        """Read an isotope from all samples and standards.

        What was calculated with another one is taken away, so that the
        particles of one element never meet the standards of another.

        Args:
            element (dict): See :meth:`ParticleMethod.use_isotope`.
        """
        super().use_isotope(element)
        self.ionic.use_isotope(self.isotope)

    def fill_calibration_table(self):
        """Give each sample a row with the size of its particles and their average counts."""
        table = self.file_info_table
        with QSignalBlocker(table):
            table.setRowCount(len(self.samples))
            for row, run in enumerate(self.samples.values()):
                counts = [particle["total_counts"] for particle in run.particles if particle["total_counts"] > 0]
                average = f"{np.mean(counts):.2f}" if counts else "N/A"
                table.setItem(row, 0, fixed_item(run.name, run.path))
                for column, value in enumerate((*self._size_of(run), average), 1):
                    table.setItem(row, column, QTableWidgetItem(str(value)))

    def _keep_typed(self, item):
        """Keep a diameter or a density that the user typed, also after a new detection.

        Args:
            item (QTableWidgetItem): The cell.
        """
        kept = {1: "diameter", 2: "density"}.get(item.column())
        try:
            value = float(item.text())
        except ValueError:
            return
        if kept:
            path = self.file_info_table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
            setattr(self.samples[path], kept, value)
            mark_project_unsaved(self)

    def _clear_results(self):
        self._regression = None
        self._sizes = ()
        self.regression_plot.clear()
        self.diameter_distribution_plot.clear()
        self._clear_rate()

    def _clear_rate(self):
        self._rate = None
        self._show_rate(())

    def calculate_mass_and_regression(self):
        """Fit a line through the average counts of the samples and the mass of their particles.

        Samples with the same diameter and density are one point. The line also
        starts from 0 counts at 0 fg; with a single point it goes through it.
        """
        groups = {}
        for _, *texts in texts_of(self.file_info_table):
            try:
                diameter, density, counts = map(float, texts)
            except ValueError:
                continue
            if min(diameter, density, counts) > 0:
                groups.setdefault((diameter, density), []).append(counts)
        if not groups:
            QMessageBox.warning(self, "Insufficient Data", "No valid data points for regression."
                                if any(run.found for run in self.samples.values())
                                else "Please detect particles first.")
            return
        points = [{"diameter": diameter, "density": density,
                   "mass": particle_mass_from_diameter(diameter, density)["mass_fg"],
                   "mean": float(np.mean(counts)), "sd": float(np.std(counts, ddof=1)) if len(counts) > 1 else 0.0,
                   "n": len(counts)} for (diameter, density), counts in sorted(groups.items())]
        slope, intercept, r2 = _line_through(points)
        self._regression = {"points": points, "slope": slope, "intercept": intercept, "r2": r2}
        self.analysis_section.expand()
        self._draw_regression()
        self.fits_changed.emit()
        if r2 is None:
            QMessageBox.information(self, "Regression Results", f"Slope: {slope:.2e}")

    @property
    def standards(self):
        """dict[str, Run]: The ionic standards, by the path of their run."""
        return self.ionic.standards

    def show_standard(self, path):
        """Show the signal of an ionic standard, and scroll to it.

        Args:
            path (str): Path of its run.

        Returns:
            EnhancedPlotWidget: The plot.
        """
        self.calibration_section.expand()
        self.ionic.show_standard(list(self.standards).index(path))
        scroll_to(self.ionic.calibration_raw_plot)
        return self.ionic.calibration_raw_plot

    def show_line(self, of_standards):
        """Scroll to a line of the calibration.

        Args:
            of_standards (bool): The one through the ionic standards, False
                for the one through the particles.
        """
        section, plot = ((self.calibration_section, self.ionic.calibration_widget) if of_standards
                         else (self.analysis_section, self.regression_plot))
        section.expand()
        if of_standards:
            self.ionic.show_fit()
        scroll_to(plot)

    def used_sizes(self):
        """list[dict]: The points of the line through the particles, empty without one."""
        return self._regression["points"] if self._regression else []

    def effect_without(self, diameter, density):
        """What leaving a size out does to the line through the particles.

        Args:
            diameter (float): Diameter of the particles, in nm.
            density (float | None): Their density, in g/cm³.

        Returns:
            tuple[float, float, float] | None: R² with it and without it, and
            the change of the slope; None when too few would be left.
        """
        rest = [point for point in self.used_sizes()
                if (point["diameter"], point.get("density")) != (diameter, density)]
        if len(rest) < 2 or not self._regression["slope"]:
            return None
        slope, _, r2 = _line_through(rest)
        return self._regression["r2"], r2, slope / self._regression["slope"] - 1

    def is_size_left_out(self, diameter, density):
        """Whether a warning left out the samples of a size.

        Args:
            diameter (float): Diameter of the particles, in nm.
            density (float | None): Their density, in g/cm³.
        """
        return any(run.diameter == LEFT_OUT for run in self._left_out.get((diameter, density), {}))

    def leave_out_size(self, diameter, density, out):
        """Leave the samples of a size out of the line, or take them back.

        Args:
            diameter (float): Diameter of the particles, in nm.
            density (float | None): Their density, in g/cm³.
            out (bool): False to take them back.
        """
        key = diameter, density
        if out:
            runs = {run: run.diameter for run in self.samples.values()
                    if self._size_of(run)[0] == diameter and density in (None, self._size_of(run)[1])}
            self._left_out = {**self._left_out, key: runs}
            for run in runs:
                run.diameter = LEFT_OUT
        else:
            for run, before in self._left_out.pop(key, {}).items():
                run.diameter = before
        mark_project_unsaved(self)
        self.fill_calibration_table()
        self.calculate_mass_and_regression()

    def calculate_again(self):
        """Calculate the transport rate again, when there was one, after a line changed."""
        if self._rate is not None and self._regression and self.ionic.fit:
            self.calculate_transport_rate()

    def _draw_regression(self):
        """Draw the mean ± SD of each diameter, and the line through them."""
        p, plot = theme.palette, self.regression_plot
        points, slope, intercept, r2 = (self._regression[key] for key in ("points", "slope", "intercept", "r2"))
        x, y, sd = (np.array([point[key] for point in points]) for key in ("mass", "mean", "sd"))
        x, slope = shown(x, "mass"), shown(slope, "mass slope")
        right, top = float(x.max()), float((y + sd).max())
        line = np.array([0.0, right * 1.05])
        plot.clear()
        plot.plot(line, slope * line + intercept, pen=pg.mkPen(p.danger, width=2), name="Linear fit")
        if np.any(sd > 0):
            plot.addItem(pg.ErrorBarItem(x=x, y=y, top=sd, bottom=sd, beam=right * 0.015,
                                         pen=pg.mkPen(p.plot_fg, width=1.5)))
        plot.addItem(pg.ScatterPlotItem(x=x, y=y, size=11, brush=pg.mkBrush(p.accent),
                                        pen=pg.mkPen(p.plot_fg, width=1), name="Mean ± SD"))
        lines = [unit_title(f"Slope: {number_text(slope, kind='slope')} counts/fg")]
        if r2 is not None:
            lines.append(f"R²: {r2:.4f}")
        for point in points:
            spread = f" ± {units.text(point['sd'], 'counts', '.1f')}" if point["n"] > 1 else ""
            lines.append(unit_title(f"{shown(point['diameter'], 'diameter'):g} nm (n={point['n']}): "
                               f"{units.text(point['mean'], 'counts', '.1f')}{spread}"))
        _add_box(plot, lines, 11, right * 0.02, top * 1.08)
        plot.setXRange(-right * 0.05, right * 1.08, padding=0)
        plot.setYRange(-top * 0.05, top * 1.12, padding=0)
        plot.setLabel("left", "Average Counts")
        plot.setLabel("bottom", "Particle Mass", units=units.unit("mass"))
        plot.wear_look()

    def calculate_transport_rate(self):
        """Divide the slope of the ionic standards by that of the particles.

        The slope of the standards is always per ppb, whatever unit their
        concentrations were typed in.
        """
        fit = self.ionic.fit
        if not self._regression or not fit:
            QMessageBox.warning(self, "Error", "Please perform both particle and ionic calibrations first.")
            return
        slope = self._regression["slope"]
        if not min(slope, fit["slope"]) > 0:
            QMessageBox.warning(self, "Error", "A slope is not higher than 0. "
                                "Check the diameters of the particles and the concentrations of the standards.")
            return
        self._rate = fit["slope"] / FG_PER_UL / slope
        self._show_rate((slope, fit["slope"], fit["r_squared"]))
        self.calibration_completed.emit("Mass Method", self._rate)
        self._sizes = self._measure_sizes(slope)
        self._draw_sizes()

    def _show_rate(self, source):
        """Show the transport rate and what it is from.

        Args:
            source (tuple[float, float, float] | tuple[()]): Slope of the
                particles in counts per fg, slope of the standards in counts/s
                per ppb and its R²; empty to show nothing.
        """
        self._source = source
        self.refresh_efficiency()

    def refresh_efficiency(self):
        """Show the transport rate again, such as after the sample flow rate changed."""
        if self._rate is None or not self._source:
            self.tiles.show_results([])
            return
        efficiency = self._efficiency(self._rate)
        particles, standards, r2 = self._source
        self.tiles.show_results([
            ("Transport rate", number_text(self._rate), "µL/s"),
            *([("Efficiency", f"{efficiency:.1f}", "%")] if efficiency is not None else ()),
            ("Slope of the particles", number_text(shown(particles, "mass slope"), kind="slope"), unit_title("counts/fg")),
            ("Slope of the standards", number_text(shown(standards, "slope"), kind="slope"), unit_title("counts/s per ppb")),
            ("R² of the standards", f"{r2:.4f}", "")])

    def _rate_row(self):
        """list[str]: The transport rate in the texts of the table that version 1.15 has for it."""
        efficiency = self._efficiency(self._rate)
        particles, standards, r2 = self._source
        return [f"{particles:.2e} counts/fg", f"{standards:.2e} counts/s per ppb",
                f"{self._rate:.4f}" + (f" · efficiency {efficiency:.1f} %" if efficiency is not None else ""),
                f"{r2:.4f}"]

    def _measure_sizes(self, slope):
        """The diameters of the detected particles.

        Args:
            slope (float): Counts per fg.

        Returns:
            list[tuple]: Folder or file, nominal diameter and measured
            diameters in nm, of each sample with particles.
        """
        sizes = []
        for run in self.samples.values():
            counts = np.array([particle["total_counts"] for particle in run.particles], dtype=float)
            counts = counts[counts > 0]
            diameter, density = self._size_of(run)
            if density <= 0:
                density = self.selected_element.get("density") or 0
            if density <= 0 or not len(counts):
                _itk_log.warning("No diameters for %s: %s", run.name,
                                 "its density is not known" if density <= 0 else "it has no particles")
                continue
            volumes = counts / slope * 1e-15 / density
            sizes.append((Path(run.path).name, diameter, 2 * (3 * volumes / (4 * np.pi)) ** (1 / 3) * 1e7))
        return sizes

    def _draw_sizes(self):
        """Draw a histogram of the diameters of each sample.

        A box tells their mean and median, and for diameters that were measured
        in several samples the mean ± SD of the means.
        """
        plot = self.diameter_distribution_plot
        plot.clear()
        plot.setTitle(None if self._sizes else "No particle data available")
        if not self._sizes:
            return
        highest, lines, means = 0, [], {}
        sizes = [(label, shown(nominal, "diameter"), shown(diameters, "diameter"))
                 for label, nominal, diameters in self._sizes]
        unit = units.unit("diameter")
        usual = ".1f" if unit == "nm" else ".4f"

        def written(diameter):
            """A diameter with the decimals of the Settings."""
            return units.text(diameter, "diameter", usual)

        for number, (label, nominal, diameters) in enumerate(sizes):
            counts, edges = np.histogram(diameters, bins=30)
            middles = (edges[:-1] + edges[1:]) / 2
            highest = max(highest, int(counts.max()))
            plot.addItem(pg.BarGraphItem(
                x=middles, height=counts, width=(middles[1] - middles[0]) * 0.8,
                brush=pg.mkBrush(*COLORS[number % len(COLORS)]), pen=pg.mkPen(None)))
            mean = float(np.mean(diameters))
            red, green, blue, _ = COLORS[number % len(COLORS)]
            lines.append(f"<span style='color: rgb({red},{green},{blue})'>■</span> <b>{label}</b>: "
                         f"{written(mean)} {unit} (median {written(np.median(diameters))}, n={len(diameters)})")
            if nominal > 0:
                means.setdefault(nominal, []).append(mean)
        same = [f"<b>{nominal:g} {unit}</b> ({len(found)} files): {written(np.mean(found))}"
                f" ± {written(np.std(found, ddof=1))} {unit}"
                for nominal, found in sorted(means.items()) if len(found) > 1]
        smallest = min(diameters.min() for *_, diameters in sizes)
        largest = max(diameters.max() for *_, diameters in sizes)
        beside = (largest - smallest) * 0.1 or shown(1.0, "diameter")
        _add_box(plot, [*lines, *(["", *same] if same else [])], 10, smallest - beside * 0.9, highest * 1.25)
        plot.setXRange(smallest - beside, largest + beside, padding=0)
        plot.setYRange(0, highest * 1.3, padding=0)
        plot.setLabel("left", "Particles")
        plot.setLabel("bottom", "Diameter", units=unit)
        plot.wear_look()

    def attach_project_store(self, project_path, index, ionic_index=None):
        """Read the signals of the samples and the standards from a project from now on.

        Args:
            project_path (str | None): The project.
            index (dict): Where the signal of each sample is in it, by path.
            ionic_index (dict | None): The same for the standards.
        """
        super().attach_project_store(project_path, index)
        self.ionic.attach(project_path, ionic_index or {})

    def export_memory_arrays(self):
        """The signals of the samples and of the standards, to store them in a project.

        Returns:
            tuple[dict, dict]: Both as :func:`calibration_methods.te_runs.arrays_of` gives them.
        """
        return super().export_memory_arrays(), arrays_of(self.ionic.standards.values(), self.isotope)

    def _more_state(self):
        return {
            "particle_folder_paths": list(self.samples),
            "default_diameter": self.DIAMETER,
            "default_density": (self.selected_element or {}).get("density") or 0,
            "folder_diameters": {run.path: run.diameter for run in self.samples.values()
                                 if run.diameter is not None},
            "folder_densities": {run.path: run.density for run in self.samples.values()
                                 if run.density is not None},
            "regression": self._regression,
            "particle_slope": self._regression["slope"] if self._regression else None,
            "transport_rows": [self._rate_row()] if self._rate is not None and self._source else [],
            **self.ionic.state(),
        }

    def _restore_runs(self, state, project_path, index, ionic_index=None):
        """Fill the lists of samples and standards from a project, without their signals.

        Returns:
            dict[str, str]: See :meth:`ParticleMethod._restore_runs`.
        """
        self.ionic.restore(state, project_path, ionic_index or {})
        names = super()._restore_runs(state, project_path, index)
        for path, run in self.samples.items():
            run.diameter = (state.get("folder_diameters") or {}).get(path)
            run.density = (state.get("folder_densities") or {}).get(path)
        return names

    def _restore_results(self, state, names):
        """Calculate the fit through the standards again, and put back the other results."""
        if state.get("ionic_calibrated") and all(run.signal is not None for run in self.ionic.standards.values()):
            self.ionic.calculate_calibration()
        if state.get("regression"):
            self._regression = state["regression"]
            self._draw_regression()
        for texts in state.get("transport_rows") or ():
            particles, standards, self._rate, r2 = (float(text.split()[0]) for text in texts)
            self._show_rate((particles, standards, r2))


def _line_through(points):
    """Fit a line through the particles and through 0 counts at 0 fg.

    Args:
        points (list[dict]): The ``mass`` in fg and the ``mean`` counts of each size.

    Returns:
        tuple[float, float, float | None]: Slope in counts per fg, intercept
        and R². A single point has no R², its line starts at 0.
    """
    if len(points) == 1:
        return points[0]["mean"] / points[0]["mass"], 0.0, None
    line = stats.linregress([0.0, *(point["mass"] for point in points)], [0.0, *(point["mean"] for point in points)])
    return line.slope, line.intercept, line.rvalue ** 2


def _add_box(plot, lines, size, x, y):
    """Write lines of text in a plot, in a box.

    Args:
        plot (StyledPlotWidget): The plot.
        lines (list[str]): The lines, as HTML.
        size (int): Size of the letters, in points.
        x (float): Left edge of the box.
        y (float): Its upper edge.
    """
    p = theme.palette
    box = pg.TextItem(anchor=(0, 0), html=(
        f"<div style='background:{p.bg_secondary}; color:{p.text_primary}; border:1px solid {p.border};"
        f" padding:6px 9px; font-size:{size}pt;'>{'<br>'.join(lines)}</div>"))
    box.setPos(x, y)
    plot.addItem(box)
