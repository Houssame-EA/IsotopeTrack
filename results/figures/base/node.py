"""The node of a figure on the results canvas."""

from results import classifier_view
from results.canvas.node import WorkflowNode, deep_copy_config
from utils.unit import units


class FigureNode(WorkflowNode):
    """The settings of a figure and the particles that reach it.

    A figure gives its ``node_type``, its ``title`` and the settings that a new
    one starts with in ``DEFAULT_CONFIG``, and has the methods that work out
    what it shows.

    Every window of a figure has settings of its own, which stand in ``config``
    while such a method runs. That works for the methods named ``extract_…``,
    ``classifier_…`` and ``panel_…``, see
    :class:`~results.canvas.figure_windows.FigureView`. A method with another
    name sees the settings of the node, which the user cannot change.
    """

    node_type = ""
    title = ""
    DEFAULT_CONFIG = {}

    ARITY = classifier_view.ARITY_PER_KEY
    """In which ways the figure can show the groups of a Particle Classifier."""

    def __init__(self, parent_window=None):
        """Make the node, still without particles.

        Args:
            parent_window (QWidget | None): The main window.
        """
        super().__init__(self.title, self.node_type, has_input=True)
        self.parent_window = parent_window
        self.position = None
        self.config = deep_copy_config(self.DEFAULT_CONFIG)
        self.input_data = None

    def process_data(self, input_data):
        """Take the particles that reach the node, in the chosen units, and draw them.

        A figure that cannot show the groups of a Particle Classifier yet gets
        the particles as they were before it.

        Args:
            input_data (dict | None): What the node before this one gives.
        """
        if not input_data:
            return
        input_data = units.convert_input(input_data)
        if classifier_view.classifier_support_is_wip(self.node_type):
            input_data = classifier_view.adopt_declassified(self, input_data)
        self.input_data = input_data
        self._particles_arrived()
        self.configuration_changed.emit()

    def _particles_arrived(self):
        """Complete the settings from the particles, before the figure is drawn."""

    def classifier_role(self):
        """How the groups of a classifier are shown, a ``classifier_view.ROLE_…``."""
        return classifier_view.effective_role(self.config, self.input_data, self.ARITY)

    def classifier_scope(self):
        """Which isotopes of a particle count for its group, a ``classifier_view.SCOPE_…``."""
        return classifier_view.effective_scope(self.config, self.input_data)
