"""Extras drawn on scatter panels: group ellipses and hulls, trend curves, marginals and a zoom inset."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.colors import ink
from results.figure_builder.core.density import density_on
from results.figure_builder.core.expressions import pretty
from results.figure_builder.core.report import handles
from results.figure_builder.core.values import bin_edges, float_or_none, numbers

ELLIPSES = {
    'none': 'None', '1sd': '68% (1 SD) ellipse', '2sd': '95% ellipse', '3sd': '99% ellipse',
    'mean95': 'Group value and its 95% ellipse',
}
"""Confidence ellipses that can surround each group.

The first three enclose that share of a group's particles. ``mean95``
encloses where the group's own value lies: far smaller, and what tells two
groups, or a group and a reference, apart.
"""

ELLIPSE_P = {'1sd': 0.6827, '2sd': 0.95, '3sd': 0.99}

TRENDS = {'none': 'None', 'median': 'Running median', 'mean': 'Running mean'}
"""Smooth curves that can follow each group."""

MARGINALS = {'none': 'None', 'hist': 'Histograms', 'kde': 'Smooth curves (KDE)', 'box': 'Box plots'}
"""What can be drawn along the top and right edges of a scatter."""

MARGINAL_UNITS = {'same': 'Same as the axes', 'mass': 'Mass (fg)', 'd': 'Diameter (nm)',
                  'moles': 'Moles (fmol)'}
"""The quantity the edge plots of a scatter can show."""

UNIT_SUFFIX = {'mass': 'mass (fg)', 'd': 'diameter (nm)', 'moles': 'moles (fmol)'}

INSET_LOCS = {'upper left': 'Upper left', 'upper right': 'Upper right',
              'lower left': 'Lower left', 'lower right': 'Lower right'}
"""Where a zoom inset can go."""


def _to_space(v, log):
    return np.log10(v) if log else v


def _from_space(v, log):
    return 10 ** v if log else v


def _axis_estimate(panel, table, key, values, index):
    """Estimate one axis of a scatter panel on a group's drawn particles."""
    from results.figure_builder.core import estimates
    from results.figure_builder.core.expressions import evaluate
    den = estimates.denominator(panel.get(key) or '')
    if den is None or table is None or index is None:
        return estimates.estimate(values)
    weights = np.asarray(evaluate(den, table), dtype=float)[index]
    return estimates.estimate(values, weights)


def draw_group_values(ax, panel, data, table=None, index=None, report=None):
    """Each group's own value on both axes, with the 95% ellipse of that value.

    An axis that is a ratio is estimated as the ratio of its summed signals,
    anything else by its mean (see
    :mod:`results.figure_builder.core.estimates`); the ellipse follows from
    how the two estimates vary together over the particles. The values are
    reported under Statistics and the marker stands for its group in the
    legend, in place of the group's points.

    Args:
        data: ``[(group, x, y), ...]`` of the points drawn for each group.
        table: The particle table, to read a ratio's denominator.
        index: Group key to the table rows of its drawn points.
        report: Where the values are reported.
    """
    from results.figure_builder.core import estimates
    for g, x, y in data:
        rows = (index or {}).get(g.key)
        if rows is not None and len(rows) != len(x):
            rows = None
        ex = _axis_estimate(panel, table, 'x', x, rows)
        ey = _axis_estimate(panel, table, 'y', y, rows)
        if ex is None or ey is None or ex.n != ey.n:
            continue
        ring = estimates.ellipse(ex, ey)
        if ring is not None:
            ax.fill(ring[0], ring[1], color=g.color, alpha=0.3, lw=0, zorder=6)
            ax.plot(ring[0], ring[1], color=g.color, lw=1.5, zorder=7)
        for points in ax.collections:
            if str(points.get_label()).startswith(f'{g.label} (n=') or points.get_label() == g.label:
                points.set_label('_nolegend_')
        ax.scatter([ex.value], [ey.value], s=34, color=g.color, edgecolors='white', linewidths=1.0,
                   zorder=8, label=f'{g.label} (n={ex.n:,}): value and 95% ellipse')
        if report is not None:
            report.stats.append(f'{g.label}: x = {estimates.fmt_pm(ex.value, ex.half)}, '
                                f'y = {estimates.fmt_pm(ey.value, ey.half)} (95% intervals, '
                                f'n = {ex.n:,})')
            record = report.artists.setdefault(panel['id'], {})
            record.setdefault('group_values', []).append(
                (g.label, ex.value, ex.half, ey.value, ey.half, ex.n))


