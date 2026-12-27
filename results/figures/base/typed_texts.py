"""The titles and axis labels that the user typed over those of a figure.

A double-click on a title or a label opens its editor. What the user types is
kept in the settings of the figure, for each of its plots, under
``custom_titles`` and ``custom_axis_labels``. The key of a plot does not depend
on how things are called at the moment:

- ``"combined:…"``: a plot with everything, such as ``"combined:single"``,
- ``"sample:NAME"``: the plot of a sample,
- ``"element:ISOTOPE"``: the plot of an isotope.

Version 1.15 keeps the labels of some figures without a key, under
``inline_axis_text``, for a figure with one plot. They are read and written too.
"""

import weakref

from PySide6.QtGui import QFontMetricsF

from results.figures.base.fonts import font_of
from utils.notation import kind_of_name
from utils.unit import units as app_units
from widget.plot_text import write_axis_name, write_title

AXES = ("bottom", "left")


def combined_key(multi, kind="multi"):
    """The key of a plot with everything.

    Args:
        multi (bool): Whether there are several samples.
        kind (str): Which plot it is, for a figure that can show several
            samples in more than one of such plots.
    """
    return f"combined:{kind if multi else 'single'}"


def sample_key(name):
    """The key of the plot of a sample."""
    return f"sample:{name}"


def element_key(name):
    """The key of the plot of an isotope or of a group."""
    return f"element:{name}"


def title_of(config, key, default=""):
    """The title of a plot: the one that the user typed, else *default*.

    Args:
        config (dict): The settings of the figure.
        key (str): The key of the plot.
        default (str): The title that the figure gives.
    """
    typed = _typed(config, "custom_titles").get(key)
    return (typed.strip() if isinstance(typed, str) else "") or default or ""


def show_title(plot, config, key, default=""):
    """Write the title of a plot, and keep the one that the user types over it.

    Args:
        plot (pg.PlotItem): The plot.
        config (dict): The settings of the figure.
        key (str): The key of the plot.
        default (str): The title that the figure gives.
    """
    place = weakref.ref(plot)

    def keep(text):
        titles = dict(_typed(config, "custom_titles"))
        titles[key] = (text or "").strip()
        config["custom_titles"] = {k: title for k, title in titles.items() if title}
        if place() is not None:
            _write_title(place(), config, title_of(config, key, default))

    plot._title_editor_options = {"text_only": True, "title_apply_callback": keep}
    _write_title(plot, config, title_of(config, key, default))


def _write_title(plot, config, title):
    """Write a title, with room for it; without one, a strip is left for a double-click."""
    write_title(plot, title, font_of(config))
    height = QFontMetricsF(font_of(config).font()).height() + 4 if title else 18
    plot.titleLabel.setMaximumHeight(height)
    plot.layout.setRowFixedHeight(0, height)


def show_axis_labels(plot, config, key, bottom="", left="", units=None, style=None):
    """Write the labels of a plot, and keep those that the user types over them.

    Args:
        plot (pg.PlotItem): The plot.
        config (dict): The settings of the figure.
        key (str): The key of the plot.
        bottom (str): What the figure writes at the x axis.
        left (str): What the figure writes at the y axis.
        units (dict | None): The unit of an axis, by ``"bottom"`` or ``"left"``.
        style (TextStyle | None): How they look, or None for the font of the figure.
    """
    usual = {axis: {"text": text, "units": (units or {}).get(axis)}
             for axis, text in zip(AXES, (bottom, left))}
    typed = _typed_labels(config, key)
    labels = {**usual, **typed}
    plot._custom_axis_labels = {}
    plot._axis_label_editor_options = {
        axis: {"axis_apply_callback": lambda text, unit, axis=axis: _keep_label(
            config, key, axis, "" if text == app_units.relabel(usual[axis]["text"]) else text, unit)}
        for axis in AXES}
    for axis in AXES:
        plot.getAxis(axis).typed = axis in typed
        plot.getAxis(axis).amount = kind_of_name(usual[axis]["text"])
        write_axis_name(plot, axis, labels[axis]["text"], style or font_of(config), labels[axis]["units"])


def _typed_labels(config, key):
    """The labels that the user typed for a plot, by axis."""
    found = {}
    sources = [_typed(config, "inline_axis_text")] if key.startswith("combined:") else []
    for typed in (*sources, _typed(config, "custom_axis_labels").get(key)):
        for axis, label in (typed if isinstance(typed, dict) else {}).items():
            text = (label.get("text") or "").strip() if isinstance(label, dict) else ""
            if axis in AXES and text:
                found[axis] = {"text": text, "units": label.get("units")}
    return found


def _keep_label(config, key, axis, text, unit):
    """Keep a label that the user typed; an empty one brings back that of the figure."""
    label = {"text": text.strip(), "units": unit} if (text or "").strip() else None
    typed = dict(_typed(config, "custom_axis_labels"))
    typed[key] = _with(typed.get(key), axis, label)
    config["custom_axis_labels"] = {name: labels for name, labels in typed.items() if labels}
    if key.startswith("combined:"):
        config["inline_axis_text"] = _with(config.get("inline_axis_text"), axis, label)


def _with(labels, axis, label):
    """The labels with that of one axis put in, or taken out for None."""
    kept = {name: known for name, known in (labels if isinstance(labels, dict) else {}).items() if name != axis}
    return {**kept, axis: label} if label else kept


def _typed(config, kind):
    """What the user typed, by plot; an empty dictionary for anything else."""
    typed = config.get(kind)
    return typed if isinstance(typed, dict) else {}
