"""The list of the figures that can be put on the results canvas.

The canvas makes its palette, its icons and its windows from this list, and a
project file is read with it. A new figure needs one entry here.
"""

from dataclasses import dataclass

from results.cluster.node import ClusteringPlotNode
from results.cluster.window.main import ClusteringDisplayDialog
from results.figure_builder import FigureBuilderDialog, FigureBuilderNode
from results.figures.bar_chart.node import ElementBarChartPlotNode
from results.figures.bar_chart.window import BarChartWindow
from results.figures.box_plot.node import BoxPlotNode
from results.figures.box_plot.window import BoxPlotWindow
from results.figures.composition.node import ElementCompositionPlotNode
from results.figures.composition.window import CompositionWindow
from results.figures.concentration.node import ConcentrationComparisonNode
from results.figures.concentration.window import ConcentrationWindow
from results.figures.correlation.node import CorrelationPlotNode
from results.figures.correlation.window import CorrelationWindow
from results.figures.heatmap.node import HeatmapPlotNode
from results.figures.heatmap.window import HeatmapWindow
from results.figures.histogram.node import HistogramPlotNode
from results.figures.histogram.window import HistogramWindow
from results.figures.isotope_ratio.node import IsotopicRatioPlotNode
from results.figures.isotope_ratio.window import IsotopeRatioWindow
from results.figures.matrix.node import CorrelationMatrixNode
from results.figures.matrix.window import CorrelationMatrixWindow
from results.figures.molar_ratio.node import MolarRatioPlotNode
from results.figures.molar_ratio.window import MolarRatioWindow
from results.figures.network.node import NetworkDiagramNode
from results.figures.network.window import NetworkWindow
from results.figures.pie_chart.node import PieChartPlotNode
from results.figures.pie_chart.window import PieChartWindow
from results.figures.single_multiple.node import SingleMultipleElementPlotNode
from results.figures.single_multiple.window import SingleMultipleWindow
from results.figures.ternary.node import TrianglePlotNode
from results.figures.ternary.window import TernaryWindow


@dataclass(frozen=True)
class Figure:
    """A figure of the results canvas.

    Attributes:
        node_type (str): The kind of figure, as it stands in a project file.
        node (type): Its node.
        window (type): Its window.
        name (str): Its name in the palette and in the menu of the canvas.
        short_name (str): Its name under the icon on the canvas.
        icon (str): Its icon, by the name in Font Awesome.
        colors (tuple[str, str]): The two colours of the icon.
        several (bool): Whether every double-click opens one more window, with
            settings of its own.
    """

    node_type: str
    node: type
    window: type
    name: str
    short_name: str
    icon: str
    colors: tuple
    several: bool = True


FIGURES = {figure.node_type: figure for figure in (
    Figure("histogram_plot", HistogramPlotNode, HistogramWindow,
           "Histogram", "Histogram", "fa6s.chart-column", ("#F97316", "#C2410C")),
    Figure("element_bar_chart_plot", ElementBarChartPlotNode, BarChartWindow,
           "Element Bar Chart", "Bar Chart", "fa6s.chart-bar", ("#EF4444", "#B91C1C")),
    Figure("box_plot", BoxPlotNode, BoxPlotWindow,
           "Box Plot", "Box Plot", "fa6s.chart-simple", ("#8B5CF6", "#6D28D9")),
    Figure("correlation_plot", CorrelationPlotNode, CorrelationWindow,
           "Correlation", "Correlation", "fa6s.chart-line", ("#EC4899", "#BE185D")),
    Figure("pie_chart_plot", PieChartPlotNode, PieChartWindow,
           "Pie Chart", "Pie Chart", "fa6s.chart-pie", ("#14B8A6", "#0F766E")),
    Figure("element_composition_plot", ElementCompositionPlotNode, CompositionWindow,
           "Composition", "Composition", "fa6s.circle-half-stroke", ("#06B6D4", "#0E7490")),
    Figure("heatmap_plot", HeatmapPlotNode, HeatmapWindow,
           "Heatmap", "Heatmap", "fa6s.fire", ("#F59E0B", "#B45309")),
    Figure("molar_ratio_plot", MolarRatioPlotNode, MolarRatioWindow,
           "Molar Ratio", "Molar Ratio", "fa6s.divide", ("#6366F1", "#4338CA")),
    Figure("isotopic_ratio_plot", IsotopicRatioPlotNode, IsotopeRatioWindow,
           "Isotopic Ratio", "Isotope Ratio", "fa6s.atom", ("#A855F7", "#7E22CE")),
    Figure("triangle_plot", TrianglePlotNode, TernaryWindow,
           "Ternary Plot", "Ternary", "fa6s.play", ("#22C55E", "#15803D")),
    Figure("single_multiple_element_plot", SingleMultipleElementPlotNode, SingleMultipleWindow,
           "Single / Multiple", "Single/Multi", "fa6s.layer-group", ("#3B82F6", "#1D4ED8")),
    Figure("clustering_plot", ClusteringPlotNode, ClusteringDisplayDialog,
           "Clustering", "Clustering", "fa6s.circle-nodes", ("#0EA5E9", "#0369A1")),
    Figure("correlation_matrix", CorrelationMatrixNode, CorrelationMatrixWindow,
           "Corr. Matrix", "Corr. Matrix", "fa6s.table-cells", ("#F43F5E", "#BE123C")),
    Figure("concentration_comparison", ConcentrationComparisonNode, ConcentrationWindow,
           "Concentration", "Concentration", "fa6s.arrows-left-right", ("#8B5CF6", "#6D28D9")),
    Figure("network_diagram", NetworkDiagramNode, NetworkWindow,
           "Network", "Network", "fa6s.diagram-project", ("#14B8A6", "#0F766E")),
    Figure("figure_builder", FigureBuilderNode, FigureBuilderDialog,
           "Figure Builder", "Figure Builder", "fa6s.pen-ruler", ("#2A78D6", "#4A3AA7"), several=False),
)}
"""The figures by their kind, in the order of the palette."""
