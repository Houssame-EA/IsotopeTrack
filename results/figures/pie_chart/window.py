"""The window of the Pie Chart figure."""

from results.figures.base.pies import PieWindow
from results.figures.pie_chart import data
from results.figures.pie_chart.settings import PieChartSettings
from utils.unit import units

TOGGLES = (("show_counts", "Show Event Number"), ("show_data_values", "Data Values"),
           ("show_percentages", "Show Percentages"), ("show_connection_lines", "Connection Lines"),
           ("donut", "Donut Mode"), ("legend_show", "Legend"), ("shadow", "Shadow"), ("label_bbox", "Label Box"))


class PieChartWindow(PieWindow):
    """A pie for every sample, with a slice for each isotope."""

    TITLE = "Element Distribution Pie Charts"
    EXPORT_NAME = "pie_chart"

    def _settings_window(self, scope):
        return PieChartSettings(self.node.config, self.node.input_data, self, scope)

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_label_modes(menu)
        menu.addSeparator()
        self._add_pie_export(menu, place)

    def _draw(self, config):
        shares = self.node.extract_plot_data()
        if not shares:
            return False
        pies = data.pies(shares, self.node.input_data, config)
        self._draw_pies(pies, len(pies) if self._value("display_mode") == data.SIDE_BY_SIDE else None)
        what = ("particles that hold the isotope" if self._value("chart_type") == data.PARTICLES
                else units.relabel(self._value("data_type_display")))
        self.info.setText(f"Share of each isotope in all particles · {what}")
        return True
