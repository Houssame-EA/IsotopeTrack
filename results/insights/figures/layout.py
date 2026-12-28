"""Where the panels of a figure are on the page, and the text below them."""

from __future__ import annotations

import math

from results.insights.figures.context import FigureContext
from results.insights.figures.group_rows import MAX_GROUP_ROWS, MAX_SPLIT_GROUPS
from results.insights.figures.isotope_panels import upper_cut

MAX_PANELS = 6
"""Most panels a story uses, a to f."""

CAPTION_SIZE = 9.5
"""Font size of the legend under a story, in points."""

CAPTION_MARGIN = 0.3
"""Width a text panel keeps clear on its two sides together, in inches."""


def caption_height(caption: str, width: float) -> float:
    """Height in inches the legend needs under a figure *width* inches wide.

    The legend is wrapped exactly as the text panel will draw it, with the
    figure's default font, so the room set aside is the room it fills.
    """
    from results.figure_builder.core import richtext
    from results.figure_builder.core.spec import FIGURE_DEFAULTS
    from results.figure_builder.core.styles import font_stack
    fonts, _math = font_stack(FIGURE_DEFAULTS.get("font_family"))
    return 0.4 + richtext.height_in(caption, width - CAPTION_MARGIN, CAPTION_SIZE, fonts,
                                    isotopes=True)


def story_layout(n: int, caption: str = "") -> tuple[list[list[float]], list[float], float, float]:
    """Place *n* panels above a caption sized to its text.

    A last row holding fewer panels than the others is centred under them.

    Args:
        n: Number of panels, at most :data:`MAX_PANELS`.
        caption: The legend text, used to size the caption area.

    Returns:
        ``(panel_rects, caption_rect, width, height)``: rectangles in figure
        fractions with the origin top-left, and the figure size in inches.
    """
    cols = 2 if n <= 4 else 3
    rows = math.ceil(n / cols)
    width = 5.4 * cols
    plot_height = 3.9 * rows
    height = plot_height + caption_height(caption, width)
    top = plot_height / height
    rects = []
    for i in range(n):
        row = i // cols
        in_row = min(cols, n - row * cols)
        offset = (cols - in_row) / (2 * cols)
        rects.append([offset + (i % cols) / cols, row * top / rows, 1.0 / cols, top / rows])
    return rects, [0.0, top, 1.0, 1.0 - top], width, height


def short_caption(panel: dict) -> str:
    """One short phrase for a panel of an isotope figure: its title."""
    return (panel.get("title") or "").strip().rstrip(".") + "."


def window_note(s, ctx: FigureContext) -> str:
    """The isotope figure's one closing line: the signal window and the mass-bias state."""
    facts = getattr(s, "facts", None) or {}
    cut = facts.get("ratio_cut")
    parts = []
    if cut:
        upper = upper_cut(cut)
        if upper is not None:
            shift = facts.get("ratio_top_shift")
            parts.append(f"Particles with {cut[0]} from {cut[1]:.4g} to {upper:.4g} counts are used; "
                         "above that the biggest particles exceed the detector's linear range"
                         + (f" ({shift:+.1%})" if shift is not None else ""))
        else:
            parts.append(f"Particles with {cut[0]} at or above {cut[1]:.4g} counts are used")
    parts.append("ratios corrected for mass bias" if ctx.mass_bias
                 else "ratios not corrected for mass bias")
    return "; ".join(parts) + ". The full method is in the card's details."


def caption_text(captions: list[str]) -> str:
    """Write the panels' part of the legend: one paragraph per panel, its letter in bold."""
    from results.figure_builder.core.spec import panel_letter
    return "\n".join(f"**({panel_letter(i, 'a')})** {c}" for i, c in enumerate(captions))


def conclusion(s) -> str:
    """The legend's opening paragraph: the finding's title in bold, then what was found."""
    title = (s.title or "").strip().rstrip(".")
    found = " ".join((getattr(s, "reasoning", "") or "").split())
    head = f"**{title}.**" if title else ""
    return f"{head} {found}".strip()


def legend_text(s, panels: str, notes: list[str], checks) -> str:
    """Put the legend together: the conclusion, the checks, then the panels.

    Args:
        s: The finding.
        panels: The panels' paragraphs from :func:`caption_text` or
            :func:`rows_caption`.
        notes: Sentences that apply to the whole figure, such as the
            comparison between groups and the detection limits.
        checks: The figure's :class:`~results.insights.evidence.Checks`.

    Returns:
        The legend in the markup of
        :mod:`results.figure_builder.core.richtext`.
    """
    parts = [conclusion(s), checks.block() if checks is not None else "", panels]
    notes = [n.strip() for n in notes if n and n.strip()]
    if notes:
        parts.append("**Notes.** " + " ".join(notes))
    return "\n".join(p for p in parts if p)


GROUP_ROW_VIEWS = 3
"""Most views on one group's row when the groups are laid out in rows."""


def arrange(rows, names: list[str], between: bool):
    """Choose how a grouped figure is laid out, from what the finding is about.

    A finding that is a difference between groups keeps one row per view with
    the groups side by side (1 2 / 1 2), so each row compares the same view.
    A finding about a pattern inside the material, shown in two or more
    split views, gets one row per group (1 1 1 / 2 2 2): each group's story
    reads along its row and every view lines up down its column. Panels
    overlaying the groups in colour stay across the top.

    Args:
        rows: Rows from :func:`~results.insights.figures.group_rows.by_groups`.
        names: The groups.
        between: Whether the finding is a difference between groups.

    Returns:
        ``(rows, mode)``: the rows to draw, each ``(panels, caption, kind)``
        where *kind* is ``"wide"``, ``"split"`` (views in rows) or
        ``"group"`` (one group's views), and *mode* ``"views"`` or ``"groups"``.
    """
    splits = [r for r in rows if r[2] == "split"]
    if between or len(splits) < 2:
        return rows, "views"
    wide = [r for r in rows if r[2] == "wide"]
    views = splits[:GROUP_ROW_VIEWS]
    room = max(0, MAX_GROUP_ROWS - len(names))
    out = wide[:room]
    for g, name in enumerate(names):
        out.append(([panels[g] for panels, _c, _k in views], name, "group"))
    return out, "groups"


