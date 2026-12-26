"""What every node of the results canvas has: a name, a place and its channels."""

import copy

from PySide6.QtCore import QObject, QPointF, Signal


def deep_copy_config(config):
    """The settings of a node as a copy that shares nothing with them.

    Dictionaries in the settings, such as the colours, would otherwise belong
    to all figures and to the settings that a new node starts with.

    Args:
        config (dict | None): The settings.
    """
    return copy.deepcopy(dict(config)) if config else {}


class WorkflowNode(QObject):
    """A node of the results canvas, without what is drawn of it.

    Args:
        title (str): Name of the node in messages and in the Insights.
        node_type (str): The kind of node, as it stands in a project file.
        has_input (bool): Whether a link can end at the node.
        has_output (bool): Whether a link can begin at the node.
    """

    position_changed = Signal(object)
    configuration_changed = Signal()

    suppress_stale_warning = False
    """Whether this node changes without the question about the figures it feeds."""

    supports_multi_input = False
    """Whether several links can end at this node. Most nodes keep the data of one."""

    def __init__(self, title="", node_type="", has_input=False, has_output=False):
        super().__init__()
        self.title = title
        self.node_type = node_type
        self.position = QPointF(0, 0)
        self._has_input = has_input
        self._has_output = has_output
        self.input_channels = ["input"] if has_input else []
        self.output_channels = ["output"] if has_output else []

    def set_position(self, position):
        """Move the node, and say so when the place is another one."""
        if self.position != position:
            self.position = position
            self.position_changed.emit(position)

    def configure(self, parent_window):
        """Let the user change the node; a node without settings does nothing."""
