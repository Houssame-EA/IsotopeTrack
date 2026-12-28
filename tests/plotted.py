"""What a plot shows, for the tests."""
import numpy as np


def legend(plot):
    """The names in the legend of a plot.

    Args:
        plot (pg.PlotWidget): The plot.

    Returns:
        list[str]: From top to bottom.
    """
    return [label.text for _, label in plot.getPlotItem().legend.items]


def items(plot, kind):
    """The items of one kind on a plot.

    Args:
        plot (pg.PlotWidget): The plot.
        kind (type): Such as ``pg.InfiniteLine``.

    Returns:
        list: In the order they were drawn.
    """
    return [item for item in plot.getPlotItem().items if type(item) is kind]


def drawn(plot, name):
    """The points of the line or the markers with a name.

    Args:
        plot (pg.PlotWidget): The plot.
        name (str): Name in the legend.

    Returns:
        tuple[np.ndarray, np.ndarray] | None: Their x and y, None when nothing
        on the plot has this name.
    """
    for item in plot.getPlotItem().items:
        if item.opts.get("name") if hasattr(item, "opts") else False:
            if item.opts["name"] == name:
                return tuple(np.asarray(values, dtype=float) for values in item.getData())
    return None


def view(plot):
    """The part of a plot that is in view.

    Args:
        plot (pg.PlotWidget): The plot.

    Returns:
        list[list[float]]: The range of x and of y.
    """
    return plot.getPlotItem().viewRange()
