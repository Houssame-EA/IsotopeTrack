"""What is drawn of the Particle Classifier."""

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGraphicsItem

from results.canvas.node_item import NodeItem
from results.canvas.style import DS

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.classifier_item")


class ParticleClassifierNodeItem(NodeItem):
    """Tag icon node item for the Particle Classifier.

    Shows a live summary badge mirroring
    ``ParticleFilterNodeItem.paint``'s badge pattern
    (``tools/particle_filter.py``): a definition-count badge when
    healthy, a warning badge when any definition currently has a stale
    isotope reference or an unresolved contradiction.
    """

    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        # Coalescing timer for the downstream push. Every other
        # data-TRANSFORMING node item (the three sample selectors and
        # ParticleFilterNodeItem) connects configuration_changed to a
        # _trigger that forwards its recomputed output; only terminal
        # sinks (VizIconNodeItem, AIAssistantNodeItem) legitimately stop
        # at a repaint. This node used to stop at a repaint too, which
        # meant an upstream change reached the classifier and died there
        # -- a plot fed by it kept rendering the OLD sample set forever,
        # even after closing and reopening the figure, because the sink's
        # input_data was never replaced. See _schedule_downstream_push
        # for why this is debounced rather than a direct connection.
        self._push_timer = QTimer()
        self._push_timer.setSingleShot(True)
        self._push_timer.setInterval(0)
        self._push_timer.timeout.connect(self._push_downstream)
        wf.configuration_changed.connect(self._schedule_downstream_push)

    def _schedule_downstream_push(self):
        """Queue one downstream push for the end of this event-loop turn.

        Debounced and guarded rather than wired straight through, because
        a direct connection is what caused the project-load hang this
        class's ``configure_node`` docstring warns about:

        * ``scene.holds_data`` is true while a project's links are
          being restored and for the duration of ``flush_data_flow``. In
          both cases a single batched pass already recomputes every node
          exactly once, so pushing here would redo the whole chain per
          link -- the original hang.
        * A burst of ``configuration_changed`` emissions in one turn (a
          push plus a reconfigure, say) collapses into one recompute
          instead of one per emission, because the relabel is expensive.
        """
        s = self.scene()
        if s is None or s.holds_data:
            return
        self._push_timer.start()

    def _push_downstream(self):
        """Recompute this node's output and hand it to every sink.

        Cancels any queued push first, so a synchronous caller
        (``configure_node``) and the debounce timer cannot both run the
        relabel for the same change.
        """
        self._push_timer.stop()
        s = self.scene()
        if not s:
            return
        try:
            result = self.workflow_node.get_output_data()
        except Exception:
            _itk_log.exception(
                "Handled exception in ParticleClassifierNodeItem._push_downstream")
            return
        for lk in s.workflow_links:
            if lk.source_node == self.workflow_node:
                try:
                    if hasattr(lk.sink_node, "process_data"):
                        lk.sink_node.process_data(result)
                except Exception:
                    _itk_log.exception(
                        "Handled exception in ParticleClassifierNodeItem._push_downstream")

    def itemChange(self, change, value):
        """Track scene membership so the node can pull data via its
        input links (needed for distinct multi-input — see
        ParticleClassifierNode._combined_upstream_dict). Mirrors
        ParticleFilterNodeItem.itemChange; without this the node's
        scene_ref stays None and only the last-pushed input survives.

        Returns:
            object: Result of the base implementation.
        """
        if change == QGraphicsItem.ItemSceneHasChanged:
            self.workflow_node.scene_ref = value
        return super().itemChange(change, value)

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        n = len(wf._active_definitions())
        if getattr(wf, '_has_unresolved_issues', False):
            badge, bc = "⚠", DS.WARNING
        elif n:
            badge, bc = str(n), DS.SUCCESS
        else:
            badge, bc = "", None
        self.paint_icon_node(
            painter, (DS.INDIGO, "#4F46E5"),
            "fa6s.tags", "Classifier",
            badge, bc,
        )

    def configure_node(self):
        """Open the classifier configuration dialog (double-click).

        On Accept, pushes freshly relabeled output to every currently
        connected sink so an already-open downstream viz figure
        reflects the new configuration immediately, instead of only on
        its next unrelated redraw (design §7 "stale plot" fix).

        Pushes SYNCHRONOUSLY rather than leaving it to the debounced
        timer, so the new configuration is on screen the instant the
        dialog closes. ``_push_downstream`` cancels the queued push, so
        the relabel still runs only once even though ``configure()``
        also emits ``configuration_changed``.

        Historical note: this synchronous push used to be the ONLY way
        output ever reached a sink, because ``configuration_changed``
        was deliberately left unconnected after a direct connection
        caused a project-load hang. That left the classifier as the one
        transforming node in the app that never propagated an upstream
        change, so a downstream plot silently kept rendering a stale
        sample set (reported 2026-08-31: 4 samples -> 3 upstream, plot
        stuck on 4 even after being closed and reopened). The connection
        is back, with the load path guarded — see
        ``_schedule_downstream_push``.
        """
        if not self.parent_window:
            return
        if not self.workflow_node.configure(self.parent_window):
            return
        self._push_downstream()
