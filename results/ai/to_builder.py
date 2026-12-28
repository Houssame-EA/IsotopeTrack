"""Figures of the AI assistant on the pages of the Figure Builder."""
from __future__ import annotations

import logging

from PySide6.QtCore import QPoint, QPointF
from PySide6.QtWidgets import QMenu

from results.canvas.style import DS

_itk_log = logging.getLogger("IsotopeTrack.results.ai.to_builder")

KIND = 'figure_builder'
"""The kind of node of the Figure Builder."""


def builders_of(node):
    """The Figure Builders on the canvas of a node, from left to right.

    Args:
        node (AIAssistantNode): The node.

    Returns:
        list[FigureBuilderNode]: Empty when the node is not on a canvas.
    """
    nodes = node.scene_ref.workflow_nodes if node.scene_ref is not None else []
    return sorted((other for other in nodes if other.node_type == KIND),
                  key=lambda other: (other.position.x(), other.position.y()))


def choices(there):
    """The names in the menu: each Figure Builder with how full it is, and a new one."""
    counts = [len(builder.config.get('panels') or []) for builder in there]
    return [*(f"Add to Figure Builder {number}   ·   {count} panel{'' if count == 1 else 's'}"
              for number, count in enumerate(counts, 1)), "New Figure Builder"]


def add_to_builder(scene, builder, panels):
    """Add a figure to the page of a Figure Builder, and show its window.

    Args:
        scene (CanvasScene): The canvas.
        builder (FigureBuilderNode): The Figure Builder.
        panels (list[dict]): From :meth:`results.ai.widgets.FigureBubble.panels`.
    """
    scene.node_items[builder].configure_node()
    builder._figure_dialog.add_images(panels)


def new_builder(node, panels):
    """Put a new Figure Builder with a figure under a node, and show its window.

    It gets the data of the node too, so that more panels can be drawn beside the figure. The page is as large as
    the figure, so that its texts keep their size.

    Args:
        node (AIAssistantNode): The node.
        panels (list[dict]): From :meth:`results.ai.widgets.FigureBubble.panels`.

    Returns:
        FigureBuilderNode: The new one.
    """
    from results.canvas import rules
    from results.canvas.kinds import NODE_KINDS
    from results.figure_builder.core.spec import make_panel, normalise_spec
    scene = node.scene_ref
    builder = NODE_KINDS[KIND](scene.parent_window)
    builder.config['panels'] = [make_panel(**{'rect': [0.0, 0.0, 1.0, 1.0], **panel}) for panel in panels]
    figure, stored = builder.config['figure'], panels[0].get('drawn') or panels[0]['image']
    figure['width'], figure['height'] = stored['size']
    figure['title'] = stored.get('heading') or ''
    builder.config = normalise_spec(builder.config)
    _, item = scene.add_node(builder, _free_place(scene, node))
    for link in [link for link in scene.workflow_links if link.sink_node is node]:
        if rules.problem_of(scene.workflow_links, link.source_node, builder) is None:
            scene.add_link(link.source_node, link.source_channel, builder, 'input')
    item.configure_node()
    return builder


def _free_place(scene, node):
    """The nearest free place under a node."""
    x, y = node.position.x(), node.position.y()
    boxes = scene.node_boxes()
    while True:
        y += DS.NODE_H + 40
        if not any(left < x + DS.NODE_W and x < right and top < y + DS.NODE_H and y < bottom
                   for left, top, right, bottom in boxes):
            return QPointF(x, y)


class SendsFigures:
    """The methods of :class:`results.ai.dialog.AIChatDialog` behind the button "Figure Builder" of a figure."""

    def send_figure(self, bubble, button):
        """Put a figure on a page of the Figure Builder; asks which one when there are some.

        Args:
            bubble (FigureBubble): The figure.
            button (QPushButton): What was clicked.

        Returns:
            bool: Whether it was sent.
        """
        node = self.node
        if node is None or getattr(node, 'scene_ref', None) is None:
            self._tell("Open the assistant from the Results Canvas to use the Figure Builder")
            return False
        there, chosen = builders_of(node), None
        if there:
            place = self._ask_builder(there, button)
            if place is None:
                return False
            chosen = there[place] if place < len(there) else None
        panels = bubble.panels()
        if not panels:
            self._tell("The figure could not be drawn")
            return False
        try:
            if chosen is None:
                new_builder(node, panels)
            else:
                add_to_builder(node.scene_ref, chosen, panels)
        except Exception:
            _itk_log.exception("The figure could not be sent to the Figure Builder")
            self._tell("The figure could not be sent")
            return False
        return True

    def _ask_builder(self, there, button):
        """Ask which Figure Builder gets a figure.

        Args:
            there (list[FigureBuilderNode]): Those on the canvas.
            button (QPushButton): The menu opens under it.

        Returns:
            int | None: Which one; their number for a new one, and None when the user chose nothing.
        """
        menu = QMenu(self)
        for place, name in enumerate(choices(there)):
            if place == len(there):
                menu.addSeparator()
            menu.addAction(name).setData(place)
        picked = menu.exec(button.mapToGlobal(QPoint(0, button.height())))
        menu.deleteLater()
        return None if picked is None else picked.data()
