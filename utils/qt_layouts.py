"""Remove widgets from layouts without leaving stale PySide wrappers behind."""


def remove_widgets(layout, delete=True):
    """Take every widget out of a layout; spacers and nested layouts stay.

    Reading an item with ``itemAt`` gives it a Python wrapper. When its widget
    is then deleted or loses its parent, Qt deletes the item without telling
    PySide, which keeps the wrapper registered at the freed address. The next
    object created at that address, for example a menu action, is taken for the
    old item and the app crashes. ``takeAt`` hands the item to Python, which
    removes the wrapper together with it.

    Args:
        layout (QLayout): The layout to empty.
        delete (bool): Delete the widgets, or only take them off the window.
    """
    for i in reversed(range(layout.count())):
        widget = layout.itemAt(i).widget()
        if widget is None:
            continue
        layout.takeAt(i)
        if delete:
            widget.hide()
            widget.deleteLater()
        else:
            widget.setParent(None)
