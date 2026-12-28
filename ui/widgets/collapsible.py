"""A part of a page that the user can fold up."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget


class CollapsibleSection(QWidget):
    """A header with the content below it; a click on the header folds the content up.

    The content goes into ``content_widget``. The colours are those of
    :func:`calibration_methods.te_common.section_stylesheet`.
    """

    def __init__(self, title, parent=None):
        """Build the section, still open and empty.

        Args:
            title (str): Text of the header.
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self._expanded = True
        self._header = QWidget()
        self._header.setObjectName("collapsibleHeader")
        self._header.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header.mousePressEvent = lambda _event: self.toggle()
        self._arrow = QLabel("▼")
        self._arrow.setObjectName("collapsibleArrow")
        self._arrow.setFixedWidth(14)
        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("collapsibleTitle")
        self._status_lbl = QLabel("")
        self._status_lbl.setObjectName("collapsibleStatus")
        row = QHBoxLayout(self._header)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)
        row.addWidget(self._arrow)
        row.addWidget(self._title_lbl)
        row.addSpacing(16)
        row.addWidget(self._status_lbl, 1)
        self.content_widget = QWidget()
        self.content_widget.setObjectName("collapsibleContent")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(0)
        layout.addWidget(self._header)
        layout.addWidget(self.content_widget)

    def _show(self, expanded):
        self._expanded = expanded
        self.content_widget.setVisible(expanded)
        self._arrow.setText("▼" if expanded else "▶")

    def toggle(self):
        """Fold the content up, or open it again."""
        self._show(not self._expanded)

    def collapse(self, status=""):
        """Fold the content up.

        Args:
            status (str): What the header tells about the content; empty for
                what it told before.
        """
        if status:
            self.set_status(status)
        self._show(False)

    def expand(self):
        """Open the content."""
        self._show(True)

    def set_status(self, text):
        """Tell something about the content in the header.

        Args:
            text (str): Such as ``"2 samples"``.
        """
        self._status_lbl.setText(text)
