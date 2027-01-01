"""What is drawn of a node, and what nodes with a status have in common."""

import logging
import math

import qtawesome as qta
from PySide6.QtCore import (
    QPointF,
    QRectF,
    QSize,
    Qt,
    QThread,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QGraphicsItem,
    QGraphicsWidget,
    QMenu,
    QMessageBox,
)

from results.canvas.links import AnchorPoint
from results.canvas.style import DS, menu_style, mixed
from tools.theme import theme as _app_theme
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.node_item")


# ── user-action logging ──────────────────────────────────────────────────────
def warn_before_changes(parent, node):
    """Remind the user that applying this node's configuration now may
    change whatever it feeds downstream, before actually committing it.

    Shared across every sample-selector-family node (Single Sample,
    Multi-Sample, Batch Windows) and any future node type — call this from
    a node's ``configure()`` right after its dialog returns
    ``QDialog.Accepted`` and before writing the new selection back onto the
    node. Mirrors the Particle Filter node's own reminder
    (``tools/particle_filter.py``'s ``ParticleFilterDialog._try_accept``)
    including its "don't show this again" opt-out — kept as a single
    shared implementation here rather than copy-pasted per node type so a
    future node only needs one call to get the same behavior.

    The opt-out is application-wide and permanent, stored outside both
    implementations in :mod:`tools.render_settings`: ticking "Don't show
    this again" on any one node silences the reminder for every node of
    every type, including the Particle Filter's own copy of it, and the
    choice survives a restart. ``node.suppress_stale_warning`` is still
    read first as a per-node override for anything that sets it directly.

    Args:
        parent (QWidget): Parent for the message box (typically the
            just-accepted configuration dialog, or the canvas window).
        node (WorkflowNode): The node about to have its configuration
            committed; read for a per-node ``suppress_stale_warning``
            override.

    Returns:
        bool: True if the caller should proceed and commit the new
            configuration; False if the user chose "Go back" (the caller
            should leave the node's prior configuration untouched).
    """
    from tools.render_settings import (
        set_stale_warning_suppressed,
        stale_warning_suppressed,
    )
    if getattr(node, 'suppress_stale_warning', False):
        return True
    if stale_warning_suppressed():
        return True
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("Downstream plots may change")
    box.setText(
        "This node feeds other sample selectors, filters, and plot/results "
        "nodes downstream. Applying now will pass through today's "
        "settings, so any open plot window fed by this node will update "
        "to match.\n\nIf you want to keep a plot's current view, save it "
        "first, then come back and apply this change.")
    dont_show = QCheckBox("Don't show this again (any node)")
    box.setCheckBox(dont_show)
    proceed = box.addButton("Proceed anyway", QMessageBox.AcceptRole)
    box.addButton("Go back", QMessageBox.RejectRole)
    box.setDefaultButton(proceed)
    box.exec()
    release_window(box)
    if dont_show.isChecked():
        set_stale_warning_suppressed(True)
    return box.clickedButton() is proceed


