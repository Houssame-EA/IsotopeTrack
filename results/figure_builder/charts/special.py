"""Special panels: ternary diagrams, free text, user Python code and stored mass spectra."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.axes import style_axes
from results.figure_builder.core.colorbars import add_colorbar
from results.figure_builder.core.colors import (
    cmap_name,
    edge_kwargs,
    ink,
    panel_palette,
)
from results.figure_builder.core.expressions import (
    ExpressionError,
    evaluate,
    plain,
    pretty,
)
from results.figure_builder.core.groups import resolve_groups
from results.figure_builder.core.legends import add_legend, label_n
from results.figure_builder.core.values import float_or_none

TERNARY_FILTERS = {'any': 'At least one of the three', 'all': 'All three present',
                   'exact': 'Exactly these three (nothing else)'}
"""Which particles a ternary diagram keeps."""

TERNARY_TEXT_STATS = {'mean': 'Mean ± SD', 'median': 'Median (IQR)'}
"""How the composition written on a ternary diagram is summarised."""

TERNARY_TEXT_POSITIONS = {'upper left': 'Top left', 'upper right': 'Top right',
                          'stars': 'Next to each mean point'}
"""Where the composition text of a ternary diagram goes."""


def draw_ternary(fig, ax, panel, table, report, style):
    """Ternary composition plot of three expressions (normalised per particle).

    As in the Ternary node, particles can be required to contain one, all or
    exactly the three corner elements; points can be coloured by any value;
    and each group's mean composition can be marked with a star and reported
    with its spread and the share of the particle the three corners cover.
    The same numbers can be written on the figure (see :func:`_composition_text`).
    """
    if not all((panel.get(k) or '').strip() for k in 'abc'):
        raise ExpressionError('Set the three corner expressions A, B and C')
    a, b, c = (np.nan_to_num(evaluate(panel[k], table), nan=0.0) for k in 'abc')
    a, b, c = np.clip(a, 0, None), np.clip(b, 0, None), np.clip(c, 0, None)
    s = a + b + c
    mode = panel.get('tern_filter', 'any')
    present = (a > 0).astype(int) + (b > 0) + (c > 0)
    keep = s > 0
    if mode == 'all':
        keep &= present == 3
    elif mode == 'exact':
        keep &= (present == 3) & (table.column('n_elements') == 3)
    groups = resolve_groups(panel, table)
    size = float(panel.get('marker_size') or 12)
    marker = panel.get('marker') or 'o'
    cvals = evaluate(panel['color_by'], table) if (panel.get('color_by') or '').strip() else None
    norm = None
    if cvals is not None:
        from matplotlib.colors import LogNorm, Normalize
        ok = cvals[np.isfinite(cvals) & keep]
        if panel.get('cbar_log') and (ok > 0).any():
            norm = LogNorm(vmin=float(ok[ok > 0].min()), vmax=float(ok.max()))
        elif ok.size:
            norm = Normalize(vmin=float(ok.min()), vmax=float(ok.max()))
    total = 0
    mappable = None
    stars = []
    prefix = corner_prefix(panel)
    tot_all = (table.view(prefix) if prefix else table).column('total') if len(table) else np.zeros(0)
    names = [panel.get(f'{k}_label') or plain(pretty(panel[k], table, style, with_unit=False))
             for k in 'abc']
    short = [_short_name(panel, k, n) for k, n in zip('abc', names)]
    blocks = []
    for g in groups:
        m = g.mask & keep
        if cvals is not None:
            m &= np.isfinite(cvals)
        if not m.any():
            continue
        total += int(m.sum())
        ta, tb, tc = a[m] / s[m], b[m] / s[m], c[m] / s[m]
        kw = dict(s=size, marker=marker, alpha=float(panel.get('alpha') or 0.7), rasterized=True,
                  label=label_n(g, int(m.sum()), panel),
                  **(edge_kwargs(panel) if marker not in ('+', 'x', '.') else {}))
        if cvals is not None:
            mappable = ax.scatter(ta, tb, tc, c=cvals[m], cmap=cmap_name(panel), norm=norm, **kw)
        else:
            ax.scatter(ta, tb, tc, color=g.color, **kw)
        mean = np.array([ta.mean(), tb.mean(), tc.mean()])
        if panel.get('tern_text'):
            blocks.append(_composition_block(panel, g, short, (a[m], b[m], c[m]), s[m],
                                             tot_all[m] if tot_all.size else None, mean,
                                             _percent_unit(panel, table)))
        if panel.get('tern_mean'):
            sd = np.array([ta.std(ddof=1), tb.std(ddof=1), tc.std(ddof=1)]) if ta.size > 1 else np.zeros(3)
            stars.append((g, mean))
            cover = ''
            if tot_all.size:
                with np.errstate(all='ignore'):
                    share = 100 * s[m] / tot_all[m]
                share = share[np.isfinite(share)]
                if share.size:
                    cover = f'; the three cover {np.mean(share):.1f} ± {np.std(share):.1f}% of the particle'
            report.stats.append(f'{g.label}: mean composition ' + ', '.join(
                f'{n} {100 * mu:.1f} ± {100 * sdv:.1f}%' for n, mu, sdv in zip(names, mean, sd))
                + f' (n = {ta.size}){cover}')
    _draw_references(ax, panel, table, report)
    for g, mean in stars:
        ax.scatter([mean[0]], [mean[1]], [mean[2]], marker='*', s=size * 14 + 120, color=g.color,
                   edgecolors=ink('#111827'), linewidths=1.0, zorder=10)
    if blocks:
        _composition_text(fig, ax, panel, blocks)
    ax.set_tlabel(panel.get('a_label') or pretty(panel['a'], table, style))
    ax.set_llabel(panel.get('b_label') or pretty(panel['b'], table, style))
    ax.set_rlabel(panel.get('c_label') or pretty(panel['c'], table, style))
    if panel.get('grid'):
        ax.grid(True, color='#e5e5e5', lw=0.6)
    if panel.get('title'):
        ax.set_title(panel['title'], pad=24)
    report.counts[panel['id']] = total
    if total == 0:
        raise ExpressionError('No particle passes the ternary filter')
    if mappable is not None:
        add_colorbar(fig, ax, mappable, panel, report, pretty(panel['color_by'], table, style))
    add_legend(ax, panel, default_loc='ternary')


def corner_prefix(panel) -> str | None:
    """The quantity prefix the three corners share (``'moles'``, ``'mass'``, ...), or None.

    Corners written without a prefix use the figure's default quantity, so
    None also means "the default"; the particle total is then read in it.
    """
    import re

    from results.figure_builder.core.expressions import QUANTITY_PREFIXES
    found = set()
    for k in 'abc':
        m = re.match(r'^\s*(\w+):', panel.get(k) or '')
        found.add(m.group(1) if m and m.group(1) in QUANTITY_PREFIXES else None)
    return found.pop() if len(found) == 1 else None


def _percent_unit(panel, table) -> str:
    """``'mol %'``, ``'mass %'`` or ``'%'`` for percentages of the corners' quantity."""
    prefix = corner_prefix(panel) or getattr(table, 'default_prefix', None)
    return {'moles': 'mol %', 'pmoles': 'mol %', 'mass': 'mass %', 'pmass': 'mass %'}.get(prefix, '%')


