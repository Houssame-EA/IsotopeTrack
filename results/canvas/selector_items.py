"""What is drawn of the nodes that choose samples."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QApplication

from results.canvas.node_item import NodeItem, StatusNodeMixin
from results.canvas.samples import available_samples, main_windows
from results.canvas.style import DS
from results.canvas.tooltip import ModernNodeTooltip


class SampleSelectorNodeItem(NodeItem, StatusNodeMixin):
    """Single beaker icon."""
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self.setAcceptHoverEvents(True)
        self._hovered = False

        self._tooltip_widget = ModernNodeTooltip()
        self._tooltip_widget.hide()

        self.hover_timer = QTimer()
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self._show_tooltip)
        self.hover_pos = None

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.selected_sample or (wf.sum_replicates and wf.replicate_samples):
            badge, bc = "✓", DS.SUCCESS
        elif wf.input_data:
            badge, bc = "⟳", DS.PURPLE
        else:
            badge, bc = "!", DS.ERROR

        if self._hovered:
            glow_color = QColor("#6366F1")
            for i in range(18, 0, -1):
                glow_color.setAlpha(int(120 * (1 - i / 18)))
                painter.setPen(QPen(glow_color, i * 1.2))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(self.boundingRect().center(), i * 2.2, i * 2.2)

        if self._is_calc_busy():
            badge, bc = "⏳", DS.WARNING

        self.paint_icon_node(
            painter, ("#6366F1", "#4338CA"),
            "fa6s.flask", "Sample",
            badge, bc,
        )
        self.paint_number_badge(painter, getattr(wf, "insights_number", 0))

    def _trigger(self):
        """Run the node calculation in a background thread on (re)configure."""
        self._run_calculation_async()

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.refresh_attention()

    def samples_used(self):
        """Samples whose results this node shows.

        Returns:
            set | None: Sample names, or None when it takes them from a batch.
        """
        wf = self.workflow_node
        if wf.batch_particle_data is not None:
            return None
        if wf.sum_replicates and wf.replicate_samples:
            return set(wf.replicate_samples)
        return {wf.selected_sample} if wf.selected_sample else set()

    def needs_attention(self):
        """Pulse when the node's sample (or one of its replicates) is gone from the project.

        A node with no sample yet does not pulse: it reads the newest data
        as soon as it is set up.

        Returns:
            bool: Whether the node should be opened.
        """
        wf = self.workflow_node
        if not (wf.selected_sample or (wf.sum_replicates and wf.replicate_samples)):
            return False
        available = available_samples(self.parent_window, wf)
        if available is None:
            return False
        wanted = list(wf.replicate_samples) if (wf.sum_replicates and wf.replicate_samples) \
            else [wf.selected_sample]
        return any(s not in available for s in wanted)

    def _build_tooltip_lines(self):
        wf = self.workflow_node
        lines = ["Single Sample"]
        if wf.selected_sample:
            lines.append(f"Sample: {wf.selected_sample}")
            if wf.sum_replicates and wf.replicate_samples:
                lines.append(f"Replicates: {', '.join(wf.replicate_samples)}")
            if wf.selected_isotopes:
                lines.append(f"Isotopes: {', '.join(i['label'] if isinstance(i, dict) else str(i) for i in wf.selected_isotopes)}")


        else:
            lines.append("Status: Not configured")
        return lines

    def _show_tooltip(self):
        if not self.isUnderMouse() or self.hover_pos is None:
            return
        lines = self._build_tooltip_lines()
        self._tooltip_widget.set_content(lines, accent_color="#6366F1")
        pos = self.hover_pos
        tw = self._tooltip_widget
        x = pos.x() + 14
        y = pos.y() - tw.height() - 8
        screen = (QApplication.screenAt(pos) or QApplication.primaryScreen()).availableGeometry()
        if x + tw.width() > screen.right():
            x = pos.x() - tw.width() - 14
        if y < screen.top():
            y = pos.y() + 20
        tw.move(int(x), int(y))
        tw.show()
        tw.raise_()

    def hoverEnterEvent(self, event):
        super().hoverEnterEvent(event)
        self._hovered = True
        self.hover_pos = event.screenPos()
        self.hover_timer.start(400)
        self.update()

    def hoverMoveEvent(self, event):
        super().hoverMoveEvent(event)
        self.hover_pos = event.screenPos()
        if not self._tooltip_widget.isVisible():
            self.hover_timer.start(400)

    def hoverLeaveEvent(self, event):
        self.hover_timer.stop()
        self._tooltip_widget.hide()
        self._hovered = False
        super().hoverLeaveEvent(event)
        self.hover_pos = None
        self.update()


class MultipleSampleSelectorNodeItem(NodeItem, StatusNodeMixin):
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self.setAcceptHoverEvents(True)

        self._tooltip_widget = ModernNodeTooltip()
        self._tooltip_widget.hide()

        self.hover_timer = QTimer()
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self._show_tooltip)

        self.hover_pos = None

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.selected_samples:
            badge, bc = "✓", DS.SUCCESS
        elif wf.input_data:
            badge, bc = "⟳", DS.PURPLE
        else:
            badge, bc = "!", DS.ERROR
        if self._is_calc_busy():
            badge, bc = "⏳", DS.WARNING
        self.paint_icon_node(
            painter, ("#8B5CF6", "#6D28D9"),
            "fa6s.flask-vial", "Multi-Sample",
            badge, bc,
        )
        self.paint_number_badge(painter, getattr(wf, "insights_number", 0))

    def _trigger(self):
        """Run the node calculation in a background thread on (re)configure."""
        self._run_calculation_async()

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.acknowledge_attention()
            self.refresh_attention()

    def acknowledge_attention(self):
        """Remember the samples the user has seen in the node's dialog."""
        self._known_samples = available_samples(self.parent_window, self.workflow_node)

    def samples_used(self):
        """Samples whose results this node shows.

        Returns:
            set | None: Sample names, or None when it takes them from a batch.
        """
        wf = self.workflow_node
        if wf.batch_particle_data is not None:
            return None
        return set(wf.selected_samples or [])

    def needs_attention(self):
        """Pulse when one of the node's samples is gone or new samples arrived.

        A node with no samples yet does not pulse: it lists every sample as
        soon as it is opened.

        Returns:
            bool: Whether the node should be opened.
        """
        wf = self.workflow_node
        if not wf.selected_samples:
            return False
        available = available_samples(self.parent_window, wf)
        if available is None:
            return False
        if getattr(self, '_known_samples', None) is None:
            self._known_samples = available
        if any(s not in available for s in wf.selected_samples):
            return True
        return bool(available - self._known_samples)

    def _build_tooltip_lines(self):
        wf = self.workflow_node
        lines = ["Multi-Sample"]
        if wf.selected_samples:
            lines.append(f"Total: {len(wf.selected_samples)} samples")
            if hasattr(wf, 'sample_config') and wf.sample_config:
                groups = set()
                for config in wf.sample_config.values():
                    if config.get('included', False):
                        group = config.get('sum_group', '').strip()
                        if group:
                            groups.add(group)
                if groups:
                    lines.append(f"Groups: {', '.join(sorted(groups))}")
            if wf.selected_isotopes:
                lines.append(f"Isotopes: {', '.join(i['label'] if isinstance(i, dict) else str(i) for i in wf.selected_isotopes)}")

        else:
            lines.append("Status: Not configured")
        return lines

    def _show_tooltip(self):
        if not self.isUnderMouse() or self.hover_pos is None:
            return
        lines = self._build_tooltip_lines()
        self._tooltip_widget.set_content(lines, accent_color="#8B5CF6")
        pos = self.hover_pos
        tw = self._tooltip_widget
        x = pos.x() + 14
        y = pos.y() - tw.height() - 8
        screen = (QApplication.screenAt(pos) or QApplication.primaryScreen()).availableGeometry()
        if x + tw.width() > screen.right():
            x = pos.x() - tw.width() - 14
        if y < screen.top():
            y = pos.y() + 20
        tw.move(int(x), int(y))
        tw.show()
        tw.raise_()

    def hoverEnterEvent(self, event):
        super().hoverEnterEvent(event)
        self.hover_pos = event.screenPos()
        self.hover_timer.start(400)

    def hoverMoveEvent(self, event):
        super().hoverMoveEvent(event)
        self.hover_pos = event.screenPos()
        if not self._tooltip_widget.isVisible():
            self.hover_timer.start(400)

    def hoverLeaveEvent(self, event):
        self.hover_timer.stop()
        self._tooltip_widget.hide()
        super().hoverLeaveEvent(event)
        self.hover_pos = None