PAIR_GROUPS = 4
"""Most groups for which two full-width panels are set side by side."""


def _lines(rows, n_groups: int, pair_all: bool = False) -> list[list[int]]:
    """Which rows share a line of the page, as lists of row indices.

    Two panels that each span the figure are set side by side while there
    are few enough groups for each to stay readable at half the width;
    this keeps a story of four such panels to two lines instead of four.
    With more groups, only panels that do not draw the groups apart, such
    as a matrix or a network of all particles, are paired. A row holding
    one panel per group keeps a line of its own. With *pair_all*, every two
    panels spanning the figure share a line, however many groups they show.
    """
    def pairs(i: int) -> bool:
        panels, _caption, kind = rows[i]
        if kind != "wide":
            return False
        return (pair_all or n_groups <= PAIR_GROUPS
                or (panels[0].get("group_by") or "none") != "sample")

    lines: list[list[int]] = []
    for i in range(len(rows)):
        if pairs(i) and lines and len(lines[-1]) == 1 and pairs(lines[-1][0]):
            lines[-1].append(i)
        else:
            lines.append([i])
    return lines


TALL_GROUPS = 6
"""Groups beyond which a panel giving each group a row of its own gets a taller line."""

TALL_KINDS = frozenset({"strip", "ridgeline", "estimate"})
"""Panels that give every group its own row."""


def _line_height(rows, members, n_groups: int) -> float:
    """Height in inches of one line of the page."""
    tall = any(rows[i][0][0].get("kind") in TALL_KINDS
               and (rows[i][0][0].get("group_by") or "none") == "sample" for i in members)
    if tall and n_groups > TALL_GROUPS:
        return 3.9 * min(2.0, 1.0 + (n_groups - TALL_GROUPS) * 0.12)
    return 3.9


def rows_layout(rows, n_groups: int, caption: str = "", pair_all: bool = False):
    """Place grouped rows above the legend.

    A row with one panel per group shares its line equally between them. A
    panel spanning the figure takes a whole line, or half of one beside the
    next such panel (see :func:`_lines`, which *pair_all* is passed to).

    Returns:
        ``(panel_rects, caption_rect, width, height)`` as :func:`story_layout`.
    """
    cells = [len(panels) for panels, _c, kind in rows if kind != "wide"]
    cols = max(2, min(max(cells) if cells else n_groups, max(MAX_SPLIT_GROUPS, GROUP_ROW_VIEWS)))
    width = 5.4 * cols
    lines = _lines(rows, n_groups, pair_all)
    heights = [_line_height(rows, members, n_groups) for members in lines]
    plot_height = sum(heights)
    height = plot_height + caption_height(caption, width)
    top = plot_height / height
    rects = []
    y = 0.0
    for members, inches in zip(lines, heights):
        row_h = inches / height
        if len(members) == 2:
            rects.extend([k * 0.5, y, 0.5, row_h] for k in range(2))
        else:
            panels, _caption, kind = rows[members[0]]
            if kind == "wide":
                rects.append([0.0, y, 1.0, row_h])
            else:
                w = 1.0 / len(panels)
                rects.extend([k * w, y, w, row_h] for k in range(len(panels)))
        y += row_h
    return rects, [0.0, top, 1.0, 1.0 - top], width, height


def rows_caption(rows, names: list[str], views=None) -> str:
    """The panels' part of a grouped figure's legend, naming the panel of each group.

    Args:
        rows: The rows drawn.
        names: The groups.
        views: For a figure laid out one row per group, the split views in
            order, as ``(panels, caption, kind)``; each gets one paragraph
            listing its panel in every group.

    Returns:
        One paragraph per view, its panel letters in bold.
    """
    from results.figure_builder.core.spec import panel_letter
    parts = []
    i = 0
    if views is not None:
        for panels, caption, kind in rows:
            if kind == "wide":
                parts.append(f"**({panel_letter(i, 'a')})** {caption}")
                i += 1
        first_group_row = i
        per_row = len(views)
        for v, (_panels, caption, _kind) in enumerate(views):
            letters = [panel_letter(first_group_row + g * per_row + v, 'a') for g in range(len(names))]
            which = ", ".join(f"({x}) {n}" for x, n in zip(letters, names))
            parts.append(f"**({', '.join(letters)})** {caption} One panel per group: {which}.")
        parts.append("Each row is one group: " + "; ".join(
            f"{n} {panel_letter(first_group_row + g * per_row, 'a')}–"
            f"{panel_letter(first_group_row + g * per_row + per_row - 1, 'a')}"
            for g, n in enumerate(names)) + ".")
        return "\n".join(parts)
    for panels, caption, kind in rows:
        if kind == "wide":
            parts.append(f"**({panel_letter(i, 'a')})** {caption}")
            i += 1
            continue
        letters = [panel_letter(i + k, 'a') for k in range(len(panels))]
        which = ", ".join(f"({x}) {n}" for x, n in zip(letters, names))
        parts.append(f"**({letters[0]}–{letters[-1]})** {caption} One panel per group: {which}.")
        i += len(panels)
    return "\n".join(parts)
