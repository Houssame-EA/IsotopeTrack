"""The figure of a finding: its panels, their places and the text below them."""

from __future__ import annotations

from core.sample_names import shortened
from results.insights import evidence as ev
from results.insights.figures.between import (
    between_groups,
    described_between,
    for_clusters,
    only_group,
    single_focus,
)
from results.insights.figures.context import FigureContext, limits_sentence
from results.insights.figures.correlation import (
    correlation_story,
    matrix_story,
    network_story,
)
from results.insights.figures.designs import (
    BETWEEN_DESIGNS,
    DESIGNS,
    ISOTOPE_DESIGNS,
    SHORT_FIGURES,
)
from results.insights.figures.group_rows import by_groups, group_names
from results.insights.figures.isotopes import isotope_saturation_story
from results.insights.figures.layout import (
    CAPTION_SIZE,
    GROUP_ROW_VIEWS,
    MAX_PANELS,
    arrange,
    caption_text,
    legend_text,
    rows_caption,
    rows_layout,
    short_caption,
    story_layout,
    window_note,
)
from results.insights.figures.particles import composition_story, size_trend_story
from results.insights.figures.samples import series_layout, series_story, time_story
from results.insights.figures.types import (
    clusters_story,
    particle_type_story,
    types_overview_story,
)


def about_all_samples(s) -> bool:
    """Whether the figure of a finding compares all samples, and not only those that the finding names."""
    return (s.explain_key or s.category) in SHORT_FIGURES


def figure_for(s, ctx: FigureContext) -> dict | None:
    """Build the figure that tells a finding's story, panels a to f with a legend.

    The panels follow the finding's story in order: the pattern, the
    evidence, the meaning, then the limits. A caption panel under them
    opens with the conclusion, the finding's title and what was found,
    lists the checks the figure ran, each passed, failed or undecided, and
    then says what each panel shows, with the finding's own numbers (see
    :func:`~results.insights.figures.layout.legend_text`). When the figure's particles fall into two or
    more groups, every view compares them (see :func:`~results.insights.figures.group_rows.by_groups`) and the
    legend says whether the finding holds in each group.

    Args:
        s: The finding (:class:`~results.insights.suggestion.Suggestion`).
        ctx: What the data offers the figure.

    Returns:
        A full Figure Builder spec, or ``None`` when the finding has no
        design or lacks the elements its design needs.
    """
    from results.figure_builder.core.spec import (
        default_spec,
        make_panel,
        normalise_spec,
    )

    key = s.explain_key or s.category
    short_figure = None if ctx.clusters else SHORT_FIGURES.get(key)
    if short_figure is not None:
        page = short_figure(s, ctx)
        if page is not None:
            return page
    design = DESIGNS.get(key) or DESIGNS.get(s.category)
    if design is None:
        return None
    ctx.checks = ev.Checks()
    if design is correlation_story and len(s.elements) < 2:
        design = matrix_story
    elif design not in (composition_story, time_story, size_trend_story, network_story, matrix_story, series_story,
                        clusters_story) and not s.elements:
        return None
    full = ctx.table
    single = single_focus(ctx)
    if single:
        ctx.table = only_group(full, single)
    try:
        if design in ISOTOPE_DESIGNS:
            from results.figure_builder.core.isotopes import natural_ratio
            story = design(s, ctx, natural_ratio(s.elements[0], s.elements[1]))
        else:
            story = design(s, ctx)
    except (IndexError, KeyError):
        return None
    finally:
        ctx.table = full
    story = [(panel, caption) for panel, caption in story if panel][:MAX_PANELS]
    if not story:
        return None
    short = design in ISOTOPE_DESIGNS
    if short:
        story = [(panel, short_caption(panel)) for panel, _c in story]
    names = (group_names(ctx) if design not in (types_overview_story, particle_type_story, series_story,
                                                clusters_story, isotope_saturation_story) else [])
    if ctx.clusters and names:
        story, names = for_clusters(s, ctx, design, story, names), []
    if names:
        rows = by_groups(story, names, ctx)
        views = [r for r in rows if r[2] == "split"][:GROUP_ROW_VIEWS]
        rows, mode = arrange(rows, names, design in BETWEEN_DESIGNS)
        body = rows_caption(rows, names, views if mode == "groups" else None)
        notes = [between_groups(s, ctx, design, names)]
        flat = [panel for panels, _c, _k in rows for panel in panels]
    else:
        body = caption_text([c for _p, c in story])
        notes = [described_between(s, ctx, design, ctx.focus_all)] if ctx.clusters else []
        if single:
            notes.insert(0, f"Measured values are those of {single}, where the finding holds.")
        flat = [panel for panel, _c in story]
    if short:
        notes = ([f"Measured values are those of {single}, where the finding holds."] if single
                 else []) + [window_note(s, ctx)]
    else:
        notes.append(limits_sentence(ctx))
    legend = shortened(legend_text(s, body, notes, ctx.checks), ctx.names)
    if names:
        rects, caption_rect, width, height = rows_layout(rows, len(names), legend, pair_all=short)
    elif design is series_story:
        rects, caption_rect, width, height = series_layout(legend)
    else:
        rects, caption_rect, width, height = story_layout(len(story), legend)
    spec = default_spec()
    spec["figure"].update({"width": width, "height": height, "panel_letters": True})
    spec["data_type"] = ((s.config or {}).get("data_type") or "Counts"
                         if design in (types_overview_story, particle_type_story) else "Counts")
    spec["figure"]["sample_names"] = {name: short for name, short in ctx.names.items() if name != short}
    panels = [make_panel(rect=list(rects[i]), **{**panel, "title": shortened(panel.get("title") or "", ctx.names)})
              for i, panel in enumerate(flat)]
    panels.append(make_panel(rect=list(caption_rect), kind="text", caption=True,
                             text=legend,
                             text_size=CAPTION_SIZE, panel_bg="#ffffff"))
    spec["panels"] = panels
    return normalise_spec(spec)
