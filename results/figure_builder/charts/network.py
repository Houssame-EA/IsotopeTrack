"""Charts from the Network and Clustering nodes: a correlation network and a compositional PCA biplot."""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.axes import style_axes
from results.figure_builder.core.colors import ink, panel_palette
from results.figure_builder.core.expressions import ExpressionError, evaluate, plain
from results.figure_builder.core.groups import (
    base_mask,
    item_exprs,
    item_label,
    resolve_groups,
)
from results.figure_builder.core.legends import add_legend, label_n
from results.figure_builder.core.report import handles

NODE_SIZES = {'none': 'Same size', 'sum': 'Summed amount', 'mean': 'Mean amount',
              'detect': 'Particles detected'}
"""What a network node's size can show."""

PCA_TRANSFORMS = {'clr': 'Centred log-ratio (compositional)', 'log': 'log10 of the values',
                  'zscore': 'Standardised values (z-score)'}
"""How values are prepared before a PCA."""


def draw_network(fig, ax, panel, table, report, style):
    """Isotopes on a circle joined by their correlation, as in the Network node.

    An edge links two isotopes when at least ``min_n`` particles contain both
    and the Pearson r of their values in those particles reaches
    ``r_threshold`` (the Spearman rank correlation with ``net_method`` set
    to ``spearman``, which matches a rank correlation matrix beside it). Edge width follows |r| and colour its sign; node size can
    follow the summed or mean amount or the number of particles detected.
    Each name is written just outside its node, and the legend names only
    the signs of correlation that occur.
    """
    from scipy import stats
    exprs = item_exprs(panel, table)
    if len(exprs) < 2:
        raise ExpressionError('List at least two isotopes or expressions')
    base = base_mask(panel, table)
    values = [np.nan_to_num(evaluate(e, table), nan=0.0) for e in exprs]
    names = [item_label(panel, e, table, style, short=True) for e in exprs]
    min_n = max(3, int(panel.get('min_n') or 10))
    thr = float(panel.get('net_r_min') if panel.get('net_r_min') is not None else 0.3)
    log = bool(panel.get('log_values'))
    k = len(exprs)
    edges = []
    for i in range(k):
        for j in range(i + 1, k):
            m = base & (values[i] > 0) & (values[j] > 0)
            if m.sum() < min_n:
                continue
            x, y = values[i][m], values[j][m]
            if log:
                x, y = np.log10(x), np.log10(y)
            if np.ptp(x) == 0 or np.ptp(y) == 0:
                continue
            if panel.get('net_method') == 'spearman':
                r = float(stats.spearmanr(x, y).statistic)
            else:
                r = float(stats.pearsonr(x, y).statistic)
            if abs(r) >= thr:
                edges.append((i, j, r, int(m.sum())))
    angles = np.pi / 2 - 2 * np.pi * np.arange(k) / k
    xy = np.column_stack([np.cos(angles), np.sin(angles)])
    pos_color = panel.get('edge_pos_color') or '#2563eb'
    neg_color = panel.get('edge_neg_color') or '#dc2626'
    wf = float(panel.get('line_width') or 1.6) * 2.5
    for i, j, r, _n in sorted(edges, key=lambda e: abs(e[2])):
        ax.plot(*zip(xy[i], xy[j]), color=pos_color if r > 0 else neg_color, lw=max(0.5, abs(r) * wf),
                alpha=0.35 + 0.5 * abs(r), zorder=2, solid_capstyle='round')
    how = panel.get('node_size', 'sum')
    amounts = []
    for v in values:
        vv = v[base & (v > 0)]
        amounts.append({'sum': vv.sum(), 'mean': vv.mean() if vv.size else 0.0,
                        'detect': float(vv.size)}.get(how, 1.0) if vv.size else 0.0)
    amounts = np.asarray(amounts, dtype=float)
    base_size = float(panel.get('marker_size') or 16) * 30
    if how == 'none' or not (amounts > 0).any():
        sizes = np.full(k, base_size)
    else:
        lo = amounts[amounts > 0].min()
        scale = np.where(amounts > 0, 1 + np.log10(np.maximum(amounts, lo) / lo), 0.5)
        sizes = base_size * np.minimum(scale, 4.0)
    color = panel.get('color') or panel_palette(panel)[0]
    ax.scatter(xy[:, 0], xy[:, 1], s=sizes, color=color, edgecolors='white', linewidths=1.5, zorder=3)
    for (x, y), name, size in zip(xy, names, sizes):
        reach = np.sqrt(float(size)) / 2 + 5
        t = ax.annotate(name, (x, y), xytext=(x * reach, y * reach), textcoords='offset points',
                        ha='left' if x > 0.3 else 'right' if x < -0.3 else 'center',
                        va='bottom' if y > 0.3 else 'top' if y < -0.3 else 'center',
                        fontsize='small', zorder=4, color=ink('#111827'))
        t._fb_cell = True
    from matplotlib.lines import Line2D
    proxies = []
    if any(e[2] > 0 for e in edges) or not edges:
        proxies.append(Line2D([], [], color=pos_color, lw=2.5, label='r > 0'))
    if any(e[2] < 0 for e in edges):
        proxies.append(Line2D([], [], color=neg_color, lw=2.5, label='r < 0'))
    ax.set_xlim(-1.7, 1.7)
    ax.set_ylim(-1.65, 1.65)
    ax.set_aspect('equal')
    ax.axis('off')
    if panel.get('title'):
        ax.set_title(panel['title'])
    rs = [abs(e[2]) for e in edges]
    report.stats.append(f'Network: {len(edges)} links with |r| ≥ {thr:g} and ≥ {min_n} shared particles'
                        + (f'; mean |r| = {np.mean(rs):.3f}' if rs else ''))
    for i, j, r, n in sorted(edges, key=lambda e: -abs(e[2]))[:8]:
        report.stats.append(f'  {plain(names[i])} — {plain(names[j])}: r = {r:.3f} (n = {n})')
    report.counts[panel['id']] = int(base.sum())
    handles(report, panel)['network'] = {'xy': xy, 'names': names, 'edges': edges}
    add_legend(ax, panel, proxies, default_loc='lower right', min_items=1)