def draw_group_shapes(ax, panel, data, log_x, log_y, table=None, index=None, report=None):
    """Confidence ellipses and convex hulls around each group of points.

    Args:
        data: ``[(group, x, y), ...]`` of the points drawn for each group.
        table: The particle table, for the ``mean95`` ellipse.
        index: Group key to the table rows of its drawn points, for the same.
        report: Where the ``mean95`` values are reported.
    """
    level = panel.get('ellipse', 'none')
    hull = bool(panel.get('hull'))
    if level == 'none' and not hull:
        return
    if level == 'mean95':
        draw_group_values(ax, panel, data, table, index, report)
    from scipy import stats
    for g, x, y in data:
        if x.size < 3:
            continue
        tx, ty = _to_space(x, log_x), _to_space(y, log_y)
        if level in ELLIPSE_P and x.size >= 3:
            cov = np.cov(tx, ty)
            if np.all(np.isfinite(cov)) and np.linalg.det(cov) > 0:
                vals, vecs = np.linalg.eigh(cov)
                k = np.sqrt(stats.chi2.ppf(ELLIPSE_P[level], 2))
                a = np.linspace(0, 2 * np.pi, 200)
                circle = np.vstack([np.cos(a), np.sin(a)])
                pts = vecs @ (np.sqrt(np.maximum(vals, 0))[:, None] * k * circle)
                ex = _from_space(pts[0] + tx.mean(), log_x)
                ey = _from_space(pts[1] + ty.mean(), log_y)
                ax.fill(ex, ey, color=g.color, alpha=0.1, lw=0, zorder=1)
                ax.plot(ex, ey, color=g.color, lw=1.4, zorder=4)
                ax.scatter([_from_space(tx.mean(), log_x)], [_from_space(ty.mean(), log_y)], marker='+',
                           s=70, color=g.color, linewidths=1.6, zorder=5)
        if hull and x.size >= 3:
            try:
                from scipy.spatial import ConvexHull
                pts = np.column_stack([tx, ty])
                h = ConvexHull(pts)
            except Exception:
                continue
            ring = np.r_[h.vertices, h.vertices[:1]]
            hx, hy = _from_space(pts[ring, 0], log_x), _from_space(pts[ring, 1], log_y)
            ax.fill(hx, hy, color=g.color, alpha=0.08, lw=0, zorder=1)
            ax.plot(hx, hy, color=g.color, lw=1.0, ls='--', zorder=4)


def draw_trends(ax, panel, data, log_x, log_y):
    """Running median or mean of Y in bins of X, one curve per group."""
    mode = panel.get('trend', 'none')
    if mode not in ('median', 'mean'):
        return
    from matplotlib import patheffects
    lw = float(panel.get('line_width') or 1.6) + 0.6
    nb = max(4, min(60, int(panel.get('trend_bins') or 15)))
    for g, x, y in data:
        if x.size < 8:
            continue
        edges = bin_edges(x, nb, log_x)
        idx = np.clip(np.digitize(x, edges) - 1, 0, len(edges) - 2)
        cx, cy = [], []
        for b in range(len(edges) - 1):
            sel = idx == b
            if np.count_nonzero(sel) < 4:
                continue
            ty = _to_space(y[sel], log_y)
            cx.append(_from_space(np.median(_to_space(x[sel], log_x)), log_x))
            cy.append(_from_space(np.median(ty) if mode == 'median' else np.mean(ty), log_y))
        if len(cx) >= 2:
            ax.plot(cx, cy, color=g.color, lw=lw, zorder=6, solid_capstyle='round',
                    path_effects=[patheffects.withStroke(linewidth=lw + 2.6, foreground='white')])


def fit_band(ax, fx, fy, res, color, log_x, log_y):
    """95% confidence band of a least-squares line (computed in plotted space)."""
    from scipy import stats
    n = fx.size
    if n < 4:
        return
    xs = np.linspace(fx.min(), fx.max(), 120)
    yhat = res.intercept + res.slope * xs
    resid = fy - (res.intercept + res.slope * fx)
    s = np.sqrt(np.sum(resid ** 2) / (n - 2))
    sxx = np.sum((fx - fx.mean()) ** 2)
    if sxx <= 0:
        return
    half = stats.t.ppf(0.975, n - 2) * s * np.sqrt(1 / n + (xs - fx.mean()) ** 2 / sxx)
    ax.fill_between(_from_space(xs, log_x), _from_space(yhat - half, log_y), _from_space(yhat + half, log_y),
                    color=color, alpha=0.16, lw=0, zorder=4)


