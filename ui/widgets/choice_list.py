"""A list to choose several things from, each with its colour."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
)

from tools.theme import theme

COLOR = Qt.ItemDataRole.UserRole
"""Where an entry keeps its colour."""

PLAIN_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
"""Lets the user find ⁵⁶Fe by typing 56Fe."""

ROW, BOX, SWATCH = 30, 16, 14
"""Height of a row, and sides of its checkbox and of its colour, in pixels."""


def choice_qss(p):
    """Style of the cards, for the window that they are in.

    Args:
        p (Palette): Colours of the theme.

    Returns:
        str: The style sheet.
    """
    return f"""
        QFrame#choiceCard {{ background: {p.bg_secondary}; border: 1px solid {p.border_subtle};
                            border-radius: 10px; }}
        QLabel#choiceTitle {{ font-size: 13px; font-weight: 600; }}
        QLabel#choiceCount {{ color: {p.text_muted}; font-size: 11px; }}
        QToolButton#choiceLink {{ color: {p.accent}; border: none; padding: 2px 6px;
                                 font-weight: 600; }}
        QToolButton#choiceLink:hover {{ background: {p.bg_hover}; }}
        QListWidget#choiceRows {{ background: transparent; border: none; outline: none; }}
    """


def _is_chosen(index):
    """Whether the entry of a row is chosen. Qt gives the state as a number here."""
    return Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole)) == Qt.CheckState.Checked


class _Rows(QStyledItemDelegate):
    """Draws an entry: a checkbox, the name and its colour, and says when it is clicked."""

    color_wanted = Signal(object)
    colors_used = True
    colored = True

    def sizeHint(self, option, index):
        """Every row has the same height."""
        return QSize(80, ROW)

    @staticmethod
    def _parts(rect):
        """Where the checkbox, the name and the colour are in a row."""
        middle = rect.center().y()
        box = QRect(rect.left() + 10, middle - BOX // 2 + 1, BOX, BOX)
        swatch = QRect(rect.right() - 12 - SWATCH, middle - SWATCH // 2 + 1, SWATCH, SWATCH)
        text = QRect(box.right() + 10, rect.top(), swatch.left() - box.right() - 20, rect.height())
        return box, text, swatch

    def paint(self, painter, option, index):
        """Draw a row in the colours of the theme."""
        p = theme.palette
        chosen = _is_chosen(index)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        box, text, swatch = self._parts(option.rect)
        if not self.colored:
            text.setRight(option.rect.right() - 8)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if hovered or option.state & QStyle.StateFlag.State_HasFocus:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p.bg_hover))
            painter.drawRoundedRect(option.rect.adjusted(3, 1, -3, -1), 6, 6)

        painter.setPen(QPen(QColor(p.accent if chosen else p.text_muted), 1.2))
        painter.setBrush(QColor(p.accent) if chosen else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(box).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        if chosen:
            tick = QPainterPath()
            tick.moveTo(box.left() + 4, box.top() + 8.5)
            tick.lineTo(box.left() + 7, box.top() + 11.5)
            tick.lineTo(box.left() + 12, box.top() + 5)
            painter.setPen(QPen(QColor("#ffffff"), 1.8, c=Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(tick)

        painter.setPen(QColor(p.text_primary if chosen else p.text_secondary))
        name = option.fontMetrics.elidedText(index.data(), Qt.TextElideMode.ElideMiddle, text.width())
        painter.drawText(text, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)

        if not self.colored:
            painter.restore()
            return
        color = QColor(index.data(COLOR))
        painter.setPen(QPen(color, 1.4) if not self.colors_used else Qt.PenStyle.NoPen)
        painter.setBrush(color if self.colors_used else Qt.BrushStyle.NoBrush)
        painter.setOpacity(1.0 if chosen and self.colors_used else 0.45)
        painter.drawEllipse(QRectF(swatch))
        painter.restore()

    def editorEvent(self, event, model, option, index):
        """Choose an entry with a click or the space bar, or ask for another colour."""
        kind = event.type()
        if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            place = event.position().toPoint()
            if not option.rect.contains(place):
                return False
            if self.colored and self._parts(option.rect)[2].adjusted(-6, -6, 6, 6).contains(place):
                self.color_wanted.emit(index)
                return True
        elif not (kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Space):
            return kind == QEvent.Type.MouseButtonDblClick
        chosen = _is_chosen(index)
        return model.setData(index, Qt.CheckState.Unchecked if chosen else Qt.CheckState.Checked,
                             Qt.ItemDataRole.CheckStateRole)


class ChoiceList(QFrame):
    """A card with a list in which several entries can be chosen.

    It has a search field, buttons to choose all or none of what is shown, and
    says how many are chosen. A click on the colour of an entry changes it.

    Attributes:
        changed (Signal): Other entries are chosen, or a colour was changed.
    """

    changed = Signal()

    def __init__(self, title, search, parent=None, colored=True):
        """Build the list, still empty.

        Args:
            title (str): Heading of the card.
            search (str): Hint in the search field.
            parent (QWidget | None): Optional parent widget.
            colored (bool): Each entry has a colour that the user can change.
        """
        super().__init__(parent)
        self.setObjectName("choiceCard")
        self._title = QLabel(title)
        self._title.setObjectName("choiceTitle")
        self._count = QLabel()
        self._count.setObjectName("choiceCount")
        self.all_button, self.none_button = QToolButton(), QToolButton()
        for button, text, tip, chosen in (
                (self.all_button, "All", "Choose everything that is shown", True),
                (self.none_button, "None", "Choose nothing of what is shown", False)):
            button.setText(text)
            button.setToolTip(tip)
            button.setObjectName("choiceLink")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, on=chosen: self.choose_shown(on))
        self.search = QLineEdit()
        self.search.setPlaceholderText(search)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._show_matches)
        self.list = QListWidget()
        self.list.setObjectName("choiceRows")
        self.list.setMouseTracking(True)
        self.list.setUniformItemSizes(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self._rows = _Rows(self.list)
        self._rows.colored = colored
        self._rows.color_wanted.connect(self._ask_color)
        self.list.setItemDelegate(self._rows)
        self.list.itemChanged.connect(self._tell)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self._title)
        head.addWidget(self._count)
        head.addStretch()
        head.addWidget(self.all_button)
        head.addWidget(self.none_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)
        layout.addLayout(head)
        layout.addWidget(self.search)
        layout.addWidget(self.list, 1)
        self._tell()

    def fill(self, entries):
        """List entries instead of those that are there.

        Args:
            entries (Iterable[tuple[str, str, bool]]): Name, colour such as
                ``"#1f77b4"``, and whether it is chosen.
        """
        self.list.blockSignals(True)
        self.list.clear()
        for name, color, chosen in entries:
            item = QListWidgetItem(name, self.list)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
                          | Qt.ItemFlag.ItemIsSelectable)
            item.setCheckState(Qt.CheckState.Checked if chosen else Qt.CheckState.Unchecked)
            item.setData(COLOR, color)
            item.setToolTip(name)
        self.list.blockSignals(False)
        self._show_matches()
        self._tell()

    def showEvent(self, event):
        """Start with the first chosen entry in sight."""
        super().showEvent(event)
        first = next((item for item in self._items()
                      if item.checkState() == Qt.CheckState.Checked), None)
        if first is not None:
            self.list.scrollToItem(first, QListWidget.ScrollHint.PositionAtCenter)

    def _items(self):
        return [self.list.item(row) for row in range(self.list.count())]

    def chosen(self):
        """The entries that are chosen, in their order.

        Returns:
            list[tuple[str, str]]: Name and colour of each.
        """
        return [(item.text(), item.data(COLOR)) for item in self._items()
                if item.checkState() == Qt.CheckState.Checked]

    def colors(self):
        """The colour of every entry, chosen or not.

        Returns:
            dict[str, str]: Colour by name.
        """
        return {item.text(): item.data(COLOR) for item in self._items()}

    def choose(self, names):
        """Choose these entries and no others.

        Args:
            names (Iterable[str]): Their names.
        """
        names = set(names)
        self._set({item.text(): item.text() in names for item in self._items()})

    def choose_shown(self, on):
        """Choose everything that the search leaves in the list, or nothing of it.

        Args:
            on (bool): Whether they are chosen.
        """
        self._set({item.text(): on for item in self._items() if not item.isHidden()})

    def _set(self, wanted):
        self.list.blockSignals(True)
        for item in self._items():
            if item.text() in wanted:
                item.setCheckState(Qt.CheckState.Checked if wanted[item.text()]
                                   else Qt.CheckState.Unchecked)
        self.list.blockSignals(False)
        self.list.viewport().update()
        self._tell()

    def use_colors(self, used):
        """Show whether the colours of this list are those of the plot.

        Args:
            used (bool): False draws them as empty circles.
        """
        if used != self._rows.colors_used:
            self._rows.colors_used = used
            self.list.viewport().update()

    def _show_matches(self):
        """Leave only the entries in the list that contain the typed text."""
        text = self.search.text().strip().lower()
        for item in self._items():
            name = item.text().lower()
            item.setHidden(text not in name and text not in name.translate(PLAIN_DIGITS))

    def _tell(self, *_):
        self._count.setText(f"{len(self.chosen())} of {self.list.count()}")
        self.changed.emit()

    def _ask_color(self, index):
        """Let the user choose another colour for an entry."""
        item = self.list.itemFromIndex(index)
        color = QColorDialog.getColor(QColor(item.data(COLOR)), self, f"Color of {item.text()}")
        if color.isValid():
            item.setData(COLOR, color.name())
