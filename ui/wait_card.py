"""What the user sees while the app works: a card on the locked window.

:class:`WaitCover` darkens a locked window and shows how far the work is. For
work that lets the user prepare a calibration meanwhile, its card has a button
for each window that stays free, and :class:`WaitStrip` shows the same
progress at the bottom of those windows. :mod:`ui.busy_lock` puts both on the
windows and keeps them up to date.
"""

from typing import NamedTuple

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tools.theme import progress_bar_qss, theme

NOTE = "Please wait. The window is locked until this is finished."
BESIDE_OFFER = "While you wait, you can already prepare the calibration:"
BESIDE_NOTE = "The rest of the window is locked until this is finished."
STRIP_NOTE = "You can work here meanwhile"
STRIP_DONE = "Finished. Go back to the main window to continue."
CARD_WIDTH = 480
STRIP_TEXT_WIDTH = 210


class Beside(NamedTuple):
    """A window the user may use while the main window is locked."""

    label: str
    """Text of its button on the card."""
    opens: str
    """Method of the main window that opens it."""
    window: str
    """Attribute of the main window that holds it, None before it was opened."""


def _bar():
    """A bar that looks like the one at the bottom right of the main window."""
    bar = QProgressBar()
    bar.setFixedHeight(16)
    bar.setFormat("%p%")
    bar.setStyleSheet(progress_bar_qss(theme.palette))
    return bar


