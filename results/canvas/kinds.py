"""The kinds of nodes that can be on the canvas, by their name in a project file."""

from results.ai.node import AIAssistantNode
from results.canvas.batch import BatchSampleSelectorNode
from results.canvas.classifier_item import ParticleClassifierNodeItem
from results.canvas.figure_items import (
    AIAssistantNodeItem,
    ClusteringPlotNodeItem,
    FigureNodeItem,
)
from results.canvas.filter_item import ParticleFilterNodeItem
from results.canvas.selector_items import (
    BatchSampleSelectorNodeItem,
    MultipleSampleSelectorNodeItem,
    SampleSelectorNodeItem,
)
from results.canvas.selectors import (
    MultipleSampleSelectorNode,
    SampleSelectorNode,
    TempPassThroughNode,
)
from results.figures.catalog import FIGURES
from tools.particle_classifier_node import ParticleClassifierNode
from tools.particle_filter import ParticleFilterNode

NODE_KINDS = {
    "sample_selector": SampleSelectorNode,
    "multiple_sample_selector": MultipleSampleSelectorNode,
    "batch_sample_selector": BatchSampleSelectorNode,
    "particle_filter": ParticleFilterNode,
    "temp_pass_through": TempPassThroughNode,
    "particle_classifier": ParticleClassifierNode,
    "ai_assistant": AIAssistantNode,
    **{kind: figure.node for kind, figure in FIGURES.items()},
}
"""What makes a node of each kind, from the main window."""

NODE_ITEMS = {
    "sample_selector": SampleSelectorNodeItem,
    "multiple_sample_selector": MultipleSampleSelectorNodeItem,
    "batch_sample_selector": BatchSampleSelectorNodeItem,
    "particle_filter": ParticleFilterNodeItem,
    "particle_classifier": ParticleClassifierNodeItem,
    "ai_assistant": AIAssistantNodeItem,
    **{kind: FigureNodeItem for kind in FIGURES},
    "clustering_plot": ClusteringPlotNodeItem,
}
"""What is drawn of a node of each kind; the Temp Node is drawn as a plain ``NodeItem``."""
