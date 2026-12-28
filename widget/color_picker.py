"""The window in which the user chooses a colour."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog


def pick_color_hex(now, owner=None, title="Select Color"):
    """Let the user choose a colour.

    Args:
        now (str): The colour to begin with; black when it is not a colour.
        owner (QWidget | None): What the colour is for. Its window gets the
            dialog, not the widget itself, whose own colour the dialog would take over.
        title (str): Title of the window.

    Returns:
        str | None: The colour, such as ``"#3b82f6"``, or None when the user
        does not choose one.
    """
    begin = QColor(now)
    if not begin.isValid():
        begin = QColor("#000000")
    chosen = QColorDialog.getColor(begin, owner.window() if hasattr(owner, "window") else owner, title)
    return chosen.name() if chosen.isValid() else None