class BatchSampleSelectorNodeItem(NodeItem, StatusNodeMixin):
    """Globe / multi-window icon."""
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.has_data():
            badge, bc = "✓", DS.SUCCESS
        else:
            badge, bc = "!", DS.ERROR
        self.paint_icon_node(
            painter, ("#14B8A6", "#0F766E"),
            "fa6s.window-restore", "Batch",
            badge, bc,
        )

    def _trigger(self):
        s = self.scene()
        if s:
            for lk in s.workflow_links:
                if lk.source_node == self.workflow_node:
                    s._trigger_data_flow(lk)

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.acknowledge_attention()
            self.refresh_attention()

    def acknowledge_attention(self):
        """Remember the windows that were open when the user last opened the node."""
        self._known_windows = {id(w) for w in main_windows()}

    def samples_used(self):
        """A batch gathers every sample of its windows, so it always updates.

        Returns:
            None: Always.
        """
        return None

    def needs_attention(self):
        """Pulse when a window has been opened since the batch was last opened.

        An empty batch does not pulse: it lists every window when opened.

        Returns:
            bool: Whether the node should be opened.
        """
        if not self.workflow_node.has_data():
            return False
        if getattr(self, '_known_windows', None) is None:
            self.acknowledge_attention()
            return False
        return any(id(w) not in self._known_windows for w in main_windows())