def _prepare(M, how):
    """Rows of particle values prepared for PCA."""
    if how == 'clr':
        from results.compositional import _apply_clr
        return np.asarray(_apply_clr(M, zero_replacement='multiplicative'), dtype=float)
    if how == 'log':
        return np.log10(np.where(M > 0, M, np.nan))
    sd = M.std(axis=0)
    sd[sd == 0] = 1.0
    return (M - M.mean(axis=0)) / sd


def _components(X):
    """Singular values and components of a matrix, without the part that is as long as the matrix."""
    if X.shape[0] > 2 * X.shape[1]:
        X = np.linalg.qr(X, mode='r')
    _, sizes, components = np.linalg.svd(X, full_matrices=False)
    return sizes, components


SHORT_ARROW = 0.3
"""Arrows shorter than this share of the longest one get no name: their names would lie on each other."""


def arrow_labels(ax, loadings, names, scale, box):
    """Arrows from the centre to each loading, with names on those long enough to tell them apart.

    Args:
        ax: The plot.
        loadings: One row for each isotope, with its two values.
        names: What is written at each arrow.
        scale: How long the arrows are.
        box: The colour behind the names.
    """
    lengths = np.hypot(*np.asarray(loadings, dtype=float).T)
    for (lx, ly), name, length in zip(loadings, names, lengths):
        ax.annotate('', xy=(lx * scale, ly * scale), xytext=(0, 0),
                    arrowprops={'arrowstyle': '-|>', 'color': ink('#111827'), 'lw': 1.2}, zorder=5)
        if length < SHORT_ARROW * lengths.max():
            continue
        text = ax.text(lx * scale * 1.1, ly * scale * 1.1, name, ha='center', va='center', fontsize='small',
                       zorder=6, color=ink('#111827'),
                       bbox={'boxstyle': 'round,pad=0.15', 'fc': box, 'ec': 'none', 'alpha': 0.75})
        text._fb_cell = True


