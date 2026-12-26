"""Freeing windows and plots that are not needed any more.

PySide and pyqtgraph keep each other alive in ways that Python cannot undo on
its own: a window that is only closed stays in memory with everything that it
draws. The functions here take such links apart.
"""

import pyqtgraph as pg
from PySide6.QtCore import QObject, Qt


def is_alive(window):
    """Whether Qt still has a window, and did not delete it behind Python's back.

    Args:
        window (QWidget | None): The window.
    """
    try:
        return window is not None and window.objectName() is not None
    except RuntimeError:
        return False


def release_window(window):
    """Free a window once it is closed.

    It is deleted when Qt is back in its event loop, never by Python's garbage
    collector, which can crash with pyqtgraph.

    Args:
        window (QWidget): The window, right after its ``exec()``.
    """
    if isinstance(window, QObject) and is_alive(window):
        free_plot_menus(window)
        window.deleteLater()


def delete_on_close(window):
    """Free a window that stays open next to others as soon as the user closes it.

    Args:
        window (QDialog): The window.
    """
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.finished.connect(lambda *_: free_plot_menus(window))


def free_plot_menus(window):
    """Delete the menus of all pyqtgraph plots in a window.

    Args:
        window (QWidget): The window.
    """
    for view in window.findChildren(pg.GraphicsView):
        if view.scene() is not None:
            _free_menus(view.scene().items())


def clear_plot_layout(canvas):
    """Take all plots out of a drawing area before others are drawn, and free them.

    Args:
        canvas (pg.GraphicsLayoutWidget): The drawing area.
    """
    items = _items_in(canvas.ci)
    _free_menus([plot.vb for plot in items if isinstance(plot, pg.PlotItem) and plot.vb is not None] + items)
    canvas.clear()


def _items_in(layout):
    """Every item in a pyqtgraph layout and in the layouts in it."""
    found = []
    for item in layout.items:
        found.append(item)
        if isinstance(item, pg.GraphicsLayout):
            found.extend(_items_in(item))
    return found


def _free_menus(items):
    """Delete the menus of plots.

    pyqtgraph makes two menus for every plot that belong to no window. Their
    entries are connected to the plot, so that the menus and the plot keep
    each other alive, and the plot keeps all that it draws. Without the menus
    Python can free the rest. The plot itself is left as it is: taking its own
    links away crashes PySide 6.9 on macOS.

    Args:
        items (Iterable[QGraphicsItem]): The items that are drawn.
    """
    for item in {id(item): item for item in items}.values():
        menu = item.menu if isinstance(item, pg.ViewBox) else item.ctrlMenu if isinstance(item, pg.PlotItem) else None
        if menu is not None and is_alive(menu):
            menu.deleteLater()
