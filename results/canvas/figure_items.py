"""What is drawn of the figures, the clustering and the AI assistant."""

import logging

from PySide6.QtCore import QRect, QTimer
from PySide6.QtGui import QColor, QCursor
from PySide6.QtWidgets import QApplication

from results.canvas.actions import log_action
from results.canvas.figure_windows import (
    add_figure,
    restore_figures,
    show_only_window,
    take_first_picture,
)
from results.canvas.node_item import NodeItem
from results.canvas.previews import FigureFanPopup, FigurePreviewPopup
from results.canvas.style import DS
from results.figures.catalog import FIGURES
from widget.windows import is_alive

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.figure_items")


class FigureNodeItem(NodeItem):
    """The icon of a figure, with a preview of its windows while the mouse is on it."""

    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.figure = FIGURES[wf.node_type]
        self.parent_window = pw
        wf.configuration_changed.connect(self._node_changed)
        self.setAcceptHoverEvents(True)
        self._accent = self.figure.colors[0]
        self._preview_timer = QTimer()
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._show_preview)
        self._watch_timer = QTimer()
        self._watch_timer.setInterval(120)
        self._watch_timer.timeout.connect(self._watch_cursor)
        self._preview_pos = None
        self._prime_attempted = False
        self._preview_popup = FigurePreviewPopup()
        self._preview_popup.hide()
        if self.figure.several:
            self._fan = FigureFanPopup()
            self._fan.hide()
            self._fan.select_figure.connect(self._focus_figure)
            self._fan.close_figure.connect(self._close_figure)
            self._restore_saved_figures(wf)
        else:
            self._fan = None

    def _node_changed(self):
        """Draw the icon again, and take a new picture of the figure the next time when none is open."""
        self.update()
        if not self._figure_views() and not is_alive(getattr(self.workflow_node, '_figure_dialog', None)):
            self.workflow_node._figure_thumbnail = None
            self._prime_attempted = False

    def _restore_saved_figures(self, wf):
        """Rebuild figures saved with the project (no windows opened yet)."""
        stashed = getattr(wf, '_restored_figure_configs', None)
        if not stashed:
            return
        wf._restored_figure_configs = None
        try:
            restore_figures(wf, self.figure.window, self.parent_window, stashed)
            self.update()
        except Exception:
            _itk_log.exception("Handled exception in _restore_saved_figures")

    def paint(self, painter, option, widget=None):
        if self.figure.several:
            n = len(getattr(self.workflow_node, '_figures', []) or [])
            badge = str(n) if n else ""
            bc = QColor(self.figure.colors[0]) if n else None
            self.paint_icon_node(painter, self.figure.colors, self.figure.icon, self.figure.short_name, badge, bc)
        else:
            self.paint_icon_node(painter, self.figure.colors, self.figure.icon, self.figure.short_name)

    def configure_node(self):
        """Open the node's figure on double-click.

        For multi-figure nodes each call opens a new independent figure;
        closing one only hides it, so it stays selectable from the hover
        fan. Single-figure nodes reuse one persistent dialog.
        """
        log_action('DIALOG_OPEN', f'Opened viz node: {self.figure.short_name}',
                    {'node_type': self.workflow_node.node_type,
                        'dialog': self.figure.window.__name__})
        if self.figure.several:
            add_figure(self.workflow_node, self.figure.window, self.parent_window)
            self.update()
        else:
            show_only_window(self.workflow_node, self._make_window)

    def _make_window(self):
        """Make a window with the settings of the node itself."""
        return self.figure.window(self.workflow_node, self.parent_window)

    def _figure_views(self):
        """Return all of this node's figure views (live or restored)."""
        return list(getattr(self.workflow_node, '_figures', []) or [])

    def _current_zoom(self):
        try:
            vs = self.scene().views()
            if vs:
                return vs[0].transform().m11()
        except Exception:
            pass
        return 1.0

    def _screen_geo(self, pt):
        """Available geometry of the screen under ``pt``.

        Resolves the monitor the cursor/node is actually on so popups land
        on the correct display in a multi-monitor setup, falling back to the
        primary screen.
        """
        scr = None
        try:
            if pt is not None:
                scr = QApplication.screenAt(pt)
        except Exception:
            scr = None
        if scr is None:
            scr = QApplication.primaryScreen()
        return scr.availableGeometry()

    def _show_preview(self):
        """Show the hover preview for this node.

        Multi-figure nodes with open figures fan them out; otherwise a
        single thumbnail is shown. This single path also serves a multi
        node before any figure exists, so a freshly-connected node previews
        automatically, priming the thumbnail off-screen when missing.
        """
        try:
            if not self.isUnderMouse() or self._preview_pos is None:
                return
            if self.figure.several and self._figure_views():
                self._show_fan()
                return
            pm = getattr(self.workflow_node, '_figure_thumbnail', None)
            if pm is None or pm.isNull():
                if self._prime_thumbnail():
                    self._preview_timer.start(600)
                return
            tw = self._preview_popup
            tw.set_pixmap(pm, self._accent)
            pos = self._preview_pos
            x = pos.x() + 18
            y = pos.y() - tw.height() - 10
            screen = self._screen_geo(pos)
            if x + tw.width() > screen.right():
                x = pos.x() - tw.width() - 18
            if y < screen.top():
                y = pos.y() + 22
            tw.move(int(x), int(y))
            tw.show()
            tw.raise_()
            self._start_watch()
        except Exception:
            _itk_log.exception("Handled exception in _show_preview")

    def _show_fan(self):
        """Position and show the hover fan above the node, on-screen-clamped."""
        views = self._figure_views()
        if not views:
            return
        fan = self._fan
        fan.set_views(views, self._accent, self._current_zoom())
        if not fan.has_cards():
            return
        pos = self._preview_pos
        x = pos.x() - fan.width() // 2
        y = pos.y() - fan.height() - 12
        screen = self._screen_geo(pos)
        x = max(screen.left() + 8, min(x, screen.right() - fan.width() - 8))
        if y < screen.top() + 8:
            y = pos.y() + 24
        fan.move(int(x), int(y))
        fan.show()
        fan.raise_()
        self._start_watch()

    def _focus_figure(self, view):
        """Bring the figure picked from the fan to the front."""
        try:
            view.open()
            if self._fan is not None:
                self._fan.raise_()
        except Exception:
            _itk_log.exception("Handled exception in _focus_figure")

    def _close_figure(self, view):
        """Kill the figure picked from the fan, then refresh or hide the fan."""
        try:
            view.close()
            self.update()
            views = self._figure_views()
            if views:
                self._fan.set_views(views, self._accent, self._current_zoom())
            else:
                self._do_hide()
        except Exception:
            _itk_log.exception("Handled exception in _close_figure")

    def _prime_thumbnail(self):
        """Build the figure off-screen once (if it has data) so a preview
        exists before the user opens it. Returns True if a build started."""
        if self._prime_attempted:
            return False
        wf = self.workflow_node
        if getattr(wf, 'input_data', None) is None:
            return False
        self._prime_attempted = True
        try:
            take_first_picture(wf, self._make_window)
            return True
        except Exception:
            _itk_log.exception("Handled exception in _prime_thumbnail")
            return False

    def _node_screen_rect(self):
        """This node's bounding box in global screen coordinates."""
        try:
            vs = self.scene().views()
            if not vs:
                return None
            view = vs[0]
            r = view.mapFromScene(self.sceneBoundingRect()).boundingRect()
            tl = view.viewport().mapToGlobal(r.topLeft())
            return QRect(tl.x(), tl.y(), r.width(), r.height())
        except Exception:
            return None

    def _start_watch(self):
        if not self._watch_timer.isActive():
            self._watch_timer.start()

    def _watch_cursor(self):
        """Hide the popup once the cursor leaves the node and popup areas.

        Keeps the preview/fan open while the cursor is within a small margin
        of either the node or any visible popup, so the user can move onto
        the popup without it vanishing.
        """
        try:
            cur = QCursor.pos()
            m = 28
            over = False
            nr = self._node_screen_rect()
            if nr is not None and nr.adjusted(-m, -m, m, m).contains(cur):
                over = True
            for popup in (self._fan, self._preview_popup):
                if popup is not None and popup.isVisible():
                    if popup.geometry().adjusted(-m, -m, m, m).contains(cur):
                        over = True
            if not over:
                self._do_hide()
        except Exception:
            _itk_log.exception("Handled exception in _watch_cursor")

    def _do_hide(self):
        try:
            self._watch_timer.stop()
            if self._fan is not None:
                self._fan.hide()
            if self._preview_popup is not None:
                self._preview_popup.hide()
        except Exception:
            _itk_log.exception("Handled exception in _do_hide")

    def _popup_visible(self):
        return ((self._fan is not None and self._fan.isVisible())
                or (self._preview_popup is not None
                    and self._preview_popup.isVisible()))

    def hoverEnterEvent(self, event):
        super().hoverEnterEvent(event)
        self._preview_pos = event.screenPos()
        self._preview_timer.start(350)

    def hoverMoveEvent(self, event):
        super().hoverMoveEvent(event)
        self._preview_pos = event.screenPos()
        if not self._popup_visible():
            self._preview_timer.start(350)

    def hoverLeaveEvent(self, event):
        """Stop the open timer; the cursor-watch timer handles hiding."""
        self._preview_timer.stop()
        super().hoverLeaveEvent(event)


