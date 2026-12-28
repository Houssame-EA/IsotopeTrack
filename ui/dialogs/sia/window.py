"""The window of the single-ion distribution that is loaded."""
from __future__ import annotations

import csv
import logging

import numpy as np
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
)

from loading import sia_stats
from ui.dialogs.sia.plots import (
    SiaPlot,
    draw_distribution,
    draw_quantiles,
    draw_sigmas,
    of_mass,
    overall,
)
from widget.page_window import PageWindow, button, label, make_card

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.sia.window")

DISTRIBUTION, SIGMAS, QUANTILES = "Distribution", "σ of each mass", "Q-Q plot"


class SiaWindow(PageWindow):
    """Shows the distribution, σ of each mass and a Q-Q plot, and which σ the app uses.

    Attributes:
        mass_selector (QComboBox): All masses together or one of them.
        view (QComboBox): Which plot is shown.
        outlier_checkbox (QCheckBox): Whether σ is the mean without the outliers.
    """

    def __init__(self, manager, parent=None):
        """Build the window for the SIA that is loaded.

        Args:
            manager (SingleIonDistributionManager): It has the SIA.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__("Single-Ion Distribution", parent=parent)
        self._manager, self._about = manager, label("", "pageAbout")
        self.page.addWidget(self._about)
        self.resize(1080, 760)
        self.setMinimumSize(780, 520)
        self._numbers = {}
        row = QHBoxLayout()
        row.setSpacing(10)
        for key, text in (("used", "σ in use"), ("sigma", "σ of the SIA"), ("area", "Average single-ion area"),
                          ("masses", "Masses with an own σ"), ("outliers", "Outliers")):
            card, inside = make_card()
            inside.setSpacing(1)
            number = label("", "siaNumber")
            inside.addWidget(label(text, "cardNote"))
            inside.addWidget(number)
            self._numbers[key] = number
            row.addWidget(card, 1)
        self.page.addLayout(row)
        self._build_plot(self.add_card(stretch=1))
        self.assign_button = button("Use σ of each mass", lambda: manager._assign_per_mass_sigma(),
                                    tip="Give each isotope the σ of the closest mass, for all samples")
        self.add_buttons(
            [button("History…", lambda: manager.show_history_dialog(self), tip="σ of the earlier sessions"),
             button("Export plot…", self._export_plot), self._table_button()],
            [self.assign_button, button("Close", self.accept, "primaryBtn")])
        self.refresh()

    def _table_button(self):
        self.export_button = button("Export σ…", self._export_table, tip="Save σ of each mass as a CSV file")
        return self.export_button

    def _build_plot(self, card):
        """The plot, and what is shown in it."""
        self.view, self.mass_selector = QComboBox(), QComboBox()
        self.view.setMinimumWidth(150)
        self.mass_selector.setMinimumWidth(190)
        self.mass_selector.setMaxVisibleItems(25)
        self.outlier_checkbox = QCheckBox("Leave out outliers")
        self.outlier_checkbox.setToolTip(
            "Use the mean σ of all masses without the outliers for the analysis.\n"
            f"An outlier has a modified z-score above {sia_stats.ROBUST_Z_LIMIT}.")
        self.compare_button = button("Compare with another SIA…", self._manager.upload_overlay_distribution, "linkBtn")
        self.no_compare_button = button("", self._manager.clear_overlay, "linkBtn")
        row = QHBoxLayout()
        row.setSpacing(8)
        for widget in (self.view, self.mass_selector, self.outlier_checkbox):
            row.addWidget(widget)
        row.addStretch(1)
        row.addWidget(self.compare_button)
        row.addWidget(self.no_compare_button)
        self.plot = SiaPlot()
        self.plot.setMinimumHeight(260)
        card.addLayout(row)
        card.addWidget(self.plot, 1)
        self.view.currentIndexChanged.connect(self._draw)
        self.mass_selector.currentIndexChanged.connect(self._draw)
        self.outlier_checkbox.toggled.connect(self._leave_out)

    def apply_theme(self, *_):
        """Use the colours of the current theme, also in the plot."""
        super().apply_theme()
        self.setStyleSheet(self.styleSheet() + """
            QDialog#pageWindow QLabel#siaNumber { font-size: 19px; font-weight: 600; }""")
        if hasattr(self, "assign_button"):
            self._draw()

    # ── What it shows ──────────────────────────────────────────────────

    def refresh(self):
        """Show the SIA that is loaded now, and the one that it is compared with."""
        manager, info = self._manager, self._manager.single_ion_info
        masses = manager.per_mass_distributions
        date = sia_stats.parse_datetime(info.get("analysis_datetime"))
        self._about.setText(" · ".join(filter(None, (
            str(info.get("sample_name", "")), info.get("instrument_type"), date and date.strftime("%d %B %Y")))))
        views, now = [DISTRIBUTION, *([SIGMAS] if masses else []), QUANTILES], self.view.currentText()
        self.view.blockSignals(True)
        self.view.clear()
        self.view.addItems(views)
        self.view.setCurrentText(now if now in views else DISTRIBUTION)
        self.view.blockSignals(False)
        self.mass_selector.blockSignals(True)
        self.mass_selector.clear()
        self.mass_selector.addItem("All masses together", None)
        for key, found in sorted(masses.items(), key=lambda item: item[1]["mass"]):
            self.mass_selector.addItem(manager.mass_label(found["mass"]), key)
        self.mass_selector.blockSignals(False)
        self.outlier_checkbox.blockSignals(True)
        self.outlier_checkbox.setChecked(manager._exclude_outliers)
        self.outlier_checkbox.blockSignals(False)
        for widget in (self.assign_button, self.export_button, self.outlier_checkbox):
            widget.setEnabled(bool(masses))
        self.show_comparison()

    def show_comparison(self):
        """Show the other SIA, or leave it out."""
        other = self._manager._overlay_info
        self.compare_button.setVisible(other is None)
        self.no_compare_button.setVisible(other is not None)
        self.no_compare_button.setText(f"Remove {other['sample_name']}" if other else "")
        self._show_numbers()
        self._draw()

    def _show_numbers(self):
        info, masses = self._manager.single_ion_info, self._manager.per_mass_distributions
        summary = sia_stats.summarize_per_mass(masses)
        for key, text in (("used", f"{self._manager.main_window._global_sigma:.3f}"),
                          ("sigma", f"{info['calculated_sigma']:.3f}"),
                          ("area", f"{info.get('average_single_ion_area', info['mean_signal']):.1f}"),
                          ("masses", str(len(masses))), ("outliers", str(summary["n_outliers"] if summary else 0))):
            self._numbers[key].setText(text)

    def _distribution(self):
        """The distribution that the user chose, of all masses or of one."""
        key, info = self.mass_selector.currentData(), self._manager.single_ion_info
        if key is None:
            return overall(info)
        return of_mass(info, self._manager.per_mass_distributions[key], self.mass_selector.currentText())

    def _draw(self, *_):
        """Draw the plot that the user chose."""
        view, other = self.view.currentText(), self._manager._overlay_info
        self.mass_selector.setVisible(view != SIGMAS and self.mass_selector.count() > 1)
        if view == SIGMAS:
            draw_sigmas(self.plot, sia_stats.summarize_per_mass(
                self._manager.per_mass_distributions, self._manager._exclude_outliers),
                self._manager.mass_label, self._open_mass)
        elif view == QUANTILES:
            draw_quantiles(self.plot, self._distribution())
        else:
            draw_distribution(self.plot, self._distribution(), overall(other, other["sample_name"])
                              if other and self.mass_selector.currentData() is None else None)

    # ── What the user does ─────────────────────────────────────────────

    def _open_mass(self, key):
        """Show the distribution of a mass whose point was clicked."""
        self.mass_selector.setCurrentIndex(self.mass_selector.findData(key))
        self.view.setCurrentText(DISTRIBUTION)

    def _leave_out(self, on):
        """Use σ with or without the outliers."""
        self._manager.set_exclude_outliers(on)
        self._show_numbers()
        if self.view.currentText() == SIGMAS:
            self._draw()

    def _export_plot(self):
        """Save the plot as a picture."""
        path, _ = QFileDialog.getSaveFileName(self, "Export Plot", "sia_plot.svg", "SVG (*.svg);;PNG (*.png)")
        if not path:
            return
        from pyqtgraph import exporters
        try:
            exporter = (exporters.ImageExporter if path.lower().endswith(".png") else exporters.SVGExporter)(
                self.plot.getPlotItem())
            if path.lower().endswith(".png"):
                exporter.parameters()["width"] = 1600
            exporter.export(path)
        except Exception as error:
            _itk_log.exception("Could not export the SIA plot")
            QMessageBox.critical(self, "Export Error", f"The plot could not be saved:\n{error}")

    def _export_table(self):
        """Save σ of each mass as a CSV file."""
        path, _ = QFileDialog.getSaveFileName(self, "Export σ of Each Mass", "per_mass_sigma.csv", "CSV files (*.csv)")
        if path:
            try:
                self.write_table(path)
            except OSError as error:
                _itk_log.exception("Could not export σ of each mass")
                QMessageBox.critical(self, "Export Error", f"The file could not be written:\n{error}")

    def write_table(self, path):
        """Write σ of each mass to a file.

        Args:
            path (str): The CSV file.
        """
        masses = self._manager.per_mass_distributions
        summary = sia_stats.summarize_per_mass(masses)
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["mass", "isotopes", "mean_signal", "std_signal", "sigma", "sigma_se", "num_points", "outlier"])
            for key, error, outlier in zip(summary["keys"], summary["se"], summary["outliers"]):
                found = masses[key]
                writer.writerow([
                    f"{found['mass']:.4f}", self._manager.isotope_text(found["mass"]), f"{found['mean_signal']:.4f}",
                    f"{found['std_signal']:.4f}", f"{found['sigma']:.4f}", f"{error:.4f}" if np.isfinite(error) else "",
                    found["num_points"], "yes" if outlier else "no"])
