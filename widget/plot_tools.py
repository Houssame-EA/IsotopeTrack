"""What the plots of the app have in common: the View All button, and what is under the mouse."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QPushButton

NEAR = 20
"""How far from a line or a point the mouse still means it, in pixels."""


def part_at(plot, place):
    """What is at a place of a plot, for :func:`widget.plot_settings.open_plot_settings`.

    Args:
        plot (widget.plot_look.Dressed): The plot.
        place (QPointF): The place, in the scene.

    Returns:
        str: ``"title"``, ``"left"``, ``"bottom"``, ``"legend"``, the name of
        the closest line or points, or ``"background"``.
    """
    inside = plot.getPlotItem()
    legend = inside.legend
    for part, item in (("title", inside.titleLabel), ("left", inside.getAxis("left")),
                       ("bottom", inside.getAxis("bottom")), ("legend", legend)):
        if item is not None and item.isVisible() and item.mapRectToScene(item.boundingRect()).contains(place):
            return part
    view = inside.getViewBox()
    at, (width, height) = view.mapSceneToView(place), view.viewPixelSize()
    closest, distance = "background", NEAR
    for item in plot._parts():
        x, y = item.getData()[:2]
        if not item.isVisible() or x is None or not len(x) or not width or not height:
            continue
        away = np.hypot((np.asarray(x) - at.x()) / width, (np.asarray(y) - at.y()) / height)
        if not np.isfinite(away).any():
            continue
        away = float(np.nanmin(away))
        points = isinstance(item, pg.ScatterPlotItem)
        if away < distance or points and away <= distance < NEAR:
            closest, distance = plot.part_of(item), away
    return closest


def add_view_all_button(widget, callback, tooltip="Auto-scale (View All)"):
    """Overlay the signal plot's View All button in the top-right corner of a plot.

    Args:
        widget (pg.PlotWidget): Plot that receives the button.
        callback: Called when the button is clicked.
        tooltip (str): Button tooltip.

    Returns:
        QPushButton: The button; call ``place_view_all_button`` on resize.
    """
    btn = QPushButton("⤢", widget)
    btn.setFixedSize(24, 24)
    btn.setToolTip(tooltip)
    btn.setStyleSheet(
        "QPushButton{background:rgba(50,50,50,150);color:#ccc;"
        "border:1px solid #555;border-radius:3px;"
        "font-size:13px;padding:0;}"
        "QPushButton:hover{background:rgba(90,90,90,220);color:#fff;}"
        "QPushButton:pressed{background:rgba(30,30,30,220);}"
    )
    btn.clicked.connect(callback)
    place_view_all_button(widget, btn)
    return btn


def place_view_all_button(widget, btn):
    """Keep a View All button in the top-right corner of its plot.

    Args:
        widget (pg.PlotWidget): Plot that holds the button.
        btn (QPushButton | None): The button.
    """
    if btn is not None:
        btn.move(widget.width() - btn.width() - 6, 6)
        btn.raise_()
