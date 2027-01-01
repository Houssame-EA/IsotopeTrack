"""The look that the windows of the Tools share: a title, cards, and the buttons at the bottom."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableView,
    QVBoxLayout,
)

from tools.theme import app_qss, theme
from widget.color_picker import pick_color_hex


def page_qss(p):
    """Style of a window made of cards.

    Args:
        p (Palette): Colours of the theme.

    Returns:
        str: The style sheet.
    """
    return app_qss(p) + f"""
        QDialog#pageWindow {{ background: {p.bg_primary}; }}
        QDialog#pageWindow QLabel {{ background: transparent; font-size: 13px; color: {p.text_primary}; }}
        QDialog#pageWindow QLabel#pageTitle {{ font-size: 17px; font-weight: 600; }}
        QDialog#pageWindow QLabel#pageAbout {{ font-size: 12px; color: {p.text_secondary}; }}
        QDialog#pageWindow QLabel#cardTitle {{ font-size: 13px; font-weight: 600; }}
        QDialog#pageWindow QLabel#cardNote {{ font-size: 11px; color: {p.text_muted}; }}
        QDialog#pageWindow QLabel#pageNote {{ background: {p.accent_soft}; border: 1px solid {p.accent};
            border-radius: 4px; padding: 8px 12px; font-size: 12px; }}
        QFrame#pageCard {{ background: {p.bg_secondary}; border: 1px solid {p.border_subtle}; border-radius: 10px; }}
        QScrollArea#pageScroll, QWidget#pageInside {{ background: transparent; border: none; }}
        QFrame#pageLine {{ background: {p.border_subtle}; border: none; max-height: 1px; min-height: 1px; }}
        QTableView#pageTable {{ background: transparent; border: none; outline: none; font-size: 12px; color: {p.text_primary};
            alternate-background-color: {p.bg_primary}; selection-background-color: {p.accent_soft};
            selection-color: {p.text_primary}; gridline-color: {p.border_subtle}; }}
        QTableView#pageTable::item {{ padding: 0 8px; border: none; }}
        QTableView#pageTable::item:selected {{ background: {p.accent_soft}; color: {p.text_primary}; }}
        QTableView#pageTable QHeaderView {{ background: transparent; border: none; }}
        QTableView#pageTable QHeaderView::section {{ background: {p.bg_secondary}; color: {p.text_muted}; border: none;
            border-bottom: 1px solid {p.border}; padding: 6px 8px; font-size: 11px; font-weight: 600; }}
        QTableView#pageTable QTableCornerButton::section {{ background: transparent; border: none; }}
        QPushButton#linkBtn {{ background: transparent; border: none; color: {p.accent}; padding: 2px 4px;
            font-weight: 500; min-width: 0; }}
        QPushButton#linkBtn:hover {{ text-decoration: underline; }}
        QPushButton#linkBtn:disabled {{ color: {p.text_muted}; }}
        QToolButton#pageToggle {{ background: {p.bg_primary}; color: {p.text_primary}; border: 1px solid {p.border};
            border-radius: 5px; min-width: 28px; max-width: 28px; min-height: 26px; padding: 0; font-size: 13px; }}
        QToolButton#pageToggle:hover {{ border-color: {p.accent}; }}
        QToolButton#pageToggle:checked {{ background: {p.accent}; color: {p.text_inverse}; border-color: {p.accent}; }}
    """


class PageWindow(QDialog):
    """A window with a title and cards. It follows the theme until it is released.

    Attributes:
        page (QVBoxLayout): Where the cards go, from top to bottom.
    """

    def __init__(self, title, about="", parent=None):
        """Build the window, still without cards.

        Args:
            title (str): Its name.
            about (str): What the user can do in it, in a sentence.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__(parent)
        self.setObjectName("pageWindow")
        self.setWindowTitle(title)
        self.page = QVBoxLayout(self)
        self.page.setContentsMargins(20, 16, 20, 14)
        self.page.setSpacing(10)
        self.page.addWidget(label(title, "pageTitle"))
        if about:
            self.page.addWidget(label(about, "pageAbout", wrap=True))
        self._theme_disconnect = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_disconnect())
        self.apply_theme()

    def apply_theme(self, *_):
        """Use the colours of the current theme."""
        self.setStyleSheet(page_qss(theme.palette))

    def add_card(self, title="", stretch=0):
        """Add a card at the bottom.

        Args:
            title (str): Its title.
            stretch (int): How much of the free height it takes.

        Returns:
            QVBoxLayout: What is in it.
        """
        card, inside = make_card(title)
        self.page.addWidget(card, stretch)
        return inside

    def add_buttons(self, left, right):
        """Add the buttons at the bottom of the window.

        On macOS a tick box asks for less room than its text needs, so the next one covered its end.

        Args:
            left (Iterable[QWidget]): Those that are used less, on the left.
            right (Iterable[QWidget]): Those that end the work, the main one last.
        """
        row = QHBoxLayout()
        row.setSpacing(8)
        for widget in left:
            widget.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
            row.addWidget(widget)
        row.addStretch(1)
        for widget in right:
            row.addWidget(widget)
        self.page.addLayout(row)