def _marginal_hist(mx, values, log, color, bins, vertical, edges):
    counts, _ = np.histogram(values, edges)
    if counts.sum() == 0:
        return
    dens = counts / counts.sum()
    if vertical:
        mx.stairs(dens, edges, orientation='horizontal', fill=True, color=color, alpha=0.3)
        mx.stairs(dens, edges, orientation='horizontal', color=color, lw=1.0)
    else:
        mx.stairs(dens, edges, fill=True, color=color, alpha=0.3)
        mx.stairs(dens, edges, color=color, lw=1.0)


def _marginal_kde(mx, values, log, color, vertical, lo, hi):
    t = _to_space(values, log)
    if t.size < 3 or np.ptp(t) == 0:
        return
    grid = np.linspace(lo, hi, 200)
    d = density_on(t, grid)
    xs = _from_space(grid, log)
    if vertical:
        mx.fill_betweenx(xs, 0, d, color=color, alpha=0.25, lw=0)
        mx.plot(d, xs, color=color, lw=1.2)
    else:
        mx.fill_between(xs, 0, d, color=color, alpha=0.25, lw=0)
        mx.plot(xs, d, color=color, lw=1.2)


def _boxplot(axes, values, position, vertical, style):
    """One box, using ``orientation`` where matplotlib has it and ``vert`` otherwise."""
    try:
        axes.boxplot([values], positions=[position],
                     orientation='vertical' if vertical else 'horizontal', **style)
    except TypeError:
        axes.boxplot([values], positions=[position], vert=vertical, **style)


def _marginal_data(panel, data, table, report):
    """The plotted particles' X and Y in the quantity the edge plots are asked to show.

    The same particles as the scatter are used; only the quantity a bare
    isotope name means changes, so ``Fe`` becomes the Fe mass, diameter or
    moles. Returns ``None`` when the edges use the axes' own quantity, or
    when the particles carry no values in the one asked for.
    """
    unit = panel.get('marginals_unit') or 'same'
    if unit == 'same' or table is None:
        return None
    from results.figure_builder.core.expressions import evaluate
    view = table.view(unit)
    try:
        xq = np.asarray(evaluate(panel['x'], view), dtype=float)
        yq = np.asarray(evaluate(panel['y'], view), dtype=float)
    except Exception as exc:
        report.stats.append(f'Edges in {_shown(MARGINAL_UNITS[unit]).lower()}: {exc}')
        return None
    points = handles(report, panel).get('points') or []
    out = []
    for (g, _x, _y), pts in zip(data, points):
        idx = np.asarray(pts['index'])
        out.append((g, xq[idx], yq[idx]))
    allx = np.concatenate([x for _g, x, _y in out]) if out else np.array([])
    if not np.any(np.isfinite(allx) & (allx > 0)):
        report.stats.append(f'Edges in {_shown(MARGINAL_UNITS[unit]).lower()}: these particles have no '
                            'such values, so the edges use the axes\' quantity')
        return None
    return out


def _shown(text):
    """*text* with its base unit shown in the app's chosen unit."""
    from utils.unit import units
    return units.relabel(text)


def _edge_values(v, log):
    """Values an edge plot can draw: finite, and positive on a log scale."""
    v = np.asarray(v, dtype=float)
    keep = np.isfinite(v) & ((v > 0) if log else True)
    return v[keep]


def _edge_titles(panel, table, style, own):
    """Titles of the top and right edge plots.

    A typed title always wins. Otherwise edges in their own quantity are
    named like the main axes, in that quantity (``$^{56}$Fe mass (fg)``),
    and edges sharing the axes' quantity stay untitled.
    """
    typed = [(panel.get('marg_top_label') or '').strip(), (panel.get('marg_right_label') or '').strip()]
    if not own:
        return typed
    view = table.view(panel['marginals_unit'])
    auto = []
    for expr in (panel['x'], panel['y']):
        try:
            text = pretty(expr, view, style)
        except Exception:
            text = ''
        unit = _shown(UNIT_SUFFIX[panel['marginals_unit']])
        auto.append(text if text.endswith(unit.split(' ')[-1]) else f'{text} {unit}'.strip())
    return [t or a for t, a in zip(typed, auto)]