def _summary(values, how):
    """``(centre, text)`` of percentages, as mean ± SD or median (IQR)."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if not v.size:
        return float('nan'), 'n/a'
    if how == 'median':
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        return float(med), f'{med:.1f} ({q1:.1f}–{q3:.1f})'
    sd = float(np.std(v, ddof=1)) if v.size > 1 else 0.0
    return float(np.mean(v)), f'{np.mean(v):.1f} ± {sd:.1f}'


def _short_name(panel, key, fallback):
    """The corner's name in the composition text: its label, or the element as typed (``Fe``, ``56Fe``)."""
    import re
    if panel.get(f'{key}_label'):
        return panel[f'{key}_label']
    text = re.sub(r'^\s*\w+:', '', panel.get(key) or '').strip()
    return text if re.fullmatch(r'\d*[A-Z][a-z]?\d*', text) else fallback


def _composition_block(panel, group, names, corners, corner_sum, particle_total, mean, unit):
    """The lines written on a ternary diagram for one group.

    Args:
        panel (dict): Panel settings (``tern_text_*``).
        group: The group (label and colour).
        names (list): Short names of the three corners.
        corners (tuple): The three corner values of each kept particle.
        corner_sum (np.ndarray): Their sum per particle.
        particle_total (np.ndarray | None): Each particle's total in the same quantity.
        mean (np.ndarray): Mean composition, where the text goes next to the star.
        unit (str): ``'mol %'``, ``'mass %'`` or ``'%'``.

    Returns:
        dict: ``color``, ``title``, ``lines``, ``short`` (one line with the
        mean composition, for the text next to the star) and ``at`` (the
        mean point).
    """
    how = panel.get('tern_text_stat') or 'mean'
    n = int(corner_sum.size)
    title = str(group.label) + (f'  (n = {n})' if panel.get('tern_text_n', True) else '')
    three = '+'.join(names)
    show_corners = panel.get('tern_text_corners', True)
    show_particle = bool(panel.get('tern_text_particle')) and particle_total is not None
    lines = []
    with np.errstate(all='ignore'):
        of_three = [_summary(100 * v / corner_sum, how) for v in corners]
        of_particle = ([_summary(100 * v / particle_total, how) for v in corners]
                       if show_particle else None)
        if show_corners and show_particle:
            lines.append(f'{unit}: of {three} | of the particle')
            lines += [f'{name}  {a[1]} | {b[1]}' for name, a, b in zip(names, of_three, of_particle)]
        elif show_corners:
            lines += [f'{name}  {a[1]} {unit}' for name, a in zip(names, of_three)]
        elif show_particle:
            lines += [f'{name}  {b[1]} {unit} of the particle' for name, b in zip(names, of_particle)]
        if panel.get('tern_text_cover', True) and particle_total is not None:
            cover = _summary(100 * corner_sum / particle_total, how)[1]
            lines.append(f'{three} in the particle: {cover} {unit}')
    short = f'{group.label}: ' + ' · '.join(
        f'{name} {100 * v:.0f}' for name, v in zip(names, mean)) + f' {unit}'
    return {'color': group.color, 'title': title, 'lines': lines, 'short': short, 'at': mean}


