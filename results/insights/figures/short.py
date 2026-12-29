"""Short figures: a few panels in one row, one question each, and the conclusion below them.

All samples are shown. What is different is blue, the rest is grey. The text says what was measured and how
sure it is, never what the particles are or where they come from.
"""

from __future__ import annotations

from core.sample_names import shortened
from results.insights.figures.layout import CAPTION_MARGIN

BLUE, GREY = "#2a78d6", "#c3cad2"
"""The colour of what is different, and of the rest."""

TEXT_SIZE = 11.5
"""Font size of the conclusion, in points."""

ROW_HEIGHT = 4.3
"""Height of the row of panels, in inches."""

PANEL_WIDTH = 4.7
"""Width of a panel that is as wide as the others, in inches."""

MOST_NAMED = 12
"""With more samples than this, only those that are different have their name on the axis."""

NO_NAME = "\u200b"
"""Written in place of the name of a sample that is not named."""

PLAIN = {"legend": False, "frame": "open", "minor_ticks": False}
"""The look of a panel without a legend."""

WITH_LEGEND = {"legend": True, "legend_loc": "below", "legend_cols": 2, "marks_in_legend": True, "legend_frame": False,
               "frame": "open", "minor_ticks": False, "show_n": False}
"""The look of a panel that compares two groups of particles. Its legend never covers the plot."""


def colors_of(names, different):
    """The colour of each sample: blue for the different ones, grey for the others."""
    return {name: BLUE if name in different else GREY for name in names}


def labels_of(names, different):
    """No name for the samples that are not different, when there are too many to write them all."""
    if len(names) <= MOST_NAMED:
        return {}
    return {name: NO_NAME for name in names if name not in different}


def two_groups(rule: str, name: str, others: str) -> dict:
    """Settings that compare the particles of a rule, in blue, with all others, in grey.

    Args:
        rule: Which particles are blue, such as ``sample == "A9"``.
        name: What they are called.
        others: What the other particles are called.
    """
    return {"group_by": "rules", "rules": [{"name": name, "when": rule, "color": BLUE}], "other_label": others,
            "group_colors": {"__other__": GREY}, **WITH_LEGEND}


def listed(names) -> str:
    """Names in a sentence: ``A``, ``A and B``, ``A, B and C``, ``5 samples``."""
    names = list(names)
    if len(names) > 3:
        return f"{len(names)} samples"
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1])))


def between(values, text) -> str:
    """A range in words: ``4 to 38%``, or one value when both ends read the same.

    Args:
        values: The numbers.
        text: Writes one number, without its unit.
    """
    low, high = text(min(values)), text(max(values))
    return low if low == high else f"{low} to {high}"


def short_page(panels, conclusion: str, ctx, widths=None) -> dict:
    """The Figure Builder page of a short figure.

    Args:
        panels: The settings of each panel, from left to right.
        conclusion: The text below them, in the markup of :mod:`results.figure_builder.core.richtext`.
        ctx: The :class:`~results.insights.figures.context.FigureContext`, for the short names of the samples.
        widths: How wide each panel is compared with the others.

    Returns:
        A full Figure Builder spec.
    """
    from results.figure_builder.core import richtext
    from results.figure_builder.core.spec import (
        FIGURE_DEFAULTS,
        default_spec,
        make_panel,
        normalise_spec,
    )
    from results.figure_builder.core.styles import font_stack

    widths = list(widths or [1.0] * len(panels))
    width = PANEL_WIDTH * max(len(panels), 2)
    text = shortened(conclusion, ctx.names)
    fonts, _math = font_stack(FIGURE_DEFAULTS.get("font_family"))
    below = 0.45 + richtext.height_in(text, width - CAPTION_MARGIN, TEXT_SIZE, fonts, isotopes=True)
    height = ROW_HEIGHT + below
    spec = default_spec()
    spec["data_type"] = "Counts"
    spec["figure"].update({"width": width, "height": height, "panel_letters": len(panels) > 1})
    spec["figure"]["sample_names"] = {name: short for name, short in ctx.names.items() if name != short}
    spec["panels"] = []
    left, row = 0.0, ROW_HEIGHT / height
    for panel, share in zip(panels, widths):
        share /= sum(widths)
        spec["panels"].append(make_panel(rect=[left, 0.0, share, row], **{
            **panel, "title": shortened(panel.get("title") or "", ctx.names)}))
        left += share
    spec["panels"].append(make_panel(rect=[0.0, row, 1.0, 1.0 - row], kind="text", caption=True, text=text,
                                     text_size=TEXT_SIZE, panel_bg="#ffffff"))
    return normalise_spec(spec)