def add_marginals(fig, ax, panel, data, log_x, log_y, report, table=None, style='isotope'):
    """Distributions of X along the top and of Y along the right edge of a scatter.

    With ``marginals_unit`` the edges show the same particles in mass (fg),
    diameter (nm) or moles (fmol) instead of the axes' quantity. They then
    have their own scale, drawn on their outer side with the unit, since it
    no longer lines up with the scatter's axes. ``marg_top_label`` and
    ``marg_right_label`` replace the edges' automatic titles; a title typed
    for edges that share the axes' quantity is shown too.
    """
    mode = panel.get('marginals', 'none')
    if mode not in ('hist', 'kde', 'box') or not data:
        return
    other = _marginal_data(panel, data, table, report)
    if other is not None:
        data = [(g, _edge_values(x, log_x), _edge_values(y, log_y)) for g, x, y in other]
        data = [(g, x, y) for g, x, y in data if x.size and y.size]
        if not data:
            return
    right_too = not (panel.get('y2') or '').strip()
    p = ax.get_position()
    frac = 0.18
    gap = 0.015
    main_w = p.width * (1 - frac - gap) if right_too else p.width
    main_h = p.height * (1 - frac - gap)
    ax.set_position([p.x0, p.y0, main_w, main_h])
    own = other is not None
    top = fig.add_axes([p.x0, p.y0 + main_h + p.height * gap, main_w, p.height * frac],
                       **({} if own else {'sharex': ax}))
    marg = [top]
    right = None
    if right_too:
        right = fig.add_axes([p.x0 + main_w + p.width * gap, p.y0, p.width * frac, main_h],
                             **({} if own else {'sharey': ax}))
        marg.append(right)
    if own:
        if log_x:
            top.set_xscale('log')
        if log_y and right is not None:
            right.set_yscale('log')
    allx = np.concatenate([x for _g, x, _y in data])
    ally = np.concatenate([y for _g, _x, y in data])
    bins = max(5, min(80, int(panel.get('bins') or 40)))
    ex, ey = bin_edges(allx, bins, log_x), bin_edges(ally, bins, log_y)
    tx_all, ty_all = _to_space(allx, log_x), _to_space(ally, log_y)
    xlo, xhi = tx_all.min(), tx_all.max()
    ylo, yhi = ty_all.min(), ty_all.max()
    for k, (g, x, y) in enumerate(data):
        if mode == 'hist':
            _marginal_hist(top, x, log_x, g.color, bins, False, ex)
            if right is not None:
                _marginal_hist(right, y, log_y, g.color, bins, True, ey)
        elif mode == 'kde':
            _marginal_kde(top, x, log_x, g.color, False, xlo, xhi)
            if right is not None:
                _marginal_kde(right, y, log_y, g.color, True, ylo, yhi)
        else:
            style = {'patch_artist': True, 'widths': 0.6, 'showfliers': False,
                     'boxprops': {'facecolor': g.color, 'alpha': 0.55, 'edgecolor': g.color},
                     'medianprops': {'color': ink('#111827'), 'lw': 1.4},
                     'whiskerprops': {'color': g.color}, 'capprops': {'color': g.color}}
            _boxplot(top, x, k, False, style)
            if right is not None:
                _boxplot(right, y, k, True, style)
    for m in marg:
        m.set_zorder(ax.get_zorder())
        m.set_facecolor('none')
        for side in ('top', 'right', 'left'):
            m.spines[side].set_visible(False)
        m.tick_params(which='both', left=False, bottom=False, labelleft=False, labelbottom=False,
                      top=False, right=False, labeltop=False, labelright=False)
    top.spines['bottom'].set_visible(True)
    top.spines['bottom'].set_color('#9ca3af')
    top_title, right_title = _edge_titles(panel, table, style, own)
    if own:
        top.spines['top'].set_visible(True)
        top.spines['top'].set_color('#9ca3af')
        top.tick_params(axis='x', which='both', top=True, labeltop=True, labelsize='x-small',
                        colors='#4b5563')
        if right is not None:
            right.spines['right'].set_visible(True)
            right.spines['right'].set_color('#9ca3af')
            right.tick_params(axis='y', which='both', right=True, labelright=True,
                              labelsize='x-small', colors='#4b5563')
    if top_title:
        top.xaxis.set_label_position('top')
        top.set_xlabel(top_title, fontsize='x-small', color='#4b5563')
    if right is not None and right_title:
        right.yaxis.set_label_position('right')
        right.set_ylabel(right_title, fontsize='x-small', color='#4b5563')
    if right is not None:
        right.spines['bottom'].set_visible(False)
        right.spines['left'].set_visible(True)
        right.spines['left'].set_color('#9ca3af')
    if mode == 'box':
        top.set_ylim(-0.7, len(data) - 0.3)
        if right is not None:
            right.set_xlim(-0.7, len(data) - 0.3)
    else:
        top.set_ylim(bottom=0)
        if right is not None:
            right.set_xlim(left=0)
    if ax.get_title():
        lift = (p.height * (frac + gap)) / main_h + (0.09 if own else 0.05 if top_title else 0.0)
        ax.set_title(ax.get_title(), y=1 + lift)
    hd = handles(report, panel)
    hd.setdefault('extra_axes', []).extend(marg)
    hd['marg_top'] = top
    if right is not None:
        hd['marg_right'] = right