def _composition_text(fig, ax, panel, blocks):
    """Write each group's composition on a ternary diagram.

    In a top corner of the panel the groups are stacked, each headed by its
    name in the group's colour. Next to the mean points each group gets one
    line (its mean composition, the star's position) beside its star, so
    groups with close means stay readable. The letters are outlined in the
    figure's colour so they stay readable where they cross the points.
    """
    from matplotlib import transforms
    from matplotlib.offsetbox import AnchoredOffsetbox, TextArea, VPacker
    size = float_or_none(panel.get('tern_text_size')) or panel.get('legend_size') or 'small'
    where = panel.get('tern_text_pos') or 'upper left'
    body = ink('#111827')
    halo = _halo(fig.get_facecolor())
    if where == 'stars':
        shift = transforms.ScaledTranslation(10 / 72, 0, fig.dpi_scale_trans)
        for b in blocks:
            t, l, r = b['at']
            txt = ax.text(t, l, r, b['short'], fontsize=size, color=b['color'],
                          ha='left', va='center', zorder=13, linespacing=1.25,
                          path_effects=halo)
            txt.set_transform(txt.get_transform() + shift)
            txt._fb_cell = True
        return
    parts = []
    for i, b in enumerate(blocks):
        parts.append(TextArea(b['title'], textprops=dict(color=b['color'], fontsize=size,
                                                          fontweight='bold', path_effects=halo)))
        if b['lines']:
            parts.append(TextArea('\n'.join(b['lines']),
                                  textprops=dict(color=body, fontsize=size, linespacing=1.3,
                                                 path_effects=halo)))
        if i < len(blocks) - 1:
            parts.append(TextArea(' ', textprops=dict(fontsize=size)))
    x, y, w, _h = (list(panel.get('rect') or [0, 0, 1, 1]) + [0, 0, 1, 1])[:4]
    pad = 0.01
    anchor = (x + pad, 1 - y - pad) if where == 'upper left' else (x + w - pad, 1 - y - pad)
    box = AnchoredOffsetbox(loc=where, child=VPacker(children=parts, align='left', pad=0, sep=2),
                            frameon=False, bbox_to_anchor=anchor, bbox_transform=fig.transFigure,
                            borderpad=0.0)
    box.set_zorder(13)
    ax.add_artist(box)


