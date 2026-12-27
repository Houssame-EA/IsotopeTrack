"""The mouse on the preview."""

from __future__ import annotations

import logging

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QToolTip

from results.figure_builder.ui import direct, interact

_itk_log = logging.getLogger("IsotopeTrack.results.figure_builder")


class MousePart:
    """What the mouse does on the preview: click, double click, drag, hover and the right-click menu."""

    _CURSORS = {
        'plot': Qt.CrossCursor, 'legend': Qt.OpenHandCursor, 'annotation': Qt.OpenHandCursor,
        'cbar': Qt.OpenHandCursor,
        'panel': Qt.SizeAllCursor,
    }

    def _hit(self, fx, fy):
        hit = interact.hit_at(self._hits, fx, fy)
        if hit is None:
            for p in reversed(self.spec['panels']):
                x, y, w, h = p['rect']
                if x <= fx <= x + w and y <= fy <= y + h:
                    return interact.Hit((x, y, x + w, y + h), p['id'], 'panel')
        return hit

    def _on_preview_click(self, fx, fy):
        hit = self._hit(fx, fy)
        if hit is not None and hit.panel_id:
            self.sketch.select(hit.panel_id)

    def _on_preview_double(self, fx, fy):
        hit = self._hit(fx, fy)
        if hit is None:
            return
        if hit.panel_id:
            self.sketch.select(hit.panel_id)
        if hit.element in ('plot', 'panel'):
            self.show_editor_tab('Data')
            return
        self.after_edit(interact.edit_text(self, hit))

    def _on_preview_context(self, fx, fy, global_pos):
        hit = self._hit(fx, fy)
        if hit is not None and hit.panel_id:
            self.sketch.select(hit.panel_id)
        menu = interact.build_menu(self, hit, fx, fy)
        menu.exec(global_pos)

    def _drag_resolver(self, fx, fy, modifiers=None):
        for p in reversed(self.spec['panels']):
            x, y, w, h = p['rect']
            if abs(fx - (x + w)) <= direct.CORNER and abs(fy - (y + h)) <= direct.CORNER:
                self._drag_hit = interact.Hit((x, y, x + w, y + h), p['id'], 'panel')
                return 'resize', (x, y, x + w, y + h)
        hit = self._hit(fx, fy)
        self._drag_hit = hit
        return direct.drag_mode(self, hit, fx, fy, modifiers)

    def _on_drag_finished(self, mode, sx, sy, ex, ey):
        hit = getattr(self, '_drag_hit', None)
        if hit is None:
            return
        if hit.panel_id:
            self.sketch.select(hit.panel_id)
        changed = direct.apply_drag(self, hit, mode, (sx, sy), (ex, ey))
        self.after_edit(changed)
        if changed and mode == 'zoom':
            self.status.setText('Zoomed — right-click the panel and choose “Reset zoom” to go back')
        elif changed and mode == 'cbar':
            self.status.setText('Colour bar moved — right-click it to put it back on a side')
        elif changed and mode.startswith('shade'):
            self.status.setText('Grey area added — edit or remove it in the Shapes tab or by right-click')

    def _on_hover(self, fx, fy, global_pos):
        if fx < 0:
            QToolTip.hideText()
            self.preview.unsetCursor()
            return
        hit = self._hit(fx, fy)
        if hit is None:
            QToolTip.hideText()
            self.preview.unsetCursor()
            return
        panel = self._panel(hit.panel_id) if hit.panel_id else None
        cursor = self._CURSORS.get(hit.element, Qt.PointingHandCursor)
        if panel is not None:
            x, y, w, h = panel['rect']
            if abs(fx - (x + w)) <= direct.CORNER and abs(fy - (y + h)) <= direct.CORNER:
                cursor = Qt.SizeFDiagCursor
            elif hit.element == 'plot' and panel.get('kind') not in direct.ZOOM_Y:
                cursor = Qt.SizeAllCursor
        self.preview.setCursor(cursor)
        try:
            text = direct.readout(self, hit, fx, fy)
        except Exception:
            _itk_log.exception('Figure Builder hover read-out failed')
            text = ''
        if text:
            QToolTip.showText(global_pos + QPoint(16, 14), text, self.preview)
        else:
            QToolTip.hideText()

    @property
    def last_report(self):
        """Report of the most recent render."""
        return self._last_report