def arrow_scale(loadings: np.ndarray, points: np.ndarray) -> float:
    """Length that keeps every loading arrow, and its label, inside the points' extent.

    Each arrow is held within the extent of the points on the side it
    points to, so arrows stay inside the map when the points spread further
    one way than the other.
    """
    if not len(points):
        return 1.0
    high = np.maximum(points.max(axis=0), 1e-12)
    low = np.maximum(-points.min(axis=0), 1e-12)
    room = np.where(loadings > 0, high, low)
    with np.errstate(divide='ignore'):
        fits = np.where(np.abs(loadings) > 1e-12, room / np.abs(loadings), np.inf)
    best = float(np.min(fits)) if np.isfinite(fits).any() else 1.0
    return 0.8 * best


def draw_pca(fig, ax, panel, table, report, style):
    """Principal components of particle compositions, with loadings drawn as arrows.

    This is the projection view of the Clustering node: values are closed and
    centred-log-ratio transformed (or log / z-scored), the first two principal
    components are plotted for each group, and each isotope's loading is an
    arrow from the centre.

    Fed by a Clustering node, the panel draws that node's own map instead
    (see :func:`results.figure_builder.charts.clusters.draw_cluster_map`):
    the clusters are not projected a second time.
    """
    from results.figure_builder.charts.clusters import cluster_source, draw_cluster_map
    if cluster_source(table) is not None:
        return draw_cluster_map(fig, ax, panel, table, report, style)
    exprs = item_exprs(panel, table)
    if len(exprs) < 2:
        raise ExpressionError('List at least two isotopes or expressions')
    base = base_mask(panel, table)
    M = np.column_stack([np.clip(np.nan_to_num(evaluate(e, table), nan=0.0), 0, None) for e in exprs])
    keep = base & (M.sum(axis=1) > 0)
    how = panel.get('pca_transform', 'clr')
    if how == 'log':
        keep &= (M > 0).all(axis=1)
    if keep.sum() < 3:
        raise ExpressionError('Not enough particles for a PCA')
    try:
        X = _prepare(M[keep], how)
    except Exception as exc:
        raise ExpressionError(f'Could not transform the values: {exc}')
    X = X[:, np.isfinite(X).all(axis=0)] if np.isfinite(X).all(axis=0).any() else X
    X = X - X.mean(axis=0)
    S, Vt = _components(X)
    if S.size < 2:
        raise ExpressionError('Need at least two varying isotopes')
    scores = X @ Vt[:2].T
    var = S ** 2 / max(np.sum(S ** 2), 1e-300) * 100
    idx = np.flatnonzero(keep)
    size = float(panel.get('marker_size') or 16) * 0.7
    alpha = float(panel.get('alpha') or 0.7)
    hover = handles(report, panel).setdefault('points', [])
    for g in resolve_groups(panel, table):
        m = g.mask[idx]
        if not m.any():
            continue
        ax.scatter(scores[m, 0], scores[m, 1], s=size, color=g.color, alpha=alpha, linewidths=0,
                   rasterized=True, zorder=2, label=label_n(g, int(m.sum()), panel))
        hover.append({'x': scores[m, 0], 'y': scores[m, 1], 'index': idx[m], 'group': g.label,
                      'color': g.color})
    if panel.get('pca_loadings', True):
        names = [item_label(panel, e, table, style, short=True) for e in exprs]
        L = Vt[:2].T
        arrow_labels(ax, L, names, arrow_scale(L, scores), panel.get('panel_bg') or 'white')
    ax.axhline(0, color='#9ca3af', lw=0.7, zorder=1)
    ax.axvline(0, color='#9ca3af', lw=0.7, zorder=1)
    hd = handles(report, panel)
    hd['x_name'], hd['y_name'], hd['table'] = 'PC1', 'PC2', table
    report.counts[panel['id']] = int(keep.sum())
    report.stats.append(f'PCA ({PCA_TRANSFORMS.get(how, how)}): PC1 explains {var[0]:.1f}%, '
                        f'PC2 {var[1]:.1f}% of the variance ({int(keep.sum()):,} particles)')
    style_axes(ax, panel, table, style)
    if not panel.get('x_label'):
        ax.set_xlabel(f'PC1 ({var[0]:.1f}%)')
    if not panel.get('y_label'):
        ax.set_ylabel(f'PC2 ({var[1]:.1f}%)')
    add_legend(ax, panel)