class WaitCover(QWidget):
    """Dims one window and shows the "please wait" card in the middle of it.

    The card is filled before it shows, and then painted as a whole. A bar
    paints itself at once when its value changes, so on a card that still
    waits to be painted the title and the bar would show up alone for a
    moment, without the card around them.

    Args:
        window (QWidget): Window to cover.
        state (tuple): Title, text and percent, see :meth:`set_state`.
        beside (tuple[Beside]): Windows the user may open from the card.
    """

    def __init__(self, window, state, beside=()):
        super().__init__(window)
        p = theme.palette
        self._shade = QColor(0, 0, 0, 110 if theme.is_dark else 80)
        self.card = QFrame(self)
        self.card.setObjectName("waitCard")
        self.card.setFixedWidth(CARD_WIDTH)
        self.card.setStyleSheet(f"""
            QFrame#waitCard {{ background: {p.bg_secondary};
                border: 1px solid {p.border_strong}; border-radius: 12px; }}
            QLabel {{ background: transparent; color: {p.text_primary}; }}
            QPushButton {{ background: {p.accent_soft}; color: {p.text_primary};
                border: 1px solid {p.accent}; border-radius: 6px;
                padding: 7px 12px; font-size: 13px; font-weight: 600; }}
            QPushButton:hover {{ background: {p.accent}; color: {p.text_inverse}; }}
            QPushButton:pressed {{ background: {p.accent_pressed}; color: {p.text_inverse}; }}""")

        self.title = QLabel()
        self.title.setStyleSheet("font-size: 17px; font-weight: 600;")
        self.detail = QLabel()
        self.detail.setStyleSheet(f"font-size: 13px; color: {p.text_secondary};")
        self.detail.setMinimumHeight(18)
        self.bar = _bar()
        note = QLabel(BESIDE_NOTE if beside else NOTE)
        note.setStyleSheet(f"font-size: 12px; color: {p.text_muted};")
        self.buttons = [self._button(entry) for entry in beside]

        rows = QVBoxLayout(self.card)
        rows.setContentsMargins(28, 22, 28, 22)
        rows.setSpacing(10)
        rows.addWidget(self.title)
        rows.addWidget(self.detail)
        rows.addWidget(self.bar)
        if self.buttons:
            offer = QLabel(BESIDE_OFFER)
            offer.setStyleSheet(f"font-size: 13px; color: {p.text_primary};")
            side_by_side = QHBoxLayout()
            side_by_side.setSpacing(12)
            for button in self.buttons:
                side_by_side.addWidget(button)
            rows.addSpacing(4)
            rows.addWidget(offer)
            rows.addLayout(side_by_side)
        rows.addWidget(note)

        self.ensurePolished()
        self._place()
        self.set_state(*state)
        window.installEventFilter(self)
        self.show()
        self.raise_()
        self.update()

    def _button(self, entry):
        """A button that opens one of the windows that stay free."""
        button = QPushButton(entry.label)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda *_: getattr(self.parentWidget(), entry.opens)())
        return button

    def set_state(self, title, text, percent):
        """Update the card.

        Args:
            title (str): Name of the job.
            text (str): What it is doing now.
            percent (int | None): How far it is, None hides the bar.
        """
        self.title.setText(title)
        room = CARD_WIDTH - 60
        line = " ".join(text.split())
        self.detail.setText(self.detail.fontMetrics().elidedText(
            line, Qt.TextElideMode.ElideMiddle, room))
        self.set_percent(percent)
        self._center()

    def set_percent(self, percent):
        """Move only the bar; see :meth:`set_state`."""
        if percent is not None:
            self.bar.setValue(percent)
        self.bar.setVisible(percent is not None)

    def remove(self):
        """Take the cover off its window."""
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def _place(self):
        self.setGeometry(self.parentWidget().rect())
        self._center()

    def _center(self):
        self.card.adjustSize()
        self.card.move((self.width() - self.card.width()) // 2,
                       (self.height() - self.card.height()) // 2)
        self.card.setVisible(self.width() > self.card.width()
                             and self.height() > self.card.height())

    def eventFilter(self, obj, event):
        """Follow the size of the window."""
        if event.type() == QEvent.Type.Resize and obj is self.parentWidget():
            self._place()
        return False

    def paintEvent(self, event):
        """Darken the window."""
        painter = QPainter(self)
        painter.fillRect(event.rect(), self._shade)


class WaitStrip(QFrame):
    """One line at the bottom of a free window that shows how far the work is.

    Args:
        window (QWidget): Window to put it in, below what the window shows.
    """

    def __init__(self, window):
        super().__init__(window)
        self.setObjectName("waitStrip")
        self.title = QLabel()
        self.detail = QLabel()
        self.detail.setFixedWidth(STRIP_TEXT_WIDTH)
        self.bar = _bar()
        self.bar.setFixedWidth(200)
        self.note = QLabel()
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 5, 14, 5)
        row.setSpacing(12)
        for part in (self.title, self.detail, self.bar, self.note):
            row.addWidget(part, 0, Qt.AlignmentFlag.AlignVCenter)
        self._restyle()
        self._forget_theme = theme.connect_theme(self._restyle)
        window.installEventFilter(self)
        layout = (window.centralWidget() if isinstance(window, QMainWindow) else window).layout()
        layout.addWidget(self, 0, Qt.AlignmentFlag.AlignHCenter)
        self.show()
        self.running = True

    def _restyle(self, *_):
        p = theme.palette
        self.setStyleSheet(f"""
            QFrame#waitStrip {{ background: {p.bg_secondary};
                border: 1px solid {p.border_strong}; border-radius: 8px;
                margin-bottom: 6px; }}
            QLabel {{ background: transparent; border: none; font-size: 12px;
                color: {p.text_secondary}; }}""")
        self.bar.setStyleSheet(progress_bar_qss(p))
        self.title.setStyleSheet(f"font-weight: 600; color: {p.text_primary};")
        self.note.setStyleSheet(f"color: {p.text_muted};")

    def set_state(self, title, text, percent):
        """Show how far the work is; see :meth:`WaitCover.set_state`."""
        self.running = True
        self.title.setText(title)
        line = " ".join(text.split())
        self.detail.setText(self.detail.fontMetrics().elidedText(
            line, Qt.TextElideMode.ElideMiddle, STRIP_TEXT_WIDTH - 4))
        self.note.setText(STRIP_NOTE)
        self.detail.show()
        self.set_percent(percent)

    def set_percent(self, percent):
        """Move only the bar; see :meth:`WaitCover.set_state`."""
        self.bar.setVisible(percent is not None)
        if percent is not None:
            self.bar.setValue(percent)

    def set_done(self):
        """Say that the work is finished, until the window is hidden."""
        self.running = False
        self.detail.hide()
        self.bar.hide()
        self.note.setText(STRIP_DONE)

    def remove(self):
        """Take the strip out of its window."""
        self._forget_theme()
        self.window().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def eventFilter(self, obj, event):
        """Go away with the window once the work is finished."""
        if event.type() == QEvent.Type.Hide and not self.running and not self.isHidden():
            self.remove()
        return False
