"""A page of a window that is built when the user first looks at it."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

_itk_log = logging.getLogger("IsotopeTrack.ui.lazy_page")


class LazyPage(QWidget):
    """Holds the place of a page and builds the page on its first show.

    A window with many pages opens at once this way, because only the visible
    page is made.

    Args:
        build (callable): Returns the widget of the page.
        parent (QWidget | None): Parent widget.
    """

    def __init__(self, build, parent=None):
        super().__init__(parent)
        self._build = build
        self._content = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

    def is_built(self):
        """Whether the page exists already."""
        return self._content is not None

    def content(self):
        """The widget of the page, built now if needed.

        Returns:
            QWidget: The page, or a short message when it could not be built.
        """
        if self._content is None:
            try:
                self._content = self._build()
            except Exception:
                _itk_log.exception("Could not build a page")
                self._content = QLabel("This page could not be loaded.")
                self._content.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layout().addWidget(self._content)
            self._content.show()
            self.layout().activate()
        return self._content

    def showEvent(self, event):
        """Build the page the first time it is shown."""
        self.content()
        super().showEvent(event)