def label(text, look="", wrap=False):
    """A text.

    Args:
        text (str): What it says.
        look (str): One of the names in :func:`page_qss`, such as ``"cardNote"``.
        wrap (bool): It goes over several lines when it is long.

    Returns:
        QLabel: The text.
    """
    made = QLabel(text)
    made.setObjectName(look)
    made.setWordWrap(wrap)
    return made


def make_card(title=""):
    """A frame with a title.

    Args:
        title (str): The title, empty for none.

    Returns:
        tuple[QFrame, QVBoxLayout]: The frame and what is in it.
    """
    card = QFrame()
    card.setObjectName("pageCard")
    inside = QVBoxLayout(card)
    inside.setContentsMargins(14, 10, 14, 12)
    inside.setSpacing(8)
    if title:
        inside.addWidget(label(title, "cardTitle"))
    return card, inside


def button(text, clicked, look="", tip=""):
    """A button that is not pressed by Enter in a field next to it.

    Args:
        text (str): Its text.
        clicked (callable): Called without arguments when it is clicked.
        look (str): ``"primaryBtn"`` for the main one of a window,
            ``"linkBtn"`` for a small one.
        tip (str): What it does, shown under the mouse.

    Returns:
        QPushButton: The button.
    """
    made = QPushButton(text)
    made.setObjectName(look)
    made.setToolTip(tip)
    made.setAutoDefault(False)
    made.clicked.connect(lambda: clicked())
    return made


def set_up_table(table, widths, stretched=None, row_height=30):
    """Give a table the look of the cards.

    Args:
        table (QTableView): The table, with its model or columns.
        widths (Iterable[int]): Width of each column.
        stretched (int | None): The column that takes the rest of the width.
        row_height (int): Height of a row.
    """
    table.setObjectName("pageTable")
    table.setShowGrid(False)
    table.setMouseTracking(True)
    table.setHorizontalScrollMode(QTableView.ScrollMode.ScrollPerPixel)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(row_height)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for column, width in enumerate(widths):
        table.setColumnWidth(column, width)
    if stretched is not None:
        header.setSectionResizeMode(stretched, QHeaderView.ResizeMode.Stretch)


class ColorField(QAbstractButton):
    """Shows a colour and lets the user choose another one with a click."""

    picked = Signal(str)

    def __init__(self, color="#000000", title="Choose Color"):
        """Show a colour.

        Args:
            color (str): The colour.
            title (str): Title of the window in which another one is chosen.
        """
        super().__init__()
        self._title = title
        self._color = QColor(color)
        self.setFixedSize(38, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(title)
        self.clicked.connect(self._choose)

    @property
    def color(self):
        """str: The colour that is shown."""
        return self._color.name()

    def show_color(self, color):
        """Show another colour, without saying that the user picked it."""
        self._color = QColor(color)
        self.update()

    def _choose(self):
        chosen = pick_color_hex(self.color, owner=self, title=self._title)
        if chosen:
            self.show_color(chosen)
            self.picked.emit(chosen)

    def paintEvent(self, event):
        """Draw the colour as a rounded box."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.palette
        painter.setPen(QPen(QColor(p.accent if self.underMouse() or self.hasFocus() else p.border), 1))
        painter.setBrush(self._color)
        painter.setOpacity(1.0 if self.isEnabled() else 0.35)
        painter.drawRoundedRect(self.rect().toRectF().adjusted(0.5, 1.5, -0.5, -1.5), 5, 5)

    def enterEvent(self, event):
        """Light up under the mouse."""
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        """Become normal again."""
        super().leaveEvent(event)
        self.update()
