"""Notes on the canvas."""

import qtawesome as qta
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QGraphicsItem, QGraphicsWidget, QMenu

from results.canvas.style import DS, menu_style
from tools.theme import theme as _app_theme

EMPTY = "Double-click to edit…"
"""What stands in a new note."""


class StickyNoteItem(QGraphicsWidget):
    """A movable, editable sticky note with color, font-size and transparency support.
    Right-click empty canvas → Add Note. Double-click to edit."""
    MIN_W, MIN_H = 160, 80

    COLOR_PRESETS = [
        ("Yellow",  "#FFF8DC", "#3D3000", "#E6B800"),
        ("Blue",    "#DBEAFE", "#1E3A5F", "#3B82F6"),
        ("Green",   "#DCFCE7", "#052E16", "#22C55E"),
        ("Pink",    "#FCE7F3", "#4A0020", "#EC4899"),
        ("Purple",  "#EDE9FE", "#2E1065", "#A855F7"),
        ("Orange",  "#FFEDD5", "#431407", "#F97316"),
        ("White",   "#FFFFFF", "#334155", "#94A3B8"),
    ]

    def __init__(self, text=EMPTY, parent=None):
        super().__init__(parent)
        self._text = text
        self._color_index = 0
        self._font_size = DS.FONT_SMALL
        self._transparent = False
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self._hovered = False
        self.resize(self.MIN_W, self.MIN_H)

    # ── helpers ────────────────────────────────────────────────────────────
    def _current_colors(self):
        """Return (bg_color, border_color, text_color) based on current settings."""
        _, light_bg, dark_bg, border_hex = self.COLOR_PRESETS[self._color_index]
        if self._transparent:
            bg = QColor(0, 0, 0, 0)
        else:
            bg = QColor(light_bg) if not _app_theme.is_dark else QColor(dark_bg)
        border = QColor(border_hex)
        if self.isSelected() or self._hovered:
            border = border.lighter(130)
        empty = self._text == EMPTY
        return bg, border, QColor(_app_theme.palette.text_secondary if empty else _app_theme.palette.text_primary)

    def boundingRect(self):
        m = 6
        return QRectF(-m, -m, self.size().width() + 2*m, self.size().height() + 2*m)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.size().width(), self.size().height()
        body = QRectF(0, 0, w, h)
        bg, border_col, txt_col = self._current_colors()

        if not self._transparent:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 25))
            painter.drawRoundedRect(body.adjusted(3, 4, 3, 4), 6, 6)

        painter.setBrush(bg)
        pen_width = 2.0 if (self.isSelected() or self._hovered) else 1.5
        painter.setPen(QPen(border_col, pen_width))
        painter.drawRoundedRect(body, 6, 6)

        if not self._transparent:
            fold = 14
            fold_path = QPainterPath()
            fold_path.moveTo(w - fold, 0)
            fold_path.lineTo(w, fold)
            fold_path.lineTo(w - fold, fold)
            fold_path.closeSubpath()
            painter.setBrush(border_col.darker(115))
            painter.setPen(Qt.NoPen)
            painter.drawPath(fold_path)

        painter.setPen(txt_col)
        f = QFont(DS.FONT_FAMILY, self._font_size)
        painter.setFont(f)
        right_margin = -18 if not self._transparent else -8
        painter.drawText(body.adjusted(8, 8, right_margin, -6),
                         Qt.AlignTop | Qt.AlignLeft | Qt.TextWordWrap, self._text)

    def hoverEnterEvent(self, event):
        self._hovered = True; self.update(); super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False; self.update(); super().hoverLeaveEvent(event)

    def mouseDoubleClickEvent(self, event):
        from PySide6.QtWidgets import QInputDialog
        parent_widget = None
        if self.scene() and self.scene().views():
            parent_widget = self.scene().views()[0]
        text, ok = QInputDialog.getMultiLineText(
            parent_widget, "Edit Note", "Note text:", self._text
        )
        if ok:
            self._text = text
            fm = QFontMetrics(QFont(DS.FONT_FAMILY, self._font_size))
            lines = max(2, text.count("\n") + 1 + sum(len(ln) // 18 for ln in text.split("\n")))
            self.resize(self.size().width(), max(self.MIN_H, 16 + lines * (fm.height() + 2)))
            self.update()
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self._show_context_menu(event.screenPos())
            return
        if event.button() == Qt.LeftButton:
            if self.scene() and not self.isSelected():
                self.scene().clearSelection()
            self.setSelected(True)
        super().mousePressEvent(event)

    def _show_context_menu(self, global_pos):
        menu = QMenu()
        menu.setStyleSheet(menu_style())

        # ── Color submenu ──────────────────────────────────────────────────
        color_menu = menu.addMenu(
            qta.icon('fa6s.palette', color=DS.ACCENT), "  Note Color")
        color_menu.setStyleSheet(menu_style())
        for i, (name, light_bg, dark_bg, border) in enumerate(self.COLOR_PRESETS):
            act = color_menu.addAction(name)
            preview = QColor(light_bg) if not _app_theme.is_dark else QColor(dark_bg)
            px = QPixmap(14, 14)
            px.fill(preview)
            act.setIcon(QIcon(px))
            if i == self._color_index:
                act.setText(f"✓  {name}")
            act.setData(i)
            act.triggered.connect(lambda checked=False, idx=i: self._set_color(idx))

        # ── Font size submenu ──────────────────────────────────────────────
        size_menu = menu.addMenu(
            qta.icon('fa6s.text-height', color=DS.ACCENT), "  Text Size")
        size_menu.setStyleSheet(menu_style())
        for size, label in [(8, "Tiny (8)"), (9, "Small (9)"), (10, "Normal (10)"),
                             (12, "Medium (12)"), (14, "Large (14)"), (16, "XL (16)")]:
            act = size_menu.addAction(f"✓  {label}" if size == self._font_size else f"   {label}")
            act.triggered.connect(lambda checked=False, s=size: self._set_font_size(s))

        menu.addSeparator()

        # ── Transparency toggle ────────────────────────────────────────────
        trans_icon = 'fa6s.eye-slash' if self._transparent else 'fa6s.eye'
        trans_label = "  Make Opaque" if self._transparent else "  Make Transparent"
        trans_act = menu.addAction(qta.icon(trans_icon, color=DS.CYAN), trans_label)
        trans_act.triggered.connect(self._toggle_transparent)

        menu.addSeparator()
        del_act = menu.addAction(qta.icon("fa6s.trash-can", color=DS.ERROR), "  Delete Note")
        del_act.triggered.connect(self._delete_self)
        menu.exec(global_pos)

    def _set_color(self, index):
        self._color_index = index
        self.update()

    def _set_font_size(self, size):
        self._font_size = size
        fm = QFontMetrics(QFont(DS.FONT_FAMILY, size))
        lines = max(2, self._text.count("\n") + 1 +
                    sum(len(ln) // 18 for ln in self._text.split("\n")))
        self.resize(self.size().width(), max(self.MIN_H, 16 + lines * (fm.height() + 2)))
        self.update()

    def _toggle_transparent(self):
        self._transparent = not self._transparent
        self.update()

    def _delete_self(self):
        if self.scene():
            self.scene().removeItem(self)