def add_zoom_inset(ax, panel, report):
    """A magnified copy of part of the scatter, linked to the region it shows."""
    vals = numbers(panel.get('inset_zoom'))
    if len(vals) != 4:
        return
    x1, x2, y1, y2 = vals
    if x1 == x2 or y1 == y2:
        return
    size = max(0.15, min(0.7, float_or_none(panel.get('inset_size')) or 0.4))
    loc = panel.get('inset_loc', 'upper left')
    pad = 0.04
    bx = pad if 'left' in loc else 1 - pad - size
    by = 1 - pad - size if 'upper' in loc else pad
    ins = ax.inset_axes([bx, by, size, size])
    ins.set_zorder(ax.get_zorder() + 0.3)
    from matplotlib.collections import PathCollection
    marker = panel.get('marker') or 'o'
    for coll in list(ax.collections):
        if not isinstance(coll, PathCollection):
            continue
        off = coll.get_offsets()
        if len(off) == 0:
            continue
        fc = coll.get_facecolors()
        ec = coll.get_edgecolors()
        sizes = coll.get_sizes()
        kw = {'s': sizes if len(sizes) > 1 else (sizes[0] if len(sizes) else 16), 'marker': marker,
              'rasterized': True, 'zorder': coll.get_zorder()}
        if len(fc):
            kw['c'] = fc if len(fc) > 1 else [fc[0]]
            kw['linewidths'] = 0.3
            kw['edgecolors'] = ec if len(ec) else 'none'
        else:
            kw.update(facecolors='none', edgecolors=ec, linewidths=0.8)
        ins.scatter(np.asarray(off)[:, 0], np.asarray(off)[:, 1], **kw)
    ins.set_xscale(ax.get_xscale())
    ins.set_yscale(ax.get_yscale())
    ins.set_xlim(min(x1, x2), max(x1, x2))
    ins.set_ylim(min(y1, y2), max(y1, y2))
    ins.tick_params(labelsize='x-small', length=2, which='both')
    ins.set_facecolor('#ffffff')
    for sp in ins.spines.values():
        sp.set_color(ink('#374151'))
        sp.set_linewidth(0.9)
    try:
        ax.indicate_inset_zoom(ins, edgecolor=ink('#374151'), alpha=0.8, linewidth=0.8)
    except Exception:
        pass
    handles(report, panel)['inset'] = ins


def sd_envelope(ax, fx, fy, res, color, log_x, log_y):
    """Fit line ± one standard deviation of the residuals (the Correlation node's envelope)."""
    if fx.size < 3:
        return
    sd = float(np.std(fy - (res.intercept + res.slope * fx)))
    xs = np.linspace(fx.min(), fx.max(), 120)
    yhat = res.intercept + res.slope * xs
    ax.plot(_from_space(xs, log_x), _from_space(yhat + sd, log_y), color=color, lw=1.0, ls='--', zorder=4)
    ax.plot(_from_space(xs, log_x), _from_space(yhat - sd, log_y), color=color, lw=1.0, ls='--', zorder=4)


