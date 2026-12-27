"""A time range on a plot that is left out, which the user moves with the mouse."""
import logging

import pyqtgraph as pg
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QFormLayout, QMenu

from widget.page_window import PageWindow, button
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.widget.exclusion_region")


class ExclusionRegion(pg.LinearRegionItem):
    """
    A vertical shaded band marking an excluded X-range.

    Each region carries a ``scope``:
      - ``'element'`` : applies only to the element currently displayed.
                        Drawn with a red dashed outline.
      - ``'sample'``  : applies to every element in the active sample.
                        Drawn with a thicker blue solid outline so it is
                        visually distinct from element-scope bands.

    Drag the middle to move, drag the edges to resize. Right-click on
    the band for a small menu (Remove / Edit bounds / Change scope /
    Clear all). The widget that owns this region is held as ``_owner``
    so the region can ask the owner to apply the chosen action.
    """

    _STYLES = {
        'element': dict(
            brush=(220, 50, 50, 55),
            hover=(220, 50, 50, 95),
            pen_color='#c62828',
            pen_width=1,
            pen_style=Qt.DashLine,
        ),
        'sample': dict(
            brush=(21, 101, 192, 55),
            hover=(21, 101, 192, 95),
            pen_color='#0d47a1',
            pen_width=2,
            pen_style=Qt.SolidLine,
        ),
    }

    def __init__(self, values, owner, scope='element'):
        scope = scope if scope in self._STYLES else 'element'
        style = self._STYLES[scope]
        super().__init__(
            values=values,
            orientation='vertical',
            brush=pg.mkBrush(*style['brush']),
            hoverBrush=pg.mkBrush(*style['hover']),
            pen=pg.mkPen(style['pen_color'],
                         width=style['pen_width'],
                         style=style['pen_style']),
            movable=True,
            bounds=None,
        )
        self.setZValue(50)
        self._owner = owner
        self._scope = scope

    # ── Scope ────────────────────────────────────────────────────────
    def scope(self):
        return self._scope

    def set_scope(self, scope):
        """Change scope in-place (updates the visual styling).

        Notifies the owner so MainWindow can move the region between
        its element-scope and sample-scope bookkeeping stores.
        """
        if scope not in self._STYLES or scope == self._scope:
            return
        self._scope = scope
        style = self._STYLES[scope]
        try:
            self.setBrush(pg.mkBrush(*style['brush']))
            self.hoverBrush = pg.mkBrush(*style['hover'])
            new_pen = pg.mkPen(style['pen_color'],
                               width=style['pen_width'],
                               style=style['pen_style'])
            for line in getattr(self, 'lines', []):
                try:
                    line.setPen(new_pen)
                except Exception:
                    _itk_log.exception("Handled exception in set_scope")
            self.update()
        except Exception:
            _itk_log.exception("Handled exception in set_scope")
        if self._owner is not None:
            try:
                self._owner._emit_exclusion_changed()
            except Exception:
                _itk_log.exception("Handled exception in set_scope")

    # ── Right-click menu ─────────────────────────────────────────────
    def mouseClickEvent(self, ev):
        try:
            if ev.button() == Qt.RightButton:
                ev.accept()
                self._show_context_menu(ev)
                return
        except Exception:
            _itk_log.exception("Handled exception in mouseClickEvent")
        super().mouseClickEvent(ev)

    def _show_context_menu(self, ev):
        menu = QMenu()
        act_remove = menu.addAction("Remove this region")
        act_edit = menu.addAction("Edit bounds…")

        menu.addSeparator()
        scope_menu = menu.addMenu("Change scope")
        act_scope_element = scope_menu.addAction("For this element only")
        act_scope_element.setCheckable(True)
        act_scope_element.setChecked(self._scope == 'element')
        act_scope_sample = scope_menu.addAction(
            "For this sample (all elements)")
        act_scope_sample.setCheckable(True)
        act_scope_sample.setChecked(self._scope == 'sample')

        menu.addSeparator()
        act_clear = menu.addAction("Clear all exclusion regions")

        try:
            sp = ev.screenPos()
            gp = QPoint(int(sp.x()), int(sp.y()))
        except Exception:
            _itk_log.exception("Handled exception in _show_context_menu")
            gp = QCursor.pos()

        chosen = menu.exec(gp)
        if chosen is act_remove:
            if self._owner is not None:
                self._owner.remove_exclusion_region(self)
        elif chosen is act_edit:
            self._edit_bounds_dialog()
        elif chosen is act_scope_element:
            self.set_scope('element')
        elif chosen is act_scope_sample:
            self.set_scope('sample')
        elif chosen is act_clear:
            if self._owner is not None:
                self._owner.clear_exclusion_regions()

    def _edit_bounds_dialog(self):
        """Let the user type where the region starts and ends."""
        view = self.getViewWidget()
        dialog = PageWindow("Exclusion Region", parent=view and view.window())
        form = QFormLayout()
        dialog.add_card().addLayout(form)
        ends = []
        for text, value in zip(("Start", "End"), sorted(self.getRegion())):
            field = QDoubleSpinBox()
            field.setRange(-1e12, 1e12)
            field.setDecimals(6)
            field.setValue(value)
            form.addRow(text, field)
            ends.append(field)
        apply = button("Apply", dialog.accept, "primaryBtn")
        apply.setDefault(True)
        dialog.add_buttons([], [button("Cancel", dialog.reject), apply])
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.setRegion(sorted(field.value() for field in ends))
        release_window(dialog)