def corner_basis(panel, table) -> str | None:
    """``'moles'`` or ``'mass'`` when all three corners are single elements in that basis.

    Reference points are only comparable with particles plotted in moles or
    mass; counts depend on each isotope's sensitivity.
    """
    import re

    from results.figure_builder.core.expressions import QUANTITY_PREFIXES
    from results.figure_builder.core.references import symbol_of
    bases = set()
    for k in 'abc':
        expr = (panel.get(k) or '').strip()
        m = re.match(r'^(\w+):', expr)
        prefix = m.group(1) if m and m.group(1) in QUANTITY_PREFIXES else table.default_prefix
        try:
            symbol_of(expr)
        except ValueError:
            return None
        bases.add({'moles': 'moles', 'pmoles': 'moles', 'mass': 'mass', 'pmass': 'mass'}.get(prefix))
    return bases.pop() if len(bases) == 1 and None not in bases else None


def _halo(color='white'):
    """Outline (white by default) that keeps a label readable over dense points."""
    from matplotlib import patheffects
    return [patheffects.withStroke(linewidth=2.6, foreground=color)]


def _draw_references(ax, panel, table, report):
    """Mark reference minerals, the upper crust and a bulk value on a ternary.

    Each reference is placed from its formula (or the crust table) in the
    same basis as the corners, so the points sit where a particle of that
    composition would. Nothing is drawn, and the report says why, when the
    corners are not single elements in moles or mass.
    """
    from results.figure_builder.core import references as R
    entries = R.split_entries(panel.get('tern_refs') or '')
    bulk_text = (panel.get('tern_bulk') or '').strip()
    if not entries and not bulk_text:
        return
    basis = corner_basis(panel, table)
    color = panel.get('tern_ref_color') or '#1f2937'
    if entries:
        if basis is None:
            report.stats.append('Reference minerals need the three corners as single elements '
                                'in moles or mass (e.g. moles:Al), so they were not drawn')
        else:
            symbols = [R.symbol_of(panel[k]) for k in 'abc']
            placed = []
            in_legend = bool(panel.get('marks_in_legend'))
            drawn = []
            for k, (label, ref) in enumerate(entries):
                try:
                    t, l, r = R.composition(ref, symbols, basis)
                except ValueError as exc:
                    report.stats.append(f'Reference {label}: {exc}')
                    continue
                if in_legend:
                    from results.figure_builder.charts.overlays import (
                        SOURCE_COLORS,
                        SOURCE_MARKERS,
                    )
                    drawn.append(ax.scatter([t], [l], [r], marker=SOURCE_MARKERS[k % len(SOURCE_MARKERS)],
                                            s=52, facecolor='white', linewidths=1.6, zorder=11,
                                            edgecolor=SOURCE_COLORS[k % len(SOURCE_COLORS)], label=label))
                else:
                    ax.scatter([t], [l], [r], marker='D', s=46, color=color, edgecolors='white',
                               linewidths=0.8, zorder=11)
                    txt = ax.text(t, l, r, f'  {label}', fontsize='small', color=color, ha='left',
                                  va='center', zorder=12, path_effects=_halo())
                    txt._fb_cell = True
                placed.append(f'{label} ({100 * t:.0f}/{100 * l:.0f}/{100 * r:.0f} %)')
            if drawn:
                from results.figure_builder.core.legends import merge_legend
                merge_legend(ax, panel, drawn)
            if placed:
                report.stats.append(f'Reference points ({basis} basis): ' + ', '.join(placed))
    if bulk_text:
        try:
            parts = [float(x) for x in bulk_text.replace(';', ',').split(',')]
            if len(parts) != 3 or min(parts) < 0 or sum(parts) <= 0:
                raise ValueError
        except ValueError:
            report.stats.append('Bulk value: give three non-negative numbers, A, B, C')
            return
        t, l, r = (x / sum(parts) for x in parts)
        ax.plot([t], [l], [r], marker='o', ms=11, fillstyle='left', color='#dc2626',
                markeredgecolor=ink('#111827'), markerfacecoloralt='white', linestyle='none', zorder=12)
        txt = ax.text(t, l, r, '   bulk', fontsize='small', color='#dc2626', ha='left', va='center',
                      zorder=12, path_effects=_halo())
        txt._fb_cell = True


def draw_text(fig, ax, panel, table, report, style):
    """A free text block, e.g. a caption or a method note.

    The words wrap to the panel's width; see
    :mod:`results.figure_builder.core.richtext` for the markup.
    """
    from results.figure_builder.core import richtext
    ax.axis('off')
    size = float_or_none(panel.get('text_size')) or None
    richtext.draw(ax, panel.get('text') or '', size, isotopes=style == 'isotope',
                  known=getattr(table, 'labels', None) or None)
    if panel.get('title'):
        ax.set_title(panel['title'])