class NodeItem(QGraphicsWidget):

    def __init__(self, workflow_node, parent=None):
        super().__init__(parent)
        self.workflow_node = workflow_node
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)

        self.width = DS.NODE_W
        self.height = DS.NODE_H
        self.icon_d = DS.ICON_DIAMETER
        self.setAcceptHoverEvents(True)

        self.is_hovered = False
        self.anchors = {}
        self._icon_cache = {}
        self._create_anchors()

        if hasattr(workflow_node, 'position_changed'):
            workflow_node.position_changed.connect(self.setPos)

        self._attention_anim = None
        self._attention_phase = None

    def needs_attention(self):
        """Whether the node should pulse to ask the user to open it.

        Returns:
            bool: False here; sample nodes override it.
        """
        return False

    def acknowledge_attention(self):
        """Note that the user opened the node, so what it reported is now seen."""

    def refresh_attention(self):
        """Start or stop the pulsing ring to match :meth:`needs_attention`; it rests while the canvas is not seen."""
        try:
            on = getattr(self.scene(), "moving", False) and bool(self.needs_attention())
        except Exception:
            _itk_log.exception("Could not check whether a node needs attention")
            on = False
        if on and self._attention_anim is None:
            anim = QVariantAnimation(self)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setDuration(1400)
            anim.setLoopCount(-1)
            anim.valueChanged.connect(self._on_attention_step)
            self._attention_anim = anim
            anim.start()
        elif not on:
            self.rest()

    def rest(self):
        """Stop the pulsing ring, until the node looks again whether it needs attention."""
        if self._attention_anim is not None:
            self._attention_anim.stop()
            self._attention_anim.deleteLater()
            self._attention_anim = None
            self._attention_phase = None
            self.update()

    def _on_attention_step(self, value):
        self._attention_phase = float(value)
        self.update()

    def paint_attention(self, painter, cx, cy, r):
        """Draw the amber ring that grows and fades around the node's circle.

        Args:
            painter (QPainter): Active painter.
            cx (float): Circle centre x.
            cy (float): Circle centre y.
            r (float): Circle radius.
        """
        v = self._attention_phase
        if v is None:
            return
        color = QColor(243, 156, 18, int(230 * math.sin(math.pi * v)))
        painter.setPen(QPen(color, 3.0))
        painter.setBrush(Qt.NoBrush)
        rr = r + 3 + 12 * v
        painter.drawEllipse(QPointF(cx, cy), rr, rr)

    def paint_icon_node(self, painter, grad_colors, icon_name, label_text,
                        badge_text="", badge_color=None):
        """Paint a circular icon node with its label.

        The circle has the colour that the node has in the palette, a little
        darker so that the white icon stands out. Hovering draws a faint ring
        around it and selecting a solid one.

        When ``badge_text`` is given it is drawn as a small rounded pill on the
        upper-right of the circle (used to show how many figures a viz node has
        open).
        """
        painter.setRenderHint(QPainter.Antialiasing)

        d = self.icon_d
        cx = self.width / 2
        cy = d / 2 + 4
        r = d / 2

        self.paint_attention(painter, cx, cy, r)

        fill = mixed(*grad_colors)
        self.link_colour = QColor(fill)
        if self.isSelected() or self.is_hovered:
            ring = QColor(_app_theme.palette.accent)
            ring.setAlpha(255 if self.isSelected() else 120)
            painter.setPen(QPen(ring, 2.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), r + 3, r + 3)
        painter.setPen(Qt.NoPen)
        painter.setBrush(fill)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        icon_size = int(d * 0.48)
        cache_key = f"{icon_name}_{icon_size}"
        if cache_key not in self._icon_cache:
            try:
                ico = qta.icon(icon_name, color='white')
                px = ico.pixmap(QSize(icon_size, icon_size))
                self._icon_cache[cache_key] = px
            except Exception:
                _itk_log.exception("Handled exception in paint_icon_node")
                self._icon_cache[cache_key] = None

        px = self._icon_cache.get(cache_key)
        if px and not px.isNull():
            ix = cx - icon_size / 2
            iy = cy - icon_size / 2
            painter.setOpacity(0.95)
            painter.drawPixmap(int(ix), int(iy), px)
            painter.setOpacity(1.0)

        label_y = cy + r + 8
        label_color = _app_theme.palette.text_primary
        painter.setPen(QPen(QColor(label_color)))
        painter.setFont(DS.font(DS.FONT_SMALL, bold=False))
        label_rect = QRectF(0, label_y, self.width, 20)
        text_rect = painter.boundingRect(label_rect, Qt.AlignHCenter | Qt.AlignTop, label_text)
        behind = QColor(_app_theme.palette.bg_primary)
        behind.setAlpha(210)
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(behind)
        painter.drawRoundedRect(text_rect.adjusted(-5, -1, 5, 1), 6, 6)
        painter.restore()
        painter.drawText(label_rect, Qt.AlignHCenter | Qt.AlignTop, label_text)

        if badge_text:
            bc = QColor(badge_color) if badge_color else QColor(DS.TEXT_MUTED)
            t = str(badge_text)
            f = QFont(DS.FONT_FAMILY)
            f.setPixelSize(11)
            f.setBold(True)
            tw = QFontMetrics(f).horizontalAdvance(t)
            bh = 18
            bw = max(bh, tw + 11)
            bx = cx + r * 0.62
            by = cy - r * 0.62
            rect = QRectF(bx - bw / 2, by - bh / 2, bw, bh)
            painter.setPen(QPen(QColor(_app_theme.palette.bg_primary), 2))
            painter.setBrush(bc)
            painter.drawRoundedRect(rect, bh / 2, bh / 2)
            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(f)
            painter.drawText(rect, Qt.AlignCenter, t)

    def paint_number_badge(self, painter, number):
        """Draw the node's Insights number in a small disc on the upper left of its circle.

        Insights lists its findings by this number, so the user can tell
        which node a result comes from.
        """
        if not number:
            return
        d = self.icon_d
        cx, cy, r = self.width / 2, d / 2 + 4, d / 2
        t = str(number)
        f = QFont(DS.FONT_FAMILY)
        f.setPixelSize(11)
        f.setBold(True)
        size = max(18, QFontMetrics(f).horizontalAdvance(t) + 10)
        rect = QRectF(cx - r * 0.62 - size / 2, cy - r * 0.62 - 9, size, 18)
        painter.setPen(QPen(QColor(_app_theme.palette.bg_primary), 2))
        painter.setBrush(QColor(_app_theme.palette.text_muted))
        painter.drawRoundedRect(rect, 9, 9)
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(f)
        painter.drawText(rect, Qt.AlignCenter, t)

    def paint(self, painter, option, widget=None):
        self.paint_icon_node(
            painter, DS.HDR_DATA, "fa6s.cube",
            self.workflow_node.title,
        )

    # ── anchors ─────────────────────────────────────────────────────────────
    def _create_anchors(self):
        cy = self.icon_d / 2 + 4
        if hasattr(self.workflow_node, '_has_input') and self.workflow_node._has_input:
            a = AnchorPoint(self, "input", is_input=True)
            a.setPos(self.width / 2 - self.icon_d / 2 - 4, cy)
            self.anchors["input"] = a
        if hasattr(self.workflow_node, '_has_output') and self.workflow_node._has_output:
            a = AnchorPoint(self, "output", is_input=False)
            a.setPos(self.width / 2 + self.icon_d / 2 + 4, cy)
            self.anchors["output"] = a

    def get_anchor(self, channel_name):
        return self.anchors.get(channel_name)

    def boundingRect(self):
        m = 20
        return QRectF(-m, -m, self.width + 2 * m, self.height + 2 * m)

    def shape(self):
        p = QPainterPath()
        cx = self.width / 2
        cy = self.icon_d / 2 + 4
        r = self.icon_d / 2 + 6
        p.addEllipse(QPointF(cx, cy), r, r)
        p.addRect(QRectF(0, cy + self.icon_d / 2, self.width, 24))
        return p

    # ── interaction ─────────────────────────────────────────────────────────
    def hoverEnterEvent(self, event):
        self.is_hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.is_hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if not (event.modifiers() & Qt.ControlModifier):
                if self.scene() and not self.isSelected():
                    self.scene().clearSelection()
            self.setSelected(True)
        elif event.button() == Qt.RightButton:
            self.show_context_menu(event.screenPos())
        super().mousePressEvent(event)

    def show_context_menu(self, global_pos):
        menu = QMenu()
        menu.setStyleSheet(menu_style())
        dup = menu.addAction(qta.icon('fa6s.copy', color=DS.ACCENT), "  Duplicate")
        dup.triggered.connect(self.duplicate_node)
        conn = menu.addAction(qta.icon('fa6s.link', color=DS.ACCENT), "  Manage Connections")
        conn.triggered.connect(self.manage_connections)
        if (self.workflow_node.node_type == "temp_pass_through"
                and self._temp_wired_both_ends()):
            rr = menu.addAction(
                qta.icon('fa6s.arrows-left-right', color=DS.ACCENT),
                "  Remove and Reconnect")
            rr.setToolTip(
                "Deletes this Temp Node and directly reconnects whatever "
                "fed it to everything it fed — only shown when it's wired "
                "on both ends.")
            rr.triggered.connect(self.remove_and_reconnect)
        menu.addSeparator()
        dele = menu.addAction(qta.icon('fa6s.trash-can', color=DS.ERROR), "  Delete")
        dele.triggered.connect(self.delete_node)
        menu.exec(global_pos)

    def _temp_wired_both_ends(self):
        scene = self.scene()
        if not scene:
            return False
        wn = self.workflow_node
        has_up = any(lk.sink_node is wn for lk in scene.workflow_links)
        has_down = any(lk.source_node is wn for lk in scene.workflow_links)
        return has_up and has_down

    def remove_and_reconnect(self):
        if self.scene():
            self.scene().remove_and_reconnect_temp(self)

    def manage_connections(self):
        scene = self.scene()
        if not scene:
            return
        views = scene.views()
        from results.canvas.connections import ManageConnectionsDialog
        dlg = ManageConnectionsDialog(scene, self.workflow_node,
                                      views[0] if views else None)
        dlg.exec()
        release_window(dlg)


    def duplicate_node(self):
        if self.scene():
            self.scene().duplicate_node(self)

    def delete_node(self):
        if self.scene():
            self.scene().delete_node(self)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            if hasattr(self.workflow_node, 'set_position'):
                self.workflow_node.set_position(value)
        elif change == QGraphicsItem.ItemSelectedHasChanged:
            self.update()
        return super().itemChange(change, value)

    def mouseDoubleClickEvent(self, event):
        self.configure_node()
        super().mouseDoubleClickEvent(event)

    def configure_node(self):
        pass


