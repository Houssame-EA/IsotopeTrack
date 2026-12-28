"""The window of the Single/Multiple figure."""

import numpy as np
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from results.figures.base.color_bars import add_color_bar, color_scale
from results.figures.base.names import combination_name, get_display_name, short_number
from results.figures.base.palette import color_at
from results.figures.base.pies import Pie, PieWindow, Slice
from results.figures.base.tables import CellTable, TableWindow
from results.figures.single_multiple import data
from results.figures.single_multiple.settings import SingleMultipleSettings
from tools.theme import theme
from utils.unit import kind_of
from widget.results_table_view import ResultsTableView

TOGGLES = (("show_percentages", "Show Percentages"), ("explode_slices", "Explode Slices"),
           ("show_values", "Values on Cells"), ("donut", "Donut Mode"), ("shadow", "Shadow"),
           ("legend_show", "Show Legend"))

ONLY_HEATMAPS = {"show_values"}
"""The toggles that count for the heatmaps; the others are for the pies."""


class SingleMultipleWindow(PieWindow, TableWindow):
    """Pies or heatmaps with the particles of one and of several isotopes, and a table with the numbers."""

    TITLE = "Single vs Multiple Element Analysis"
    MIN_SIZE = (1400, 900)
    EXPORT_NAME = "single_multiple_analysis"

    def _build_canvas(self):
        frame = super()._build_canvas()
        self.table = ResultsTableView()
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.set_row_brush(_summary_brush)
        self.table.setSortingEnabled(False)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table)
        row = QHBoxLayout()
        row.addStretch()
        export = QPushButton("Export statistics table")
        export.clicked.connect(self._save_table)
        row.addWidget(export)
        layout.addLayout(row)
        tabs = QTabWidget()
        tabs.addTab(frame, "Visualization")
        tabs.addTab(page, "Statistics Table")
        return tabs

    def _settings_window(self, scope):
        return SingleMultipleSettings(self.node.config, self.node.input_data, self, scope)

    def _fill_menu(self, menu, place):
        heatmaps = self._value("visualization_type") == data.HEATMAPS
        unavailable = {key: (label, f"Only for the {'pie charts' if heatmaps else 'heatmaps'}")
                       for key, label in TOGGLES if (key in ONLY_HEATMAPS) != heatmaps}
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES, unavailable)
        self._add_label_modes(menu)

    # ── The drawing ────────────────────────────────────────────────────

    def _draw(self, config):
        found = self.node.extract_plot_data()
        if not found:
            self.table.set_table([], [])
            return False
        factors = data.per_ml_factors(self.node.input_data, config, found)
        self._show_numbers(found, factors)
        if self._value("visualization_type") == data.HEATMAPS:
            return self._draw_heatmaps(found, factors, config)
        self._draw_pies(*self._pies_of(found, factors, config))
        return True

    def _pies_of(self, found, factors, config):
        """The pies of the figure, how many stand next to each other, and how many belong together."""
        mode, several = self._value("display_mode"), self._is_multi()
        if several and mode == data.COMBINED:
            found, factors, several = {None: data.together(found, config)}, factors, False
            names = {None: "Combined"}
        else:
            names = {name: get_display_name(name, config) if several else "" for name in found}
        single, multiple = (self._colors(found, kind, config) for kind in ("single", "multiple"))
        pies = []
        for name, analysis in found.items():
            for kind, colors in (("single", single), ("multiple", multiple)):
                mine = getattr(analysis, kind)
                share = sum(analysis.share(amounts) for amounts in mine.values())
                title = f"{names[name]} – {kind.title()}" if names[name] else f"{kind.title()} Element Particles"
                pies.append(Pie(f"{name}_{kind}" if several else f"combined_{kind}" if name is None else kind,
                                f"{title} ({share:.0f}%)", self._slices(mine, analysis, factors[name], colors, config)))
        if several and mode == data.SIDE_BY_SIDE:
            return pies[::2] + pies[1::2], len(found), 1
        return pies, None, 2

    def _colors(self, found, kind, config):
        """The colour of each combination, the same for all samples; those of one isotope come first."""
        amounts = {}
        for analysis in found.values():
            for combination, mine in getattr(analysis, kind).items():
                amounts[combination] = amounts.get(combination, 0) + mine.of(analysis.basis)
        first = len({one for analysis in found.values() for one in analysis.single}) if kind == "multiple" else 0
        chosen = config.get(f"{kind}_pie_colors") or {}
        return {combination: chosen.get(combination) or color_at(first + place) for place, combination in enumerate(
            sorted(amounts, key=lambda combination: -amounts[combination]))}

    def _slices(self, combinations, analysis, factor, colors, config):
        """The slices of a pie with their numbers."""
        per_ml, whole = data.in_ml(self.node.input_data, config), sum(
            amounts.of(analysis.basis) for amounts in combinations.values())
        slices = []
        for combination, amounts in combinations.items():
            value = amounts.of(analysis.basis)
            bases = data.BASES if self._value("show_all_quantities") else (analysis.basis,)
            numbers = [f"{_number(amounts.of(basis) * factor, basis, per_ml)} {data.unit_of(basis, per_ml)}"
                       for basis in bases]
            if self._value("show_percentages") and whole:
                numbers.insert(0, f"{value / whole * 100:.1f}%")
            slices.append(Slice(combination, combination_name(combination, config), value, numbers,
                                colors[combination], 0.05 if self._value("explode_slices") else 0.0))
        return slices

    def _draw_heatmaps(self, found, factors, config):
        """Draw how much of each combination every sample has."""
        if not self._is_multi():
            self._show_message("Heatmaps require multiple samples")
            return True
        basis, per_ml = data.basis_of(found), data.in_ml(self.node.input_data, config)
        for place, several in enumerate((False, True)):
            axes = self.figure.add_subplot(1, 2, place + 1)
            title = f"{'Multiple' if several else 'Single'} Element Distribution"
            rows, amounts, shares = data.heatmap(found, factors, several)
            if not rows:
                axes.text(0.5, 0.5, f"{title}\nNo combination reaches the threshold", ha="center", va="center",
                          transform=axes.transAxes, color="gray")
                axes.axis("off")
                continue
            shown = np.where(amounts > 0, amounts, np.nan)
            table = CellTable(axes, shown, {row: combination_name(row, config) for row in rows},
                              [get_display_name(name, config) for name in found], config,
                              color_scale(shown, log=self._value("use_log_scale")), self._value("colormap"))
            table.write_title(title)
            if self._value("show_values"):
                table.write_numbers({
                    (row, column): self._cell_text(_number(amounts[row, column], basis, per_ml), shares[row, column])
                    for row, column in zip(*np.nonzero(~np.isnan(shown)))})
            add_color_bar(self.figure, table.image, f"{data.NAMES[basis]} ({data.unit_of(basis, per_ml)})", config, axes)
            self._tables.append(table)
        return True

    def _cell_text(self, amount, share):
        """What stands in a cell of the heatmaps: the amount, its share in the sample, or both."""
        share, what = f"{share:.1f}%", self._value("cell_value_display")
        return share if what == "Percentage" else f"{amount}\n{share}" if what == "Both" else amount

    # ── The numbers ────────────────────────────────────────────────────

    def _show_numbers(self, found, factors):
        """Show the sums above the figure, and all numbers in the table."""
        basis, per_ml = data.basis_of(found), data.in_ml(self.node.input_data, self.node.config)
        groups = ([analysis.total for analysis in found.values()],
                  [amounts for analysis in found.values() for amounts in analysis.single.values()],
                  [amounts for analysis in found.values() for amounts in analysis.multiple.values()])
        total, single, multiple = (
            data.number_text(sum(amounts.of(basis) for amounts in group) * factors[None], basis) for group in groups)
        self.info.setText(f"Total: {total} {data.unit_of(basis, per_ml)}  |  Single: {single}  |  Multiple: {multiple}")
        numbers = data.statistics_table(found, factors, per_ml, self._is_multi())
        self.table.set_table(list(numbers.columns), numbers.astype(str).values.tolist())
        self.table.resizeColumnsToContents()

    def _save_table(self):
        """Save the table with the numbers in a CSV file."""
        found = self.node.extract_plot_data()
        if not found:
            QMessageBox.warning(self, "Warning", "No data available")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Table", "statistics.csv", "CSV (*.csv);;All (*)")
        if not path:
            return
        config, input_data = self.node.config, self.node.input_data
        try:
            data.statistics_table(found, data.per_ml_factors(input_data, config, found),
                                  data.in_ml(input_data, config), self._is_multi()).to_csv(path, index=False)
        except OSError as error:
            QMessageBox.critical(self, "Error", str(error))
        else:
            QMessageBox.information(self, "Success", f"Saved to:\n{path}")


def _number(value, basis, per_ml):
    """An amount as it stands in the figure."""
    if basis == data.NUMBER and not per_ml:
        return f"{value:,.0f}"
    return short_number(value, "counts" if basis == data.NUMBER else kind_of(basis))


def _summary_brush(row):
    """The background of the rows with sums."""
    return QBrush(QColor(theme.palette.accent_soft)) if row and "SUMMARY" in row[:2] else None