def counting_band_fits(panel, table=None) -> bool:
    """Whether a panel's Y is an isotope ratio of counts, the ratio the band is defined for.

    The counting-statistics band describes the spread of a ratio of counted
    ions, so Y must be one isotope divided by another, both read in counts
    (a mass-bias factor is allowed). X can be anything: the band is built
    from each particle's own denominator counts.
    """
    from results.figure_builder.core.isotopes import (
        is_count_ratio,
        ratio_parts,
        split_factor,
    )
    y = split_factor(panel.get('y') or '')[0]
    return ratio_parts(y, table) is not None and is_count_ratio(y, table)


def poisson_band(ax, panel, data, report, table=None):
    """Counting-statistics envelope of an isotope ratio, along any X axis.

    For a ratio R of two Poisson counts with denominator counts N, the
    expected standard deviation is σ = √(R(1 + R)/N). The band is R̄ ± k·σ
    around each group's mean measured ratio, with N each particle's own
    count of the denominator isotope, so it is exact when X is those counts
    and follows the particles' typical count when X is a mass, moles, size
    or anything else (see
    :func:`results.figure_builder.core.isotopes.counting_envelope`). A
    mass-bias corrected ratio gets the band of the measured ratio scaled by
    the correction factor: the written factor of ``(A / B) * f``, or the mean
    factor of each group's particles for a ratio corrected per sample. The
    share of particles inside the band uses each particle's own σ. With
    ``band_shared`` the groups get one grey band around the mean ratio of all
    their particles together, so groups that only differ in signal fall in
    the same band and the band does not repeat once per colour. The band is
    left out, with a note, unless Y is an isotope ratio of counts. It never
    widens the Y axis: at a few counts it spans most of the possible ratios,
    so the axis keeps the range of the particles and the band runs off its
    edges.
    """
    k = float_or_none(panel.get('poisson_band')) or 0
    if k <= 0:
        return
    if table is None or not counting_band_fits(panel, table):
        report.stats.append('Counting-statistics band left out: it needs Y = one isotope divided by '
                            'another, read in counts')
        return
    from results.figure_builder.core.isotopes import (
        counting_envelope,
        particle_sigma,
        ratio_parts,
        split_factor,
    )
    from results.figure_builder.core.massbias import group_factor
    from results.figure_builder.core.report import handles
    y_range = ax.get_ylim()
    den_label = ratio_parts(split_factor(panel.get('y') or '')[0], table)[1]
    den = table.column(f'counts:{den_label}')
    index = handles(report, panel).get('band_index') or {}
    log_x = ax.get_xscale() == 'log'
    rows = []
    for g, x, y in data:
        idx = index.get(g.key)
        if idx is None or len(idx) != len(x):
            continue
        rows.append((g, x, y, idx))
    if panel.get('band_shared') and len(rows) > 1:
        from types import SimpleNamespace
        masks = [getattr(g, 'mask', None) for g, _x, _y, _i in rows]
        union = (np.logical_or.reduce([np.asarray(m, dtype=bool) for m in masks])
                 if all(m is not None for m in masks) else None)
        everyone = SimpleNamespace(key='__all__', label='All groups', color=ink('#6b7280'), mask=union)
        rows = [(everyone, np.concatenate([r[1] for r in rows]), np.concatenate([r[2] for r in rows]),
                 np.concatenate([r[3] for r in rows]))]
    for g, x, y, idx in rows:
        n = den[idx]
        ok = np.isfinite(x) & np.isfinite(y) & (n > 0)
        if log_x:
            ok &= x > 0
        if ok.sum() < 3:
            continue
        factor = group_factor(panel, table, getattr(g, 'mask', None))
        measured = y / factor
        r = float(np.mean(measured[ok]))
        env = counting_envelope(x[ok], n[ok], r, k, log_x)
        if env is None:
            continue
        xs, lower, upper = env
        if ax.get_yscale() == 'log':
            lower = np.maximum(lower, r * 1e-3)
        ax.fill_between(xs, lower * factor, upper * factor, color=g.color, alpha=0.12, lw=0, zorder=1)
        ax.plot(xs, upper * factor, color=g.color, lw=1.0, ls='--', zorder=4)
        ax.plot(xs, lower * factor, color=g.color, lw=1.0, ls='--', zorder=4)
        inside = np.abs(measured[ok] - r) <= k * particle_sigma(n[ok], r)
        mean_text = (f'mean ratio {r * factor:.4g} (measured {r:.4g}, ×{factor:.5f})'
                     if abs(factor - 1.0) > 1e-12 else f'mean ratio {r:.4g}')
        report.stats.append(f'{g.label}: {mean_text}; {100 * inside.mean():.1f}% of particles inside '
                            f'the ±{k:g}σ counting-statistics band')
    ax.set_ylim(y_range)


