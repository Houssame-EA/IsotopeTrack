"""Drawing a link on the results canvas with the mouse."""

from PySide6.QtCore import QPointF, QRectF, Qt
from shiboken6 import isValid

from results.canvas.links import AnchorPoint, LinkItem
from results.canvas.style import DS

SNAP = 70
"""How near to a port the mouse has to be for the link to jump to it."""

NOWHERE = QPointF(-1e9, -1e9)


class LinkDrag:
    """A link that the user draws from the output of a node to the input of another one.

    Args:
        scene (CanvasScene): The canvas.
    """

    def __init__(self, scene):
        self._scene = scene
        self._start = self._link = self._target = self._near = None
        self._possible = []

    @property
    def active(self):
        """bool: Whether a link is being drawn."""
        return self._start is not None

    def show_near(self, place):
        """Make the port that is closest to the mouse larger, and the one that it left smaller again.

        Args:
            place (QPointF): Where the mouse is.
        """
        reach = DS.PORT_NEAR_R
        around = QRectF(place.x() - reach, place.y() - reach, 2 * reach, 2 * reach)
        ports = [item for item in self._scene.items(around) if isinstance(item, AnchorPoint) and item.parentItem()]
        nearest = _nearest(ports, place, reach)
        if nearest is self._near:
            return
        if self._near is not None and isValid(self._near):
            self._near.set_near(False)
        if nearest is not None:
            nearest.set_near(True)
        self._near = nearest

    def start(self, port, place):
        """Begin a link, and show the ports where it can end.

        Args:
            port (AnchorPoint): The output where it begins.
            place (QPointF): Where the mouse is.
        """
        self.show_near(NOWHERE)
        self._start = port
        self._link = LinkItem()
        self._link.set_source_anchor(port)
        self._link.setZValue(100)
        end = AnchorPoint(None, "temp", is_input=True)
        end.setPos(place)
        self._scene.addItem(end)
        self._link.set_sink_anchor(end)
        self._scene.addItem(self._link)
        self._possible = [item for item in self._scene.items()
                          if isinstance(item, AnchorPoint) and item.is_input
                          and item.parentItem() not in (None, port.parentItem())]
        for item in self._possible:
            item.set_drag_target("candidate")

    def move(self, place):
        """Let the end of the link follow the mouse, or jump to a port near it."""
        nearest = _nearest(self._possible, place, SNAP)
        if nearest is not self._target:
            for item, look in ((self._target, "candidate"), (nearest, "snap")):
                if item is not None:
                    item.set_drag_target(look)
            self._target = nearest
        self._link.sink_anchor.setPos(place if nearest is None else nearest.scenePos())

    def finish(self, place):
        """Take the drawn link away, and link the nodes when it ends at a port.

        Args:
            place (QPointF): Where the mouse is.
        """
        start = self._start
        target = self._target or _nearest(self._possible, place, SNAP) or next(
            (item for item in self._scene.items(place, Qt.ItemSelectionMode.IntersectsItemShape,
                                                Qt.SortOrder.DescendingOrder)
             if item in self._possible), None)
        for item in self._possible:
            if isValid(item):
                item.set_drag_target("none")
        end = self._link.sink_anchor
        self._link.let_go()
        self._scene.removeItem(end)
        self._scene.removeItem(self._link)
        self._start = self._link = self._target = None
        self._possible = []
        if target is not None:
            self._scene.add_link(start.parentItem().workflow_node, start.channel_name,
                                 target.parentItem().workflow_node, target.channel_name)


def _nearest(ports, place, reach):
    """The port that is closest to a place, or None when all are too far."""
    def distance(port):
        way = port.scenePos() - place
        return (way.x() ** 2 + way.y() ** 2) ** 0.5

    near = [port for port in ports if isValid(port) and distance(port) < reach]
    return min(near, key=distance, default=None)
