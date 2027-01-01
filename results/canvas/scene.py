"""The nodes of the results canvas and the links between them."""

import copy
import logging
from collections import deque
from contextlib import contextmanager

import qtawesome as qta
from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import QApplication, QGraphicsScene, QMenu, QMessageBox

from results.canvas import flow, layout, rules
from results.canvas.actions import log_action
from results.canvas.kinds import NODE_ITEMS, NODE_KINDS
from results.canvas.link_drag import LinkDrag
from results.canvas.links import AnchorPoint, LinkItem, WorkflowLink
from results.canvas.node_item import NodeItem
from results.canvas.notes import StickyNoteItem
from results.canvas.palette import palette_groups
from results.canvas.style import DS, keys, menu_style
from tools.particle_classifier_node import maybe_show_classifier_onboarding
from utils.unit import units
from widget.windows import release_window, stop_timers

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.scene")

BASE = QRectF(-2000, -2000, 4000, 4000)
"""The part of the canvas that can always be reached."""

MARGIN = 1500
"""How much empty canvas there is around the outermost node, in pixels."""

OWN_WINDOWS = ("_card", "_preview_popup", "_fan")
"""Small windows of a node, such as its preview, that belong to nothing else."""

DOTS_MS, DOTS_STEP = 30, 0.008
"""How often the dots on the links move, and how far, as a part of the link."""

NUMBERED = "sample_selector", "multiple_sample_selector", "clustering_plot"
"""The kinds of nodes with a number, under which the Insights list what they find in them."""

COPIED = (
    "config", "selected_sample", "selected_isotopes", "sum_replicates", "replicate_samples", "selected_samples",
    "sample_config", "own_dilutions", "sample_filters", "selected_sources", "merged_name", "merge_singles",
    "sample_groups", "duplicate_resolutions", "saved_cluster_state", "definitions", "groups", "overlap_mode",
    "unmatched_mode", "unclassified_color", "group_pooling_policies", "_has_unresolved_issues", "confound_dismissals")
"""What the copy of a node gets of it."""

GROUP_ICONS = {
    "DATA PROCESSING": ("fa6s.flask", DS.INDIGO),
    "VISUALIZATION": ("fa6s.chart-column", DS.ORANGE),
    "AI & ANALYTICS": ("fa6s.wand-magic-sparkles", DS.PINK),
}