def natural_line(ax, panel, table, report):
    """Horizontal line at the natural abundance ratio when Y is a ratio of two isotopes."""
    if not panel.get('natural_line'):
        return
    from results.figure_builder.core.isotopes import (
        natural_ratio,
        ratio_parts,
        split_factor,
    )
    parts = ratio_parts(split_factor(panel.get('y') or '')[0], table)
    if parts is None:
        report.stats.append('Natural ratio: write Y as one isotope divided by another, e.g. 107Ag/109Ag')
        return
    value = natural_ratio(*parts)
    if value is None:
        report.stats.append(f'Natural ratio: no abundance data for {parts[0]} / {parts[1]}')
        return
    from matplotlib import transforms
    color = panel.get('natural_color') or '#059669'
    ax.axhline(value, color=color, lw=1.6, ls='-.', zorder=6, label=f'Natural ({value:.4g})')
    report.stats.append(f'Natural abundance ratio {parts[0]}/{parts[1]} = {value:.5g}')
    if panel.get('marks_in_legend'):
        return
    t = ax.text(0.01, value, f' natural {parts[0]}/{parts[1]} = {value:.4g}', color=color,
                transform=transforms.blended_transform_factory(ax.transAxes, ax.transData),
                ha='left', va='bottom', fontsize='x-small', zorder=8)
    t._fb_cell = True


SOURCE_MARKERS = ('D', 's', '^', 'v', 'P', 'X', 'h', '*')
SOURCE_COLORS = ('#111827', '#b45309', '#7c3aed', '#be123c', '#0f766e', '#1d4ed8', '#4d7c0f', '#9d174d')


def isotope_references(ax, panel, table, report):
    """Reference sources drawn as named points on an isotope-ratio against isotope-ratio plot.

    Both axes must be ratios of two isotopes (a mass-bias factor is
    allowed). ``iso_refs`` lists source names from
    :func:`results.figure_builder.core.references.isotope_sources`, or
    ``all``. Each source lacking one of the four isotopes is skipped. The
    points join the legend; nothing is written on the plot. With
    ``iso_ref_line`` the sources are joined in the order listed by a dotted
    line, along which mixtures of two sources fall.
    """
    wanted = (panel.get('iso_refs') or '').strip()
    if not wanted:
        return
    from results.figure_builder.core.isotopes import ratio_parts, split_factor
    from results.figure_builder.core.references import isotope_sources, source_ratio
    px = ratio_parts(split_factor(panel.get('x') or '')[0], table)
    py = ratio_parts(split_factor(panel.get('y') or '')[0], table)
    if px is None or py is None:
        report.stats.append('Isotope sources: both axes must be one isotope divided by another')
        return
    names = list(isotope_sources()) if wanted.lower() == 'all' else \
        [n.strip() for n in wanted.replace(';', ',').split(',') if n.strip()]
    drawn = []
    placed = []
    for k, name in enumerate(names):
        x = source_ratio(name, *px)
        y = source_ratio(name, *py)
        if x is None or y is None:
            continue
        h = ax.scatter([x], [y], marker=SOURCE_MARKERS[k % len(SOURCE_MARKERS)], s=70,
                       facecolor='white', edgecolor=SOURCE_COLORS[k % len(SOURCE_COLORS)],
                       linewidths=1.8, zorder=9, label=name)
        drawn.append(h)
        placed.append((x, y))
        report.stats.append(f'Isotope source {name}: {px[0]}/{px[1]} = {x:.4g}, '
                            f'{py[0]}/{py[1]} = {y:.4g}')
    if panel.get('iso_ref_line') and len(placed) >= 2:
        ax.plot([p[0] for p in placed], [p[1] for p in placed], color='#111827', lw=1.0,
                ls=(0, (1, 2)), zorder=5)
    if drawn:
        from results.figure_builder.core.legends import merge_legend
        merge_legend(ax, panel, drawn)
