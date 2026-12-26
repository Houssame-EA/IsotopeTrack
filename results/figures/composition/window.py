"""The window of the Composition figure."""

from results.figures.base.pies import PieWindow
from results.figures.composition import data
from results.figures.composition.settings import CompositionSettings
from utils.unit import units

TOGGLES = (("show_data_values", "Data Values"), ("show_counts", "Event Number"),
           ("show_percentages", "Percentages"), ("show_connection_lines", "Connection Lines"),
           ("donut", "Donut Mode"), ("legend_show", "Legend"), ("shadow", "Shadow"), ("label_bbox", "Label Box"))


class CompositionWindow(PieWindow):
    """A pie for every sample, with a slice for each combination of isotopes."""

    TITLE = "Element Combination Analysis"
    EXPORT_NAME = "pie_chart"

    def _settings_window(self, scope):
        return CompositionSettings(self.node.config, self.node.input_data, self, scope)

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
        kind = self._value("data_type_display")
        what = "number of particles" if kind == "Counts" else units.relabel(kind)
        self.info.setText(f"Share of each combination in all particles · {what}")
        return True