class CanvasScene(QGraphicsScene):
    """The nodes, the links and the notes, and what the user does with them.

    Attributes:
        workflow_nodes (list[WorkflowNode]): The nodes.
        workflow_links (list[WorkflowLink]): The links.
        node_items (dict): Node → what is drawn of it.
        link_items (dict): Link → what is drawn of it.
        moving (bool): Whether the dots and rings move, because the canvas can be seen.
    """

    node_selection_changed = Signal(int)

    def __init__(self, parent_window=None):
        """Make an empty canvas.

        Args:
            parent_window (QWidget | None): The main window.
        """
        super().__init__()
        self.parent_window = parent_window
        self.workflow_nodes, self.workflow_links = [], []
        self.node_items, self.link_items = {}, {}
        self._notes = []
        self._drag = LinkDrag(self)
        self._done = deque(maxlen=50)
        self._undoing = self._restoring = self._held = False
        self._gliding = None
        units.unitsChanged.connect(self._units_changed)
        self._attention_timer = QTimer(self)
        self._attention_timer.setInterval(1500)
        self._attention_timer.timeout.connect(self.refresh_attention)
        self._dots_timer, self._dots_at = QTimer(self), 0.0
        self._dots_timer.setInterval(DOTS_MS)
        self._dots_timer.timeout.connect(self._move_dots)
        self.moving = False
        self.setSceneRect(BASE)
        self.selectionChanged.connect(self._count_selected)
        self._rect_timer = QTimer(self)
        self._rect_timer.setSingleShot(True)
        self._rect_timer.setInterval(40)
        self._rect_timer.timeout.connect(self.fit_scene_rect)
        self.changed.connect(self._look_at_size)

    def _look_at_size(self, _regions):
        """Fit the reachable part of the canvas to the nodes, a moment after the last change.

        This is a method, because a function in its place would keep the canvas in memory for good.
        """
        self._rect_timer.start()

    # ── Nodes ──────────────────────────────────────────────────────────

    def add_node(self, node, place):
        """Put a node on the canvas.

        Args:
            node (WorkflowNode): The node.
            place (QPointF): Where it goes.

        Returns:
            tuple: The node and what is drawn of it.
        """
        node.set_position(place)
        self.workflow_nodes.append(node)
        self._give_number(node)
        make = NODE_ITEMS.get(node.node_type)
        item = make(node, self.parent_window) if make else NodeItem(node)
        item.setPos(place)
        self.addItem(item)
        self.node_items[node] = item
        if hasattr(node, "scene_ref"):
            node.scene_ref = self
        self._remember("add_node", {"node": node}, "DATA_OP", f"Added node: {node.title}",
                       {"node_type": node.node_type, "total_nodes": len(self.workflow_nodes)})
        return node, item

    def add_node_of_type(self, kind, place):
        """Put a new node on the canvas, on the nearest point of the grid.

        Args:
            kind (str): The kind of node, as in the palette.
            place (QPointF): Where it goes.
        """
        if kind not in NODE_KINDS:
            return
        step = DS.GRID_SIZE
        self.add_node(NODE_KINDS[kind](self.parent_window),
                      QPointF(round(place.x() / step) * step, round(place.y() / step) * step))
        if kind == rules.CLASSIFIER:
            QTimer.singleShot(0, lambda: maybe_show_classifier_onboarding(self.parent_window))

    def _give_number(self, node):
        """Give a node that Insights looks through a number that no other node has; one from a project keeps its own."""
        if node.node_type not in NUMBERED:
            return
        taken = {getattr(other, "insights_number", 0) for other in self.workflow_nodes
                 if other is not node and other.node_type in NUMBERED}
        number = getattr(node, "insights_number", 0) or 0
        if number < 1 or number in taken:
            node.insights_number = next(free for free in range(1, len(taken) + 2) if free not in taken)

    def delete_node(self, item):
        """Take a node with its links from the canvas; undoing it brings back both.

        Args:
            item (NodeItem): What is drawn of the node.
        """
        if not isinstance(item, NodeItem):
            return
        node = item.workflow_node
        links = [link for link in self.workflow_links if node in (link.source_node, link.sink_node)]
        self._remember("delete_node", {"node": node, "place": item.pos(), "links": [link.ends() for link in links]},
                       "DATA_OP", f"Deleted node: {node.title}",
                       {"node_type": node.node_type, "remaining_nodes": len(self.workflow_nodes) - 1})
        with self._without_undo():
            for link in links:
                if link in self.link_items:
                    self.delete_link(self.link_items[link])
        if node in self.workflow_nodes:
            self.workflow_nodes.remove(node)
        self.node_items.pop(node, None)
        self.removeItem(item)
        flow.let_go(node)
        if not self._held:
            for link in links:
                if link.sink_node in self.node_items:
                    flow.forget_input(link.sink_node, self.workflow_links)

    def clear_workflow(self):
        """Take everything from the canvas, also what could be undone, and let go of all data."""
        for node in self.workflow_nodes:
            flow.let_go(node)
        flow.forget_findings()
        for item in self.node_items.values():
            stop_timers(item)
            for name in OWN_WINDOWS:
                release_window(getattr(item, name, None))
        for held in (self._done, self.workflow_nodes, self.workflow_links, self.node_items, self.link_items,
                     self._notes):
            held.clear()
        self.clear()

    def end(self):
        """Let go of everything when the canvas is closed for good.

        Qt deletes it when it is back in its event loop. Python could do it in
        another thread, where the timers cannot be stopped.
        """
        self.clear_workflow()
        self.set_moving(False)
        if self._gliding is not None:
            self._gliding.stop()
        self.blockSignals(True)
        stop_timers(self)
        self.deleteLater()

    def duplicate_node(self, item):
        """Put a copy of a node next to it, with the same settings and no links.

        Args:
            item (NodeItem): What is drawn of the node.

        Returns:
            NodeItem | None: What is drawn of the copy.
        """
        node = item.workflow_node
        if node.node_type not in NODE_KINDS:
            return None
        twin = NODE_KINDS[node.node_type](self.parent_window)
        for name in COPIED:
            if hasattr(node, name):
                try:
                    setattr(twin, name, copy.deepcopy(getattr(node, name)))
                except Exception:
                    _itk_log.exception("%s of %s could not be copied", name, node.title)
        _, copied = self.add_node(twin, item.pos() + QPointF(DS.NODE_W + 30, 20))
        log_action("CLICK", f"Duplicated node: {node.title}",
                   {"node_type": node.node_type, "total_nodes": len(self.workflow_nodes)})
        return copied

    def remove_and_reconnect_temp(self, item):
        """Take a Temp Node away and link the node before it to those after it.

        Args:
            item (NodeItem): What is drawn of the Temp Node.
        """
        temp = item.workflow_node
        before = [link for link in self.workflow_links if link.sink_node is temp]
        after = [link for link in self.workflow_links if link.source_node is temp]
        if temp.node_type != rules.TEMP or not before or not after:
            return
        source, channel = before[0].source_node, before[0].source_channel
        sinks = [(link.sink_node, link.sink_channel) for link in after]
        log_action("DATA_OP", f"Removed & reconnected temp: {temp.title}",
                   {"source": source.title, "sinks": [sink.title for sink, _ in sinks]})
        with self.data_held():
            self.delete_node(item)
            for sink, sink_channel in sinks:
                if self.add_link(source, channel, sink, sink_channel) is None:
                    _itk_log.warning("%s could not be linked to %s after the Temp Node was removed",
                                     source.title, sink.title)
        self.flush_data_flow()

    # ── Links ──────────────────────────────────────────────────────────

    def add_link(self, source, channel, sink, sink_channel):
        """Link two nodes and send the data of the first one to the second one.

        Args:
            source (WorkflowNode): Where the link begins.
            channel (str): The channel there, such as ``"output"``.
            sink (WorkflowNode): Where it ends.
            sink_channel (str): The channel there, such as ``"input"``.

        Returns:
            WorkflowLink | None: The link, or None when there cannot be one.
        """
        link = WorkflowLink(source, channel, sink, sink_channel)
        if any(other.ends() == link.ends() for other in self.workflow_links):
            return None
        if not self._restoring and not self._may_be_linked(link):
            return None
        ends = [self.node_items[node].get_anchor(name) if node in self.node_items else None
                for node, name in ((source, channel), (sink, sink_channel))]
        if None in ends:
            return None
        item = LinkItem()
        item.set_workflow_link(link)
        self.workflow_links.append(link)
        item.set_source_anchor(ends[0])
        item.set_sink_anchor(ends[1])
        self.addItem(item)
        self.link_items[link] = item
        self._remember("add_link", {"item": item}, "DATA_OP", f"Connected: {source.title} → {sink.title}", {
            "source": source.title, "source_type": source.node_type, "sink": sink.title,
            "sink_type": sink.node_type, "total_links": len(self.workflow_links)})
        QApplication.processEvents()
        self.send_over(link)
        if not self._restoring and not self._undoing and hasattr(sink, "reconcile_incoming"):
            QTimer.singleShot(0, lambda: sink.reconcile_incoming(self.parent_window, new_link=link))
        return link

    def _may_be_linked(self, link):
        """Whether two nodes go together; tells the user why not when that is not plain to see."""
        source, sink = link.source_node, link.sink_node
        problem = rules.problem_of(self.workflow_links, source, sink)
        if problem:
            if rules.TEMP in (source.node_type, sink.node_type):
                problem = f"This connection isn't allowed, based on what the Temp Node is already wired to: {problem}"
            _itk_log.warning("Blocked link %s -> %s: %s", source.title, sink.title, problem)
            QMessageBox.warning(next(iter(self.views()), None), "Connection Not Allowed", problem)
        if problem is not None:
            return False
        taken = any(other.sink_node is sink and other.sink_channel == link.sink_channel
                    for other in self.workflow_links)
        if taken and not getattr(sink, "supports_multi_input", False):
            return False
        return not rules.reaches(self.workflow_links, sink, source)

    def delete_link(self, item):
        """Take a link from the canvas; a node that nothing feeds any more forgets its data.

        Args:
            item (LinkItem): What is drawn of the link.
        """
        if not isinstance(item, LinkItem):
            return
        link = item.workflow_link
        if link is not None:
            source, sink = link.source_node.title, link.sink_node.title
            self._remember("delete_link", {"ends": link.ends()}, "DATA_OP", f"Removed connection: {source} → {sink}",
                           {"source": source, "sink": sink})
        if link in self.workflow_links:
            self.workflow_links.remove(link)
        self.link_items.pop(link, None)
        item.let_go()
        self.removeItem(item)
        if link is not None and not self._undoing and not self._held:
            flow.forget_input(link.sink_node, self.workflow_links)

    # ── Data ───────────────────────────────────────────────────────────

    @property
    def holds_data(self):
        """bool: Whether no data goes over the links at the moment."""
        return self._held

    @contextmanager
    def data_held(self):
        """Send no data while several links change; :meth:`flush_data_flow` sends it afterwards."""
        before, self._held = self._held, True
        try:
            yield
        finally:
            self._held = before

    @contextmanager
    def restoring(self):
        """Take the links of a project as they are, and send no data meanwhile."""
        before, self._restoring = self._restoring, True
        try:
            with self.data_held():
                yield
        finally:
            self._restoring = before

    def send_over(self, link):
        """Send the data of a node over one link, unless data is held."""
        if not self._held:
            flow.send_over(link)

    def flush_data_flow(self):
        """Send the data of every node over all its links, once."""
        with self.data_held():
            flow.send_all(self.workflow_nodes, self.workflow_links)

    def refresh_sources(self, changed_samples=None, progress=None):
        """Work out again the nodes that use changed samples, see :func:`results.canvas.flow.refresh_sources`."""
        flow.refresh_sources(self, changed_samples, progress)

    def set_moving(self, on):
        """Move what moves on the canvas, or let it rest while nobody sees it.

        Args:
            on (bool): Whether the canvas can be seen.
        """
        self.moving = on
        for timer in (self._attention_timer, self._dots_timer):
            timer.start() if on else timer.stop()
        if on:
            self.refresh_attention()
        else:
            for item in self.node_items.values():
                item.rest()

    def _move_dots(self):
        """Move the dots of every link a little further."""
        self._dots_at = (self._dots_at + DOTS_STEP) % 1.0
        for item in self.link_items.values():
            item.curve_item.move_dots(self._dots_at)

    def refresh_attention(self):
        """Let every node look whether the user should open it, such as after samples were added."""
        for item in list(self.node_items.values()):
            try:
                item.refresh_attention()
            except RuntimeError:
                _itk_log.debug("A node was already deleted")

    def _units_changed(self, *_):
        """Let every figure draw in the new units."""
        try:
            self.flush_data_flow()
        except RuntimeError:
            units.unitsChanged.disconnect(self._units_changed)

    # ── Undo ───────────────────────────────────────────────────────────

    def _remember(self, what, undone, kind, text, details):
        """Keep how to undo a step of the user and write it in the log, unless it is itself part of an undo."""
        if not self._undoing:
            self._done.append((what, undone))
            log_action(kind, text, details)

    @contextmanager
    def _without_undo(self):
        """Do several steps as a part of another one, which is undone as a whole."""
        before, self._undoing = self._undoing, True
        try:
            yield
        finally:
            self._undoing = before

    def undo(self):
        """Undo the last step: a node or a link that was added or deleted, or nodes that were arranged."""
        if not self._done:
            return
        what, was = self._done.pop()
        log_action("CLICK", f"Canvas undo: {what}", {"action": what, "remaining_undo": len(self._done)})
        with self._without_undo():
            if what == "add_node":
                self.delete_node(self.node_items.get(was["node"]))
            elif what == "delete_node":
                self.add_node(was["node"], was["place"])
                with self.data_held():
                    for ends in was["links"]:
                        self.add_link(*ends)
                self.flush_data_flow()
            elif what == "add_link" and was["item"].scene():
                self.delete_link(was["item"])
            elif what == "delete_link":
                self.add_link(*was["ends"])
            elif what == "move_nodes":
                self._move_to(was["places"])

    # ── Places ─────────────────────────────────────────────────────────

    def fit_scene_rect(self):
        """Let the canvas reach as far as its nodes and notes, with a margin."""
        content = self.itemsBoundingRect()
        whole = BASE if content.isNull() else BASE.united(content.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN))
        if whole != self.sceneRect():
            self.setSceneRect(whole)

    @staticmethod
    def node_box(item):
        """The left, top, right and lower end of a node on the canvas."""
        left, top = item.pos().x(), item.pos().y()
        return left, top, left + item.width, top + item.height

    def node_boxes(self, skip=()):
        """The boxes of all nodes, without those in *skip*."""
        return [self.node_box(item) for node, item in self.node_items.items() if node not in skip]

    def arrange_nodes(self, animate=True):
        """Put the nodes in columns, each to the right of those that feed it. Notes stay where they are.

        Args:
            animate (bool): Whether the nodes glide to their places.

        Returns:
            int: How many nodes moved.
        """
        boxes = {node: self.node_box(item) for node, item in self.node_items.items()}
        if not boxes:
            return 0
        now = {node: (left, top) for node, (left, top, _, _) in boxes.items()}
        sizes = {node: (right - left, end - top) for node, (left, top, right, end) in boxes.items()}
        edges = [(link.source_node, link.sink_node) for link in self.workflow_links
                 if link.source_node in boxes and link.sink_node in boxes]
        room = next((view.viewport().size() for view in self.views()), None)
        shape = room.width() / room.height() if room and min(room.width(), room.height()) > 50 else 1.6
        found = layout.arrange(list(boxes), edges, sizes, now, aspect=shape)
        moved = {node: QPointF(*place) for node, place in found.items()
                 if max(abs(new - old) for new, old in zip(place, now[node])) > 0.5}
        if moved:
            self._remember("move_nodes", {"places": {node: QPointF(*now[node]) for node in moved}},
                           "CLICK", "Arranged canvas", {"nodes_moved": len(moved)})
            self._move_to(moved, animate)
        return len(moved)

    def _move_to(self, places, animate=True):
        """Move nodes.

        Args:
            places (dict): Node → where it goes. Nodes that are gone are left out.
            animate (bool): Whether they glide there.
        """
        ways = [(self.node_items[node], QPointF(self.node_items[node].pos()), place)
                for node, place in places.items() if node in self.node_items]
        if self._gliding is not None:
            self._gliding.stop()

        def step(part):
            """Move every node a part of its way, from 0 to 1."""
            for item, start, end in ways:
                item.setPos(start + (end - start) * float(part))

        if not animate:
            step(1.0)
            self.fit_scene_rect()
            return
        self._gliding = QVariantAnimation(self)
        self._gliding.setStartValue(0.0)
        self._gliding.setEndValue(1.0)
        self._gliding.setDuration(320)
        self._gliding.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._gliding.valueChanged.connect(step)
        self._gliding.finished.connect(lambda: (step(1.0), self.fit_scene_rect()))
        self._gliding.start()

    # ── What is selected ───────────────────────────────────────────────

    def _selected(self, kind):
        """The selected items of a kind."""
        return [item for item in self.selectedItems() if isinstance(item, kind)]

    def _count_selected(self):
        self.node_selection_changed.emit(len(self._selected(NodeItem)))

    def select_all_items(self):
        """Select all nodes and links."""
        for item in self.items():
            if isinstance(item, (NodeItem, LinkItem)):
                item.setSelected(True)

    def delete_selected_items(self):
        """Delete the selected links, nodes and notes."""
        links, nodes, notes = map(self._selected, (LinkItem, NodeItem, StickyNoteItem))
        for link in links:
            self.delete_link(link)
        for node in nodes:
            self.delete_node(node)
        for note in notes:
            self.removeItem(note)

    def duplicate_selected_nodes(self):
        """Copy the selected nodes, and select the copies."""
        chosen = self._selected(NodeItem)
        self.clearSelection()
        for item in filter(None, map(self.duplicate_node, chosen)):
            item.setSelected(True)

    # ── The keyboard and the mouse ─────────────────────────────────────

    def keyPressEvent(self, event):
        """Undo, delete, copy, select or arrange."""
        with_control = event.modifiers() == Qt.KeyboardModifier.ControlModifier
        plain = {Qt.Key.Key_Delete: self.delete_selected_items, Qt.Key.Key_Backspace: self.delete_selected_items,
                 Qt.Key.Key_Escape: self.clearSelection}
        control = {Qt.Key.Key_Z: self.undo, Qt.Key.Key_D: self.duplicate_selected_nodes,
                   Qt.Key.Key_A: self.select_all_items, Qt.Key.Key_L: self.arrange_nodes}
        action = plain.get(event.key()) or (control.get(event.key()) if with_control else None)
        if action:
            action()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        """Open the menu of the empty canvas: add a node or a note, arrange, undo."""
        if any(isinstance(item, (NodeItem, LinkItem, StickyNoteItem)) for item in self.items(event.scenePos())):
            super().contextMenuEvent(event)
            return
        place, menu = event.scenePos(), QMenu()
        menu.setStyleSheet(menu_style())
        for title, entries in palette_groups():
            icon, color = GROUP_ICONS.get(title, ("fa6s.plus", DS.ACCENT))
            name = title.title().replace("Ai ", "AI ").replace("&", "&&")
            group = menu.addMenu(qta.icon(icon, color=color), f"  Add {name}")
            group.setStyleSheet(menu_style())
            for text, kind, icon, color in entries:
                group.addAction(qta.icon(icon, color=color), f"  {text}").triggered.connect(
                    lambda _=False, kind=kind: self.add_node_of_type(kind, place))
        menu.addSeparator()
        menu.addAction(qta.icon("fa6s.note-sticky", color=DS.WARNING), "  Add Note").triggered.connect(
            lambda: self.add_note(place))
        arrange = menu.addAction(qta.icon("fa6s.wand-magic-sparkles", color=DS.ACCENT), f"  Arrange  ({keys('Ctrl+L')})")
        arrange.triggered.connect(lambda: self.arrange_nodes())
        arrange.setEnabled(len(self.node_items) > 1)
        menu.addSeparator()
        undo = menu.addAction(qta.icon("fa6s.rotate-left", color=DS.ACCENT), f"  Undo  ({keys('Ctrl+Z')})")
        undo.triggered.connect(lambda: self.undo())
        undo.setEnabled(bool(self._done))
        menu.exec(event.screenPos())

    def addItem(self, item):
        """Draw something. A note is kept here too, because Qt lets go of one that nobody holds."""
        super().addItem(item)
        if isinstance(item, StickyNoteItem):
            self._notes.append(item)

    def removeItem(self, item):
        """Take away what is drawn."""
        super().removeItem(item)
        stop_timers(item)
        if item in self._notes:
            self._notes.remove(item)

    def add_note(self, place):
        """Put an empty note on the canvas."""
        note = StickyNoteItem()
        note.setPos(place)
        self.addItem(note)

    def mousePressEvent(self, event):
        """Begin a link at an output."""
        view = next(iter(self.views()), None)
        item = self.itemAt(event.scenePos(), view.transform() if view else QTransform())
        while item is not None and not isinstance(item, AnchorPoint):
            item = item.parentItem()
        if event.button() == Qt.MouseButton.LeftButton and item is not None and not item.is_input:
            self._drag.start(item, event.scenePos())
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Draw the link further, or show the port near the mouse."""
        if self._drag.active:
            self._drag.move(event.scenePos())
        else:
            self._drag.show_near(event.scenePos())
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """End the link."""
        if self._drag.active:
            self._drag.finish(event.scenePos())
        else:
            super().mouseReleaseEvent(event)