class ClusteringPlotNodeItem(FigureNodeItem):
    """The Clustering icon, which also sends its clusters to the nodes it feeds.

    Its output (see :mod:`results.cluster.output`) changes when a clustering
    finishes, when another algorithm or naming is chosen, and when its input
    changes; each time it is pushed to every connected node, and a node fed
    by a clustering that no longer matches its input is cleared. Pushes are
    collapsed to one per event-loop turn and skipped while a project's links
    are being restored, as for the Particle Classifier.
    """

    def __init__(self, wf, pw=None):
        super().__init__(wf, pw)
        self._push_timer = QTimer()
        self._push_timer.setSingleShot(True)
        self._push_timer.setInterval(0)
        self._push_timer.timeout.connect(self._push_downstream)
        wf.configuration_changed.connect(self._schedule_downstream_push)
        wf.output_changed.connect(self._schedule_downstream_push)

    def _schedule_downstream_push(self):
        """Queue one push for the end of this event-loop turn."""
        s = self.scene()
        if s is None or getattr(s, '_suppress_data_flow', False):
            return
        self._push_timer.start()

    def paint(self, painter, option, widget=None):
        """Draw the icon with the number Insights lists its clusters by."""
        super().paint(painter, option, widget)
        self.paint_number_badge(painter, getattr(self.workflow_node, "insights_number", 0))

    def _push_downstream(self):
        """Send the current clusters to every node this one feeds."""
        self._push_timer.stop()
        s = self.scene()
        if not s:
            return
        try:
            result = self.workflow_node.get_output_data()
        except Exception:
            _itk_log.exception("Handled exception in ClusteringPlotNodeItem._push_downstream")
            return
        for lk in list(s.workflow_links):
            if lk.source_node is not self.workflow_node:
                continue
            try:
                if result is None and hasattr(s, '_clear_node_data'):
                    s._clear_node_data(lk.sink_node)
                elif result is not None and hasattr(lk.sink_node, "process_data"):
                    lk.sink_node.process_data(result)
            except Exception:
                _itk_log.exception("Handled exception in ClusteringPlotNodeItem._push_downstream")


class AIAssistantNodeItem(NodeItem):
    """AI sparkle icon."""
    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)

    def paint(self, painter, option, widget=None):
        st = "✓" if self.workflow_node.input_data else ""
        sc = DS.SUCCESS if self.workflow_node.input_data else None
        self.paint_icon_node(
            painter, ("#EC4899", "#BE185D"),
            "fa6s.wand-magic-sparkles", "AI Assistant",
            st, sc,
        )

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
