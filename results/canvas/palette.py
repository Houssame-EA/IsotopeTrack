"""The list of nodes on the left of the canvas."""

import qtawesome as qta
from PySide6.QtCore import QMimeData, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QCursor, QDrag, QPainter
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from results.canvas.actions import log_action
from results.canvas.style import DS, keys
from results.figures.catalog import FIGURES
from tools.theme import theme as _app_theme


class DraggableNodeButton(QPushButton):
    """A kind of node in the palette, which can be dragged on the canvas.

    Attributes:
        dragged (str | None): The kind of node that is being dragged, for all buttons.
    """

    dragged = None

    def __init__(self, text, node_type, icon_name=None, color=None):
        super().__init__(text)
        self.node_type = node_type
        self._full_text = text
        self._icon_name = icon_name
        self._color = color or DS.ACCENT
        self.setMinimumHeight(34)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setCursor(QCursor(Qt.OpenHandCursor))
        self.setToolTip(text)
        self._refresh_style()
        _app_theme.themeChanged.connect(self._refresh_style)

    def natural_width(self):
        """Width the button needs to show its whole name, icon and padding."""
        shown = self.text()
        self.setText(self._full_text)
        width = super().sizeHint().width()
        self.setText(shown)
        return width

    def resizeEvent(self, event):
        """Shorten the name with an ellipsis when the palette is too narrow for it."""
        super().resizeEvent(event)
        icon = self.iconSize().width() + 8 if self._icon_name else 0
        room = max(0, self.width() - icon - 26)
        text = self.fontMetrics().elidedText(self._full_text, Qt.ElideRight, room)
        if text != self.text():
            self.setText(text)

    def _refresh_style(self):
        p = _app_theme.palette
        if self._icon_name:
            self.setIcon(qta.icon(self._icon_name, color=self._color))
        self.setStyleSheet(f"""
            QPushButton {{
                background: {p.bg_tertiary};
                color: {p.text_primary};
                border: 1px solid {p.border};
                border-radius: 8px;
                padding: 7px 10px;
                text-align: left;
                font-size: 12px;
                font-weight: 500;
                font-family: '{DS.FONT_FAMILY}';
            }}
            QPushButton:hover {{
                background: {p.accent_soft};
                border-color: {p.accent};
                color: {p.accent};
            }}
        """)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            log_action('CLICK',
                           f'Dragged node from palette: {self.text().strip()}',
                           {'node_type': self.node_type})
            self._drag = QDrag(self)
            self._mime = QMimeData()
            self._mime.setText(self.node_type)
            self._drag.setMimeData(self._mime)
            px = self.grab()
            self._drag.setPixmap(px)
            self._drag.setHotSpot(QPoint(px.width()//2, px.height()//2))
            DraggableNodeButton.dragged = self.node_type
            try:
                self._drag.exec_(Qt.CopyAction)
            finally:
                DraggableNodeButton.dragged = None
        super().mousePressEvent(event)


class _CollapsibleGroup(QWidget):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self._expanded = True
        self._title = title.replace("&", "&&")
        self._btn = QPushButton(f"  ▾  {self._title}")
        self._btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._btn.clicked.connect(self.toggle)
        self._container = QWidget()
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4)

        vl = QVBoxLayout(self)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)
        vl.addWidget(self._btn)
        vl.addWidget(self._container)

        self._apply_theme()
        _app_theme.themeChanged.connect(self._apply_theme)

    def _apply_theme(self):
        p = _app_theme.palette
        self._btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {p.text_secondary};
                border: none;
                text-align: left;
                font-weight: 700;
                font-size: 11px;
                padding: 6px 4px;
                font-family: '{DS.FONT_FAMILY}';
            }}
            QPushButton:hover {{ color: {p.accent}; }}
        """)

    def addWidget(self, w):
        self._layout.addWidget(w)

    def toggle(self):
        self._expanded = not self._expanded
        self._container.setVisible(self._expanded)
        arrow = "▾" if self._expanded else "▸"
        self._btn.setText(f"  {arrow}  {self._title}")


class PaletteGrip(QWidget):
    """Thin handle on the right edge of the canvas node list; drag it to resize."""

    def __init__(self, dialog):
        super().__init__()
        self._dialog = dialog
        self._start_x = None
        self._start_w = 0
        self._hover = False
        self.setFixedWidth(6)
        self.setCursor(Qt.SizeHorCursor)
        self.setToolTip("Drag to resize the node list")

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        if not (self._hover or self._start_x is not None):
            return
        painter = QPainter(self)
        painter.fillRect(QRect(2, 0, 2, self.height()), QColor(_app_theme.palette.accent))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_x = event.globalPosition().x()
            self._start_w = self._dialog._palette_frame.width()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._start_x is not None:
            delta = event.globalPosition().x() - self._start_x
            target = self._start_w + delta
            if target < self._dialog._PALETTE_MIN - self._dialog._PALETTE_CLOSE_PULL:
                self._start_x = None
                self._dialog._save_palette_width()
                self._dialog._toggle_palette()
            else:
                self._dialog._set_palette_width(target)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self._start_x is not None:
            self._start_x = None
            self._dialog._save_palette_width()
            self.update()
            event.accept()


def palette_groups():
    """Node list shown in the palette and in the canvas right-click menu.

    Returns:
        list[tuple[str, list[tuple[str, str, str, str]]]]: Group title and its
        ``(label, node type, icon, colour)`` entries.
    """
    return [
        ("DATA PROCESSING", [
            ("Single Sample",    "sample_selector",          'fa6s.flask',           DS.INDIGO),
            ("Multiple Sample",  "multiple_sample_selector", 'fa6s.flask-vial',      DS.PURPLE),
            ("Batch Windows",    "batch_sample_selector",    'fa6s.window-restore',  DS.TEAL),
            ("Particle Filter",  "particle_filter",          'fa6s.filter',          DS.TEAL),
            ("Particle Classifier", "particle_classifier",   'fa6s.tags',            DS.INDIGO),
        ]),
        ("VISUALIZATION", [
            (figure.name, kind, figure.icon, figure.colors[0]) for kind, figure in FIGURES.items()
        ]),
        ("AI & ANALYTICS", [
            ("AI Data Assistant", "ai_assistant", 'fa6s.wand-magic-sparkles', DS.PINK),
        ]),
    ]


class NodePalette(QWidget):

    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self._all_buttons = []
        self._setup()

    def _setup(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._apply_palette_theme()
        _app_theme.themeChanged.connect(self._apply_palette_theme)

        self.search = QLineEdit()
        self.search.setPlaceholderText("  🔍  Search nodes…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        root.addWidget(self.search)
        self._apply_palette_theme()  

        self._scroll_area = QScrollArea()
        scroll = self._scroll_area
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(10, 4, 10, 10)
        cl.setSpacing(4)

        # ── Data Processing ────────────────────────────────────────────────
        for title, entries in palette_groups():
            group = _CollapsibleGroup(title)
            for txt, ntype, icon, color in entries:
                b = DraggableNodeButton(txt, ntype, icon, color)
                group.addWidget(b)
                self._all_buttons.append((b, txt))
            cl.addWidget(group)

        cl.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll)

        rows = ((("Ctrl+C", "duplicate"), ("Ctrl+Z", "undo")), (("Ctrl+L", "arrange"), ("Del", "delete")))
        self._hint_label = QLabel("Drag a node onto the canvas<table>" + "".join(
            "<tr>" + "".join(f"<td><b>{keys(key)}</b>&nbsp;</td><td>{does}&nbsp;&nbsp;&nbsp;</td>" for key, does in row)
            + "</tr>" for row in rows) + "</table>")
        hint = self._hint_label
        hint.setWordWrap(True)
        root.addWidget(hint)
        self._apply_palette_theme()

    def set_glass(self, on):
        """Paint the palette transparent so the frosted column behind it shows."""
        self._glass = bool(on)
        self._apply_palette_theme()

    def _apply_palette_theme(self):
        p = _app_theme.palette
        glass = getattr(self, '_glass', False)
        self.setStyleSheet("background: transparent;" if glass else f"background: {p.bg_secondary};")
        if hasattr(self, 'search'):
            self.search.setStyleSheet(f"""
                QLineEdit {{
                    background: {p.bg_tertiary};
                    color: {p.text_primary};
                    border: 1px solid {p.border};
                    border-radius: 7px;
                    padding: 4px 10px;
                    margin: 6px 16px 6px 10px;
                    font-size: 12px;
                }}
                QLineEdit:focus {{ border: 2px solid {p.accent}; }}
            """)
        if hasattr(self, '_scroll_area'):
            self._scroll_area.setStyleSheet(f"""
                QScrollArea {{ border: none; background: transparent; }}
                QScrollBar:vertical {{
                    background: transparent; width: 6px; border-radius: 3px;
                }}
                QScrollBar::handle:vertical {{
                    background: {p.border}; border-radius: 3px; min-height: 20px;
                }}
                QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            """)
        if hasattr(self, '_hint_label'):
            hint_bg = "transparent" if glass else p.bg_primary
            self._hint_label.setStyleSheet(
                f"color: {p.text_muted}; font-size: 10px;"
                f" padding: 8px 12px; background: {hint_bg};"
                f" border-top: 1px solid {p.border};"
            )
    def required_width(self):
        """Palette width at which every node name and group title is fully visible."""
        widest = max([b.natural_width() for b, _ in self._all_buttons] or [160])
        return widest + 20 + 10

    def _filter(self, text):
        q = text.lower()
        for btn, name in self._all_buttons:
            btn.setVisible(q in name.lower())
