"""Toolbar, sidebar and colours."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, QTimer
from PySide6.QtWidgets import QComboBox, QFrame, QToolButton

from results.figure_builder.ui import look
from results.figure_builder.ui.icons import kind_icon, named_icon
from tools import window_glass


class ChromePart:
    """The toolbar, the sidebar and the colours of the window."""

    _SIDEBAR_VISIBLE_KEY = "ui/figure_builder_sidebar_visible"
    _SIDEBAR_WIDTH_KEY = "ui/figure_builder_sidebar_width"

    def _tool(self, text, icon, tip, slot=None, menu=None):
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setIcon(named_icon(icon, look.icon_color()))
        self._icon_buttons.append((b, icon))
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.setAutoRaise(True)
        if menu is not None:
            b.setMenu(menu)
            b.setPopupMode(QToolButton.InstantPopup)
        if slot is not None:
            b.clicked.connect(slot)
        return b

    def _sep(self):
        line = QFrame()
        line.setObjectName('fbSep')
        line.setFrameShape(QFrame.VLine)
        return line

    def _sidebar_qss(self):
        """Edge-to-edge settings sidebar; frosted while the glass backdrop is on."""
        p = look.palette()
        if getattr(self, '_glass_active', False):
            from tools.theme import glass_rgba
            panel_bg, dialog_bg = glass_rgba(p, p.bg_secondary), "transparent"
        else:
            panel_bg, dialog_bg = p.bg_secondary, p.bg_primary
        glass_tabs = ""
        if getattr(self, '_glass_active', False):
            glass_tabs = """
        QFrame#fbSidebar QTabWidget::pane { background: transparent; border: none; }
        """
        return f"""
        QDialog#figureBuilderDialog {{ background: {dialog_bg}; }}
        QFrame#fbSidebar {{ background: {panel_bg}; border: none;
                            border-right: 1px solid {p.border_subtle}; }}
        QWidget#fbMain {{ background: {p.bg_primary}; }}
        QSplitter#fbSplit::handle {{ background: {p.border_subtle}; }}
        QFrame#fbSidebar QScrollArea,
        QFrame#fbSidebar QWidget#qt_scrollarea_viewport,
        QFrame#fbSidebar QWidget#qt_scrollarea_viewport > QWidget {{ background: transparent; }}
        {glass_tabs}
        QToolButton#fbWrapTab {{
            background: transparent; color: {p.text_secondary}; border: none;
            border-bottom: 2px solid transparent; border-radius: 0px;
            padding: 5px 8px; font-weight: 600;
        }}
        QToolButton#fbWrapTab:hover {{ color: {p.text_primary}; }}
        QToolButton#fbWrapTab:checked {{ color: {p.accent}; border-bottom: 2px solid {p.accent}; }}
        """

    def _apply_theme(self):
        """Restyle the window and its icons for the current application theme."""
        self.setStyleSheet(look.window_qss() + self._sidebar_qss())
        if hasattr(self, 'sidebar_btn'):
            self.sidebar_btn.setStyleSheet(
                "QToolButton { border: none; border-radius: 6px; padding: 2px; background: transparent; }"
                "QToolButton:checked { background: transparent; }"
                f"QToolButton:hover {{ background: {look.palette().bg_hover}; }}")
        color = look.icon_color()
        for button, name in getattr(self, '_icon_buttons', []):
            try:
                button.setIcon(named_icon(name, color))
            except RuntimeError:
                pass
        for kind, action in self._kind_actions.items():
            action.setIcon(kind_icon(kind, color))
        self.editor.color_kinds(color)
        self._show_stats()
        if hasattr(self, 'export_btn'):
            self.export_btn.setIcon(named_icon('fa6s.file-export', look.palette().text_inverse))
        if hasattr(self, 'sketch'):
            self.sketch.update()
            self.preview.update()

    def _toggle_sidebar(self, checked=None):
        show = (not self.left_panel.isVisible()) if checked is None else bool(checked)
        self.left_panel.setVisible(show)
        self.sidebar_btn.setChecked(show)
        self._update_toolbar_inset()
        self._save_sidebar_state()
        self._schedule()

    def _save_sidebar_state(self):
        """Remember whether the settings sidebar is shown and how wide it is."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        settings.setValue(self._SIDEBAR_VISIBLE_KEY, self.left_panel.isVisible())
        if self.left_panel.isVisible() and self.left_panel.width() > 0:
            settings.setValue(self._SIDEBAR_WIDTH_KEY, self.left_panel.width())

    def _restore_sidebar_state(self):
        """Apply the settings sidebar width and visibility chosen last time."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        try:
            width = int(settings.value(self._SIDEBAR_WIDTH_KEY, 360))
        except (TypeError, ValueError):
            width = 360
        visible = str(settings.value(self._SIDEBAR_VISIBLE_KEY, True)).lower() not in ("false", "0")
        total = sum(self._split.sizes()) or 1420
        self._split.setSizes([max(316, width), max(1, total - width)])
        self.left_panel.setVisible(visible)
        self.sidebar_btn.setChecked(visible)
        self._update_toolbar_inset()

    def _on_glass_active(self, inset):
        """Frosted backdrop is on: the settings sidebar runs up under the window buttons.

        The show/hide button moves into the title row, next to the window buttons.
        """
        self._glass_inset = inset
        self._sb_top.setFixedHeight(max(0, inset - 8))
        self.sketch.transparent_background = True
        self.sketch.update()
        if inset:
            size = 28
            self.sidebar_btn.setFixedSize(size, size)
            self.sidebar_btn.setIconSize(QSize(20, 20))
            self.sidebar_btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
            x, y = 78, max(0, (inset - size) // 2)
            geo = window_glass.window_buttons_geometry(self)
            if geo is not None:
                x = int(round(geo[0] + 12))
                y = max(0, int(round(geo[1] - size / 2)))
            self.sidebar_btn.setParent(self)
            self.sidebar_btn.move(x, y)
            self.sidebar_btn.show()
            self.sidebar_btn.raise_()
            self._sidebar_sep.hide()
            center = y + size / 2
            bar_h = self._toolbar.sizeHint().height()
            self._main_lo.setContentsMargins(8, max(0, int(round(center - bar_h / 2))), 8, 8)
        self._update_toolbar_inset()
        self._apply_theme()

    def eventFilter(self, obj, event):
        """Re-fit the toolbar whenever its width changes."""
        if obj is getattr(self, '_toolbar', None) and event.type() == QEvent.Resize:
            QTimer.singleShot(0, self, self._fit_toolbar)
        return super().eventFilter(obj, event)

    def _fit_toolbar(self):
        """Hide toolbar tools from the right when they do not fit, behind a » menu."""
        bar = getattr(self, '_toolbar_layout', None)
        if bar is None:
            return
        items = [w for w in self._overflow_items if w is not self.sidebar_btn]
        margins = bar.contentsMargins()
        spacing = bar.spacing()
        room = self._toolbar.width() - margins.left() - margins.right()
        room -= sum(w.sizeHint().width() + spacing for w in self._toolbar_right)
        room -= 12
        if self.sidebar_btn.parent() is self._toolbar:
            room -= self.sidebar_btn.sizeHint().width() + spacing
        total = sum(w.sizeHint().width() + spacing for w in items)
        hidden = []
        if total > room:
            room -= self._overflow_btn.sizeHint().width() + spacing
            used = 0
            for w in items:
                width = w.sizeHint().width() + spacing
                if hidden or used + width > room:
                    hidden.append(w)
                else:
                    used += width
        if self.data_type in hidden and self._quantity_label not in hidden:
            hidden.insert(0, self._quantity_label)
        visible = [w for w in items if w not in hidden]
        while hidden and visible and visible[-1].objectName() == 'fbSep':
            hidden.insert(0, visible.pop())
        for w in items:
            w.setVisible(w not in hidden)
        self._overflow_hidden = hidden
        self._overflow_btn.setVisible(bool(hidden))

    def _fill_overflow_menu(self):
        """List the tools that did not fit in the toolbar."""
        menu = self._overflow_menu
        menu.clear()
        for w in getattr(self, '_overflow_hidden', []):
            if isinstance(w, QToolButton):
                label = w.text() or w.toolTip().split('\n')[0].split(':')[0].split(' (')[0]
                if w.menu() is not None:
                    sub = menu.addMenu(w.icon(), label)
                    sub.addActions(w.menu().actions())
                else:
                    menu.addAction(w.icon(), label, w.click)
            elif isinstance(w, QComboBox):
                sub = menu.addMenu('Quantity')
                for i in range(w.count()):
                    act = sub.addAction(w.itemText(i), lambda i=i, box=w: box.setCurrentIndex(i))
                    act.setCheckable(True)
                    act.setChecked(i == w.currentIndex())
            elif w.objectName() == 'fbSep' and menu.actions():
                menu.addSeparator()

    def _update_toolbar_inset(self):
        """Keep the toolbar clear of the window buttons when the sidebar is hidden."""
        bar = getattr(self, '_toolbar_layout', None)
        if bar is None:
            return
        left = 6
        if getattr(self, '_glass_inset', 0) and not self.left_panel.isVisible():
            left = self.sidebar_btn.x() + self.sidebar_btn.width()
        bar.setContentsMargins(left, 4, 6, 4)
        QTimer.singleShot(0, self, self._fit_toolbar)
