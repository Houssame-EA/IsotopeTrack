"""Laser images for other places: the clipboard, the Figure Builder and files."""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt

from results.figure_builder import FigureBuilderDialog, FigureBuilderNode
from results.figure_builder.core import engine as E
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.core.images import pack
from results.figure_builder.ui.clipboard import copy_images
from results.figure_builder.ui.preview import render_to_pixmap
from results.figure_builder.ui.window.paste import image_rects
from results.figures.base.export import export_figure
from ui.laser.profile import profile_of
from ui.laser.shown import ACROSS

COPY_DPI = 300
MOST_POINTS, MOST_MARKS = 20_000, 100
"""Points of a curve, and shots with a line, in a copied panel."""

PAGE_WIDTH, ROOM = 8.0, 0.9
"""Width of a figure with images, and what the texts below and above one need, in inches."""


def image_panel(shown):
    """An image as a panel of the Figure Builder, where its colours and texts can still be changed.

    Args:
        shown (ui.laser.shown.Shown): The image.

    Returns:
        dict: Settings of the panel.
    """
    one, look = shown.layers[0] if len(shown.layers) == 1 else None, shown.look
    return {
        "kind": "image", "title": one.name if one else "", "colormap": look.colors, "reverse_cmap": look.reverse,
        "log_color": look.log, "smooth": look.smooth, "aspect_equal": shown.square, "legend_loc": "best" if one else "outside right",
        "c_min": f"{one.low:g}" if one else "", "c_max": f"{one.top:g}" if one else "",
        "image": {
            "layers": [{"name": layer.name, "values": pack(layer.values), "top": layer.top, "color": layer.color}
                       for layer in shown.layers],
            "isotopes": sorted({name for layer in shown.layers for name in layer.isotopes}),
            "width": shown.width, "height": shown.height if shown.spacing else None,
            "rows": [] if shown.spacing else list(shown.rows), "unit": shown.unit or "ratio",
            "x_name": shown.along, "y_name": ACROSS if shown.spacing else "", "length_unit": "µm"}}


def profile_panel(shown, region):
    """The curves of a profile as a panel of the Figure Builder.

    Args:
        shown (ui.laser.shown.Shown): Its layers are the curves.
        region (tuple[slice, slice] | None): The rows and pixels that are taken.

    Returns:
        dict: Settings of the panel.
    """
    curves = {}
    for layer in shown.layers:
        places, means = profile_of(layer.values, region)
        seen = np.isfinite(means)
        curves[layer.name] = {"mz": ((places[seen] + 0.5) * shown.pixel).tolist(), "y": means[seen].tolist()}
    return {"kind": "spectrum", "title": shown.layers[0].name if len(curves) == 1 else "", "spectra": curves,
            "x_label": shown.along, "spec_units": shown.unit or "ratio", "log_y": shown.look.log,
            "image": {"isotopes": sorted({name for layer in shown.layers for name in layer.isotopes})}}


def shots_panel(view):
    """The curves of the shots that are in view, with a line at each shot, as a panel of the Figure Builder.

    Args:
        view (ui.laser.shots.ShotsView): What the user sees.

    Returns:
        dict: Settings of the panel.
    """
    times, curves, marks = view.curves()
    step = max(1, len(times) // MOST_POINTS)
    return {"kind": "spectrum", "title": next(iter(curves)) if len(curves) == 1 else "",
            "spectra": {name: {"mz": times[::step].tolist(), "y": np.nan_to_num(rate[::step]).tolist()}
                        for name, rate in curves.items()},
            "x_label": "Time (s)", "spec_units": "counts/s", "image": {"isotopes": sorted(curves)},
            "vlines": ", ".join(f"{time:.6g}" for time in marks) if len(marks) <= MOST_MARKS else ""}


def table_of_shots(view):
    """The numbers of the curves in view.

    Args:
        view (ui.laser.shots.ShotsView): What the user sees.

    Returns:
        pandas.DataFrame: A row for each spectrum, and how many shots there were until then.
    """
    times, curves, _ = view.curves()
    shots = np.searchsorted(view.signal.shots + view.delay, times, side="right")
    return pd.DataFrame({"Time (s)": times, "Shot": shots,
                         **{f"{name} (counts/s)": rate for name, rate in curves.items()}})


def _shape(panel):
    """Width over height of a panel in which an image has its real shape; None for others."""
    image = panel.get("image") or {}
    if not panel.get("aspect_equal") or not image.get("height"):
        return None
    return image["width"] / image["height"]


def page_of(panels):
    """A page with the panels in rows, as high as they need.

    Args:
        panels (list[dict]): From :func:`image_panel` or :func:`profile_panel`.

    Returns:
        dict: The design of a figure.
    """
    columns = 1 if len(panels) == 1 else 2 if len(panels) <= 6 else 3
    rows = -(-len(panels) // columns)
    wide = PAGE_WIDTH / columns
    shape = _shape(panels[0])
    high = min(wide, (wide - 2 * ROOM) / shape + ROOM) if shape else wide / 1.9
    spec = E.default_spec()
    spec["figure"] |= {"width": PAGE_WIDTH, "height": round(rows * high, 2), "font_size": 14 if columns == 1 else 11}
    rects = image_rects(len(panels), [0.0, 0.0, 1.0, 1.0], (PAGE_WIDTH, rows * high), wide / high)
    spec["panels"] = [E.make_panel(**{**panel, "rect": rect}) for panel, rect in zip(panels, rects)]
    return spec


def _no_particles():
    return ParticleTable.from_input(None, "Counts")


def copy(panels):
    """Put images on the clipboard: for the Figure Builder, and as a picture for other programs.

    Args:
        panels (list[dict]): From :func:`image_panel` or :func:`profile_panel`.
    """
    copy_images(panels, render_to_pixmap(page_of(panels), _no_particles(), COPY_DPI)[0])


def save(parent, name, panels, table):
    """Save images as PNG, SVG, PDF or EPS, or their numbers as CSV.

    Args:
        parent (QWidget): The window that asks for the file.
        name (str): Name of the file at first.
        panels (list[dict]): From :func:`image_panel` or :func:`profile_panel`.
        table (pandas.DataFrame): The numbers.
    """
    def draw():
        figure = Figure()
        FigureCanvasAgg(figure)
        E.render(figure, page_of(panels), _no_particles())
        return figure

    export_figure(draw, parent, name, table=table)


def table_of(shown_images, heights):
    """The numbers of images: a row for each line and a column for each pixel.

    Args:
        shown_images (list[ui.laser.shown.Shown]): The images, all with the same pixels.
        heights (list[float]): Where each line is on the stage, in µm.

    Returns:
        pandas.DataFrame: The numbers.
    """
    parts = []
    for shown in shown_images:
        places = [shown.place(column) for column in range(shown.shape[1])]
        for layer in shown.layers:
            part = pd.DataFrame(layer.values, columns=places)
            part.insert(0, "y (µm)", heights)
            part.insert(0, "Line", shown.rows)
            part.insert(0, "Unit", shown.unit or "ratio")
            part.insert(0, "Isotope", layer.name)
            parts.append(part)
    return pd.concat(parts, ignore_index=True)


def new_builder(parent):
    """An empty Figure Builder that belongs to a window, without a sample.

    Args:
        parent (QWidget): The window.

    Returns:
        FigureBuilderDialog: The Figure Builder, not shown yet.
    """
    node = FigureBuilderNode()
    node.config["panels"] = []
    builder = FigureBuilderDialog(node, parent)
    builder.setWindowModality(Qt.WindowModality.NonModal)
    return builder