class CalculationWorker(QThread):
    """Runs a node's ``get_output_data()`` off the GUI thread.

    The Single- and Multi-Sample selector nodes filter and combine the raw
    particle data when their selection is confirmed (the OK button). On large
    datasets this can take a noticeable amount of time. Doing it here keeps the
    canvas responsive instead of freezing while the calculation runs.

    The ``finished_ok`` / ``failed`` signals are emitted from the worker thread
    but, because the receiving node lives on the GUI thread, Qt delivers them
    back on the GUI thread — so the slots are free to touch the scene/UI.
    """

    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, compute_fn, parent=None):
        super().__init__(parent)
        self._compute_fn = compute_fn

    def run(self):
        """Execute the calculation and report the result via a signal."""
        try:
            result = self._compute_fn()
        except Exception as exc:
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))
            return
        self.finished_ok.emit(result)


class StatusNodeMixin:
    """Adds status badge rendering to icon nodes."""

    def _status_text(self):
        return ""

    def _status_color(self):
        return DS.TEXT_SECONDARY

    def _is_calc_busy(self):
        """Return True while a background calculation is running.

        Returns:
            bool: Whether at least one worker thread is still active.
        """
        return bool(getattr(self, "_calc_workers", None))

    def _run_calculation_async(self):
        """Compute this node's output in a background thread, then push the
        result to every connected sink.

        Replaces the old synchronous loop (which called ``get_output_data()``
        directly on the GUI thread) so the canvas stays responsive while the
        calculation runs.
        """
        s = self.scene()
        if not s:
            self._finish_refresh()
            return
        has_sink = any(lk.source_node == self.workflow_node
                       for lk in s.workflow_links)
        if not has_sink:
            self._finish_refresh()
            return

        if not hasattr(self, "_calc_workers"):
            self._calc_workers = set()

        worker = CalculationWorker(self.workflow_node.get_output_data)
        self._calc_workers.add(worker)
        worker.finished_ok.connect(self._on_calc_done)
        worker.failed.connect(self._on_calc_failed)
        worker.finished.connect(self._cleanup_finished_worker)

        self.update()
        worker.start()

    def _on_calc_done(self, result):
        """Deliver the freshly computed output to every connected sink.

        Runs back on the GUI thread, so calling ``process_data`` here is safe.
        """
        s = self.scene()
        if s:
            for lk in s.workflow_links:
                if lk.source_node == self.workflow_node:
                    try:
                        if hasattr(lk.sink_node, "process_data"):
                            lk.sink_node.process_data(result)
                    except Exception as exc:
                        _itk_log.exception("Handled exception in _on_calc_done")
                        _itk_log.error(f"Data flow error: {exc}")
        self.update()
        self._finish_refresh()

    def _finish_refresh(self):
        """Report the end of a canvas refresh calculation to whoever asked for it."""
        callback = getattr(self, "_after_calc", None)
        if callback is not None:
            self._after_calc = None
            callback(self)

    def _on_calc_failed(self, message):
        """Handle a failed background calculation.

        Args:
            message (str): Error text from the worker thread.
        """
        _itk_log.error(f"Calculation error: {message}")
        self.update()
        self._finish_refresh()

    def _cleanup_finished_worker(self):
        """Release the worker that just finished, on the GUI thread.

        Connected as a method of the node item, so Qt runs it on the GUI
        thread. A lambda would run on the worker's own thread and could drop
        the last reference to the thread from inside it, which aborts the
        application. The short wait covers the moment between the finished
        signal and the thread's actual end.
        """
        worker = self.sender()
        if worker is None:
            return
        worker.wait(2000)
        self._cleanup_worker(worker)

    def _cleanup_worker(self, worker):
        """Drop a finished worker so it can be garbage-collected."""
        workers = getattr(self, "_calc_workers", None)
        if workers is not None:
            workers.discard(worker)
        worker.deleteLater()
        self.update()
