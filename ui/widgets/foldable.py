"""Panels of the main window whose content is hidden by a click on their title."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import QGroupBox, QLabel, QSizePolicy, QStyle, QStyleOptionGroupBox

OPEN, FOLDED = "▾", "▸"
"""What stands before a title."""

QWIDGETSIZE_MAX = (1 << 24) - 1
"""The largest height of Qt, which means that there is no limit."""

TIPS = {False: "Click to hide", True: "Click to show"}


def _settings():
    return QSettings("IsotopeTrack", "IsotopeTrack")


def was_folded(name):
    """Whether the user had hidden the content of a panel when the app was closed.

    Args:
        name (str): Name of the panel in the settings.
    """
    return _settings().value(f"panels/folded/{name}", False, type=bool)


def remember_fold(name, folded):
    """Keep for the next start whether the content of a panel is hidden."""
    _settings().setValue(f"panels/folded/{name}", bool(folded))


def fit_when_folded(panel, folded):
    """Leave the room of a folded panel to the others.

    Args:
        panel (QWidget): The panel.
        folded (bool): Whether only its title is left.
    """
    policy = panel.sizePolicy()
    policy.setVerticalPolicy(QSizePolicy.Policy.Fixed if folded else QSizePolicy.Policy.Preferred)
    panel.setSizePolicy(policy)


class FoldTitle(QLabel):
    """A title with an arrow, that hides what belongs to it with a click.

    Attributes:
        folded (bool): Whether it is hidden.
    """

    toggled = Signal(bool)

    def __init__(self, text, name):
        """Make the title.

        Args:
            text (str): The title.
            name (str): Name in the settings, see :func:`was_folded`.
        """
        super().__init__()
        self._text, self._name = text, name
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._show(was_folded(name))

    def _show(self, folded):
        self.folded = folded
        self.setText(f"{FOLDED if folded else OPEN}  {self._text}")
        self.setToolTip(TIPS[folded])

    def mousePressEvent(self, event):
        """Hide or show with the left button."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._show(not self.folded)
            remember_fold(self._name, self.folded)
            self.toggled.emit(self.folded)


class FoldableBox(QGroupBox):
    """A box whose content is hidden by a click on its title.

    A subclass fills its layout first and calls :meth:`restore_fold` then.

    Attributes:
        folded (bool): Whether the content is hidden.
        open_room (int): Its least height when it was open the last time, in pixels.
        gets_room (bool): Whether it can use the room of hidden panels, see :class:`ui.page.Page`.
    """

    gets_room = False

    def __init__(self, title, name):
        """Make the box, still open and empty.

        Args:
            title (str): Its title.
            name (str): Name in the settings, see :func:`was_folded`.
        """
        super().__init__()
        self._heading, self._fold_name, self._open_margins = title, name, None
        self.folded, self.open_room = False, 0
        self.setMouseTracking(True)
        self._show_title()

    def _show_title(self):
        self.setTitle(f"{FOLDED if self.folded else OPEN}  {self._heading}")

    def restore_fold(self):
        """Hide the content when it was hidden the last time."""
        if was_folded(self._fold_name):
            self.fold(True)

    def fold(self, folded):
        """Hide the content, or show it again.

        Args:
            folded (bool): Whether to hide it.
        """
        if folded == self.folded:
            return
        layout = self.layout()
        if folded:
            self._open_margins, self.open_room = layout.contentsMargins(), self.minimumSizeHint().height()
        self.folded = folded
        for place in range(layout.count()):
            layout.itemAt(place).widget().setVisible(not folded)
        if folded:
            layout.setContentsMargins(0, 0, 0, 0)
        else:
            layout.setContentsMargins(self._open_margins)
        self._show_title()
        self.setProperty("folded", folded)
        self.style().unpolish(self)
        self.style().polish(self)
        self.setMaximumHeight(self.fontMetrics().height() + 8 if folded else QWIDGETSIZE_MAX)
        fit_when_folded(self, folded)

    def _on_title(self, event):
        """Whether the mouse is on the title."""
        option = QStyleOptionGroupBox()
        self.initStyleOption(option)
        title = self.style().subControlRect(QStyle.ComplexControl.CC_GroupBox, option,
                                            QStyle.SubControl.SC_GroupBoxLabel, self)
        return title.adjusted(-6, -4, 6, 4).contains(event.position().toPoint())

    def mouseMoveEvent(self, event):
        """Show that the title can be clicked."""
        on_title = self._on_title(event)
        self.setCursor(Qt.CursorShape.PointingHandCursor if on_title else Qt.CursorShape.ArrowCursor)
        self.setToolTip(TIPS[self.folded] if on_title else "")
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        """Hide or show the content with a click on the title."""
        if event.button() == Qt.MouseButton.LeftButton and self._on_title(event):
            self.fold(not self.folded)
            remember_fold(self._fold_name, self.folded)
        else:
            super().mousePressEvent(event)