def draw_code(fig, ax, panel, table, report, style):
    """Run the user's own matplotlib code against this panel's axes."""
    import pandas as pd
    from scipy import stats
    code = panel.get('code') or ''
    if not code.strip():
        raise ExpressionError('Write some Python in the code box (see the example)')
    df = table.dataframe()
    groups = resolve_groups(panel, table)
    pal = panel_palette(panel)
    ns = {
        'ax': ax, 'fig': fig, 'np': np, 'pd': pd, 'stats': stats,
        'df': df, 'labels': list(table.labels),
        'groups': {g.label: df[g.mask] for g in groups},
        'group_colors': {g.label: g.color for g in groups},
        'color': lambda i: pal[int(i) % len(pal)],
        'col': lambda expr: evaluate(expr, table),
        'report': report.stats.append,
    }
    exec(compile(code, f'<panel {panel["id"]}>', 'exec'), ns)
    report.counts[panel['id']] = len(df)


SPECTRUM_MARK_COLOR = '#d62728'
"""Colour of the lines marking possible interfering species."""


def isotope_text(label: str) -> str:
    """Write ``"56Fe"`` with a superscript mass number for matplotlib."""
    import re
    m = re.match(r'^(\d+)([A-Za-z]+)$', str(label or ''))
    return f'$^{{{m.group(1)}}}${m.group(2)}' if m else str(label or '')


def draw_spectrum(fig, ax, panel, table, report, style):
    """Zoomed resolved mass spectrum that an Insights spectrum card stored in the panel.

    One line per sample, the integration window shaded, the isotope's exact
    mass as a solid grey line and each possible interfering species as a
    dashed red one. With ``spec_normalise`` every sample is scaled to its highest point,
    so samples measured with different amounts of signal compare by shape.
    """
    traces = panel.get('spectra') or {}
    names = [n for n in traces if (traces[n] or {}).get('mz')]
    if not names:
        raise ExpressionError('This panel shows a spectrum stored by an Insights spectrum card; '
                              'add it from that card')
    pal = panel_palette(panel)
    normalise = bool(panel.get('spec_normalise'))
    lw = float(panel.get('line_width') or 1.4)
    window = panel.get('spec_window') or []
    if len(window) == 2:
        ax.axvspan(float(window[0]), float(window[1]), color=pal[0], alpha=0.12, lw=0, zorder=0,
                   label='Integration window')
    lo, hi = np.inf, -np.inf
    for i, name in enumerate(names):
        mz = np.asarray(traces[name]['mz'], dtype=float)
        y = np.asarray(traces[name]['y'], dtype=float)
        if normalise and y.size and y.max() > 0:
            y = y / y.max()
        color = (panel.get('color') or pal[0]) if len(names) == 1 else pal[i % len(pal)]
        ax.plot(mz, y, color=color, lw=lw, zorder=3, label=name if len(names) > 1 else None)
        if mz.size:
            lo, hi = min(lo, float(mz.min())), max(hi, float(mz.max()))
    exact = float_or_none(panel.get('spec_exact'))
    if exact is not None:
        ax.axvline(exact, color=ink('#374151'), lw=1.1, zorder=2,
                   label=f"{isotope_text(panel.get('spec_label'))} {exact:.3f}".strip())
    for mark in panel.get('spec_marks') or []:
        mz = float_or_none(mark.get('mz'))
        if mz is not None:
            ax.axvline(mz, color=SPECTRUM_MARK_COLOR, lw=1.1, ls='--', zorder=2,
                       label=f"{mark.get('label', '')} {mz:.3f}".strip())
    if np.isfinite(lo):
        ax.set_xlim(lo, hi)
    if panel.get('log_y'):
        ax.set_yscale('log')
    else:
        ax.set_ylim(bottom=0)
    report.counts[panel['id']] = len(names)
    style_axes(ax, panel, table, style, '', '')
    if not panel.get('x_label'):
        ax.set_xlabel('m/z')
    if not panel.get('y_label'):
        ax.set_ylabel('Scaled to highest point' if normalise
                      else (panel.get('spec_units') or 'Intensity'))
    add_legend(ax, panel, min_items=1)
