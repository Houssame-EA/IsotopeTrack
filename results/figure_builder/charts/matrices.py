"""Matrix charts: correlation matrix, heatmap, co-occurrence and scatter matrix."""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from results.figure_builder.core.axes import xtick_rotation
from results.figure_builder.core.colorbars import add_colorbar
from results.figure_builder.core.colors import cmap_name
from results.figure_builder.core.expressions import (
    ExpressionError,
    _format_label,
    evaluate,
    plain,
    split_symbol,
)
from results.figure_builder.core.groups import (
    base_mask,
    item_exprs,
    item_label,
    resolve_groups,
)
from results.figure_builder.core.report import handles
from results.figure_builder.core.values import bin_edges, finite_mask

METHOD_NAMES = {'pearson': 'Pearson r', 'spearman': 'Spearman ρ', 'kendall': 'Kendall τ'}


def _cell_text(ax, x, y, text, value, vmin, vmax, cmap, size='small'):
    """Write a value inside a heatmap cell in a colour that stays readable."""
    import matplotlib
    norm = 0.5 if vmax == vmin else (value - vmin) / (vmax - vmin)
    r, g, b, _a = matplotlib.colormaps[cmap](float(np.clip(norm, 0, 1)))
    light = (0.299 * r + 0.587 * g + 0.114 * b) > 0.55
    t = ax.text(x, y, text, ha='center', va='center', fontsize=size,
                color='#111111' if light else '#ffffff')
    t._fb_cell = True
    return t


def cell_fontsize(fig, ax, ncols, nrows):
    """A font size for in-cell values that fits the cell."""
    pos = ax.get_position()
    w_in = pos.width * fig.get_figwidth() / max(1, ncols)
    h_in = pos.height * fig.get_figheight() / max(1, nrows)
    cell = min(w_in, h_in * 2.2)
    return float(max(4.5, min(10.0, cell * 15)))


def _matrix_ticks(ax, panel, rows, cols):
    """Category tick labels on both axes of an image-style matrix."""
    rot = xtick_rotation(panel)
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels(cols, rotation=rot, ha='right' if 0 < rot < 90 else 'center',
                       rotation_mode='anchor' if rot % 90 else 'default')
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels(rows)
    ax.tick_params(length=0)
    for side in ('top', 'right', 'left', 'bottom'):
        ax.spines[side].set_visible(False)
    if panel.get('title'):
        ax.set_title(panel['title'])


def _colorbar(fig, ax, img, panel, report, label):
    """Attach a colour bar to ``ax`` and record it for text styling."""
    return add_colorbar(fig, ax, img, panel, report, label)


def _stars(p):
    """Significance stars for a p-value."""
    if not np.isfinite(p):
        return ''
    return '***' if p < 1e-3 else '**' if p < 1e-2 else '*' if p < 0.05 else ''


def correlation(a, b, method):
    """Correlation coefficient and p-value of two arrays with one of three methods."""
    from scipy import stats
    if method == 'spearman':
        res = stats.spearmanr(a, b)
    elif method == 'kendall':
        res = stats.kendalltau(a, b)
    else:
        res = stats.pearsonr(a, b)
    return float(res.statistic), float(res.pvalue)


def draw_corr_matrix(fig, ax, panel, table, report, style):
    """Pairwise correlation of isotopes or expressions, as a coloured matrix."""
    exprs = item_exprs(panel, table)
    if len(exprs) < 2:
        raise ExpressionError('List at least two isotopes or expressions')
    base = base_mask(panel, table)
    values = [evaluate(e, table) for e in exprs]
    method = panel.get('corr_method', 'pearson')
    log = bool(panel.get('log_values'))
    k = len(exprs)
    R, P, N = _corr_matrix(values, base, panel)
    diff_label = None
    if panel.get('corr_diff'):
        groups = resolve_groups(panel, table)
        if len(groups) >= 2:
            R1, _P1, N1 = _corr_matrix(values, groups[0].mask, panel)
            R2, _P2, N2 = _corr_matrix(values, groups[1].mask, panel)
            R, N = R1 - R2, np.minimum(N1, N2)
            P = np.full_like(R, np.nan)
            diff_label = f'Δr ({plain(groups[0].label)} − {plain(groups[1].label)})'
            report.stats.append(f'Difference matrix: {diff_label}')
    thr = float(panel.get('r_threshold') or 0)
    if thr > 0:
        R = np.where(np.abs(R) >= thr, R, np.nan) if diff_label else np.where(
            (np.abs(R) >= thr) | np.eye(k, dtype=bool), R, np.nan)
    tri = panel.get('triangle', 'full')
    show = np.ones((k, k), dtype=bool)
    if tri == 'lower':
        show = np.tril(show)
    elif tri == 'upper':
        show = np.triu(show)
    data = np.where(show, R, np.nan)
    cmap = panel.get('div_cmap') or 'RdBu_r'
    if panel.get('reverse_cmap'):
        cmap = cmap[:-2] if cmap.endswith('_r') else f'{cmap}_r'
    lim = 1.0
    if diff_label:
        finite = np.abs(data[np.isfinite(data)])
        lim = float(max(0.1, finite.max())) if finite.size else 1.0
    img = ax.imshow(np.ma.masked_invalid(data), cmap=cmap, vmin=-lim, vmax=lim, aspect='auto',
                    interpolation='nearest')
    names = [item_label(panel, e, table, style, short=True) for e in exprs]
    _matrix_ticks(ax, panel, names, names)
    handles(report, panel)['matrix'] = {'values': data, 'rows': names, 'cols': names,
                                         'label': METHOD_NAMES.get(method, 'r'), 'n': N, 'p': P}
    cell = panel.get('cell_label', 'r')
    if panel.get('annotate', True) and k <= 20:
        for i in range(k):
            for j in range(k):
                if show[i, j] and np.isfinite(R[i, j]):
                    if cell == 'n':
                        txt = f'{N[i, j]:,}'
                    else:
                        txt = f'{R[i, j]:.2f}'
                        if panel.get('show_sig') and i != j:
                            txt += _stars(P[i, j])
                        if cell == 'both':
                            txt += f'\nn={N[i, j]:,}'
                    _cell_text(ax, j, i, txt, R[i, j], -lim, lim, cmap, cell_fontsize(fig, ax, k, k))
    _colorbar(fig, ax, img, panel, report, diff_label or (METHOD_NAMES.get(method, 'r')
              + (' (log values)' if log else '')))
    pairs_all = [abs(R[i, j]) for i in range(k) for j in range(i + 1, k) if np.isfinite(R[i, j])]
    if pairs_all and not diff_label:
        report.stats.append(f'Mean |r| = {np.mean(pairs_all):.3f}; '
                            f'{100 * np.mean(np.asarray(pairs_all) > 0.7):.0f}% of pairs have |r| > 0.7 '
                            f'({len(pairs_all)} pairs with enough particles)')
    pairs = [(abs(R[i, j]), names[i], names[j], R[i, j], P[i, j], N[i, j])
             for i in range(k) for j in range(i + 1, k) if np.isfinite(R[i, j])]
    pairs.sort(reverse=True)
    for _a, n1, n2, r, p, n in pairs[:8]:
        what = 'Δr' if diff_label else METHOD_NAMES.get(method, 'r')
        ptxt = f'p = {p:.3g}, ' if np.isfinite(p) else ''
        report.stats.append(f'{what}: {plain(n1)} vs {plain(n2)} = {r:.3f} ({ptxt}n = {n})')
    report.counts[panel['id']] = int(base.sum())


ZERO_HANDLING = {'both': 'Only particles with both isotopes',
                 'either': 'Particles with at least one of the two',
                 'all': 'Every particle (absent = 0)'}
"""Which particles enter each pair of a correlation matrix."""


def _corr_matrix(values, base, panel):
    """``(R, P, N)`` correlation, p-value and particle-count matrices over ``base``."""
    method = panel.get('corr_method', 'pearson')
    log = bool(panel.get('log_values'))
    zero = panel.get('zero_handling') or ('both' if panel.get('drop_zeros', True) else 'all')
    min_n = max(3, int(panel.get('min_n') or 10))
    k = len(values)
    R = np.full((k, k), np.nan)
    P = np.full((k, k), np.nan)
    N = np.zeros((k, k), dtype=int)
    for i in range(k):
        for j in range(i, k):
            a, b = np.nan_to_num(values[i], nan=0.0), np.nan_to_num(values[j], nan=0.0)
            m = base.copy()
            if zero == 'both':
                m &= (a > 0) & (b > 0)
            elif zero == 'either':
                m &= (a > 0) | (b > 0)
            if log:
                m &= (a > 0) & (b > 0)
            n = int(m.sum())
            N[i, j] = N[j, i] = n
            if i == j:
                R[i, i] = 1.0 if n >= min_n else np.nan
                continue
            if n < min_n:
                continue
            x, y = a[m], b[m]
            if log:
                x, y = np.log10(x), np.log10(y)
            if np.ptp(x) == 0 or np.ptp(y) == 0:
                continue
            r, p = correlation(x, y, method)
            R[i, j] = R[j, i] = r
            P[i, j] = P[j, i] = p
    return R, P, N


def _symbol_names(exprs):
    """Bare element symbols of the expressions, or the expression itself."""
    names = []
    for e in exprs:
        sym, _mass = split_symbol(e)
        names.append(sym if sym else e)
    return names


def combination_codes(values, mask):
    """Integer code of each particle's detected-element pattern.

    Args:
        values (list[np.ndarray]): One array per column, detected where > 0.
        mask (np.ndarray): Particles to classify.

    Returns:
        tuple: ``(codes, patterns, counts)`` where ``codes`` is -1 outside
        *mask*, ``patterns`` is a boolean ``(K, ncols)`` array of the K
        distinct patterns and ``counts`` the particles in each.
    """
    n = len(mask)
    codes = np.full(n, -1, dtype=np.intp)
    if not mask.any():
        return codes, np.zeros((0, len(values)), dtype=bool), np.zeros(0, dtype=np.intp)
    if not values:
        codes[mask] = 0
        return codes, np.zeros((1, 0), dtype=bool), np.array([int(mask.sum())])
    det = np.column_stack([np.nan_to_num(v[mask], nan=0.0) > 0 for v in values])
    packed = np.packbits(det, axis=1)
    if packed.shape[1] <= 8:
        flat = np.zeros(packed.shape[0], dtype=np.uint64)
        for b in range(packed.shape[1]):
            flat = (flat << np.uint64(8)) | packed[:, b].astype(np.uint64)
        uniq, first, inv, counts = np.unique(flat, return_index=True, return_inverse=True,
                                             return_counts=True)
        patterns = det[first]
    else:
        uniq, first, inv, counts = np.unique(packed, axis=0, return_index=True,
                                             return_inverse=True, return_counts=True)
        patterns = det[first]
    codes[mask] = np.asarray(inv).reshape(-1)
    return codes, patterns, counts


NOTHING = 'none'
"""Name of the combination of a particle in which none of the elements was found."""


@dataclass(frozen=True)
class Combinations:
    """Which elements were found together in each particle.

    Attributes:
        labels: The combinations by name, bare symbols joined by ' + '. An
            element listed through several isotopes is named once.
        codes: For each particle the place of its combination in *labels*, -1
            for the particles that are not looked at.
        values: The amounts, one array for each expression.
    """

    labels: list
    codes: np.ndarray
    values: list

    def kept(self, which='all'):
        """The particles with a combination, or only those with one element or with several.

        Args:
            which (str): ``'all'``, ``'single'`` or ``'multi'``.

        Returns:
            np.ndarray: One bool for each particle.
        """
        parts = np.array([0 if label == NOTHING else label.count(' + ') + 1 for label in self.labels] + [0])
        parts = parts[self.codes]
        return parts == 1 if which == 'single' else parts >= 2 if which == 'multi' else parts > 0

    def count(self, mask):
        """How many of some particles have each combination."""
        return np.bincount(self.codes[mask], minlength=len(self.labels))


def combinations_of(table, exprs, mask) -> Combinations:
    """The combination of elements of each particle.

    Args:
        table: The particles.
        exprs: The isotopes or expressions; one is there when it is above zero.
        mask: The particles to look at.
    """
    values = [np.nan_to_num(evaluate(e, table), nan=0.0) for e in exprs]
    names = _symbol_names(exprs)
    codes, patterns, _counts = combination_codes(values, mask)
    written = [' + '.join(dict.fromkeys(names[c] for c in np.flatnonzero(p))) or NOTHING for p in patterns]
    labels = sorted(set(written))
    place = {label: number for number, label in enumerate(labels)}
    return Combinations(labels, np.array([place[label] for label in written] + [-1])[codes], values)


def _by_mass(exprs, cols):
    """Column indices *cols* ordered by isotope mass."""
    def mass(i):
        _sym, m = split_symbol(exprs[i].split(':', 1)[-1])
        return (0, int(m)) if m else (1, 0)
    return sorted(cols, key=mass)


def _heat_row_label(pattern, exprs, names):
    """Combination label as on the canvas heatmap: names by mass, joined by ', '."""
    return ', '.join(names[c] for c in _by_mass(exprs, np.flatnonzero(pattern))) or 'none'


def _styled_names(exprs, table, style):
    """Row-label name of each column in the panel's isotope label style."""
    out = []
    for e in exprs:
        name = e.split(':', 1)[-1]
        try:
            name = table.resolve_label(name)
        except ExpressionError:
            pass
        out.append(_format_label(name, style or 'isotope'))
    return out


def _short_row_label(pattern, amounts, exprs, names, limit):
    """Row label holding only the *limit* elements with the largest amount, then '...'."""
    cols = np.flatnonzero(pattern)
    if limit <= 0 or cols.size <= limit:
        return None
    top = cols[np.argsort(-amounts[cols], kind='stable')[:limit]]
    return ', '.join(names[c] for c in _by_mass(exprs, top)) + ', ...'


def _order_columns(panel, table, exprs):
    """Order the heatmap columns as the panel asks: listed, by atomic number, by mass, by detection or by name."""
    how = panel.get('heat_col_order') or 'list'
    if how == 'list' or len(exprs) < 2:
        return exprs
    if how == 'atomic':
        from results.figure_builder.core.isotopes import atomic_number

        def z(e):
            sym, m = split_symbol(e.split(':', 1)[-1])
            n = atomic_number(sym)
            return (0, n, int(m) if m else 0) if n else (1, 0, 0)
        return sorted(exprs, key=z)
    if how == 'mass':
        def mass(e):
            _sym, m = split_symbol(e.split(':', 1)[-1])
            return (0, int(m)) if m else (1, 0)
        return sorted(exprs, key=mass)
    if how == 'name':
        return sorted(exprs, key=lambda e: e.split(':', 1)[-1].lower())
    seen = {e: int(np.count_nonzero(np.nan_to_num(evaluate(e, table), nan=0.0) > 0)) for e in exprs}
    return sorted(exprs, key=lambda e: -seen[e])


def _sort_column(panel, exprs, table) -> int:
    """Index of the column the rows are ranked by."""
    wanted = (panel.get('heat_sort_el') or '').strip()
    if not wanted:
        return 0
    for i, e in enumerate(exprs):
        name = e.split(':', 1)[-1]
        if wanted in (e, name):
            return i
        try:
            if table.resolve_label(wanted) == table.resolve_label(name):
                return i
        except ExpressionError:
            continue
    raise ExpressionError(f"'{wanted}' is not one of the heatmap columns")


def _element_total(column, mask) -> float:
    """Summed amount of one element over the particles in *mask*.

    The sum is taken in the column's own quantity, so it is a total mass for
    mass columns and a total count for count columns. Non-detects and
    missing values add nothing.
    """
    return float(np.nansum(np.clip(column[mask], 0, None)))


def _element_mean(column, mask) -> float:
    """Mean amount of one element in a single particle of *mask*.

    Only particles holding the element count, so the value does not grow
    with the number of particles in the row.
    """
    vv = column[mask]
    vv = vv[np.isfinite(vv) & (vv > 0)]
    return float(vv.mean()) if vv.size else 0.0


def _search_mask(panel, combos) -> np.ndarray:
    """Which combination rows the element search keeps."""
    text = (panel.get('heat_search') or '').replace(',', ' ').split()
    if not text:
        return np.ones(len(combos), dtype=bool)
    wanted = {split_symbol(t)[0] for t in text}
    exact = panel.get('heat_search_mode') == 'exact'
    out = []
    for c in combos:
        parts = {p.strip() for p in re.split(r'[,+]', str(c)) if p.strip()}
        out.append(parts == wanted if exact else wanted <= parts)
    return np.array(out, dtype=bool)


def draw_heatmap(fig, ax, panel, table, report, style):
    """Heatmap of isotopes against groups, element combinations or single particles."""
    import matplotlib.colors as mcolors
    quantity = panel.get('heat_quantity') or ''
    percent = quantity.endswith('_pct')
    if quantity:
        table = table.view(quantity.replace('_pct', ''))
    exprs = _order_columns(panel, table, item_exprs(panel, table))
    if not exprs:
        raise ExpressionError('List isotopes or expressions for the columns')
    rows_mode = panel.get('heat_rows', 'groups')
    agg = panel.get('heat_value', 'mean')
    drop = panel.get('drop_zeros', True)
    cols = [item_label(panel, e, table, style, short=True) for e in exprs]
    base = base_mask(panel, table)
    values = [evaluate(e, table) for e in exprs]
    if percent or panel.get('heat_norm') == 'particle':
        stack = np.vstack([np.clip(np.nan_to_num(v, nan=0.0), 0, None) for v in values])
        tot = stack.sum(axis=0)
        values = [np.divide(row, tot, out=np.full_like(row, np.nan), where=tot > 0) * 100 for row in stack]
    spread_kind = panel.get('heat_spread', 'none')
    spreads = []

    def summarise(mask):
        out, spr = [], []
        for v in values:
            vv = v[mask & np.isfinite(v)]
            if agg == 'detect':
                out.append(100.0 * np.count_nonzero(vv > 0) / vv.size if vv.size else np.nan)
                spr.append(None)
                continue
            if agg == 'count':
                out.append(float(np.count_nonzero(vv > 0)))
                spr.append(None)
                continue
            if drop and agg in ('mean', 'median', 'gmean', 'mode'):
                vv = vv[vv != 0]
            if vv.size == 0:
                out.append(np.nan)
                spr.append(None)
                continue
            if agg == 'median':
                out.append(float(np.median(vv)))
            elif agg == 'sum':
                out.append(float(np.sum(vv)))
            elif agg == 'gmean':
                pos = vv[vv > 0]
                out.append(float(10 ** np.mean(np.log10(pos))) if pos.size else np.nan)
            elif agg == 'mode':
                out.append(_mode_estimate(vv))
            else:
                out.append(float(np.mean(vv)))
            spr.append(_spread(vv, spread_kind))
        spreads.append(spr)
        return out

    if rows_mode == 'particles':
        idx = np.flatnonzero(base)
        cap = max(10, int(panel.get('max_rows') or 2000))
        if idx.size > cap:
            idx = np.sort(np.random.default_rng(0).choice(idx, cap, replace=False))
        M = np.vstack([np.nan_to_num(v[idx], nan=0.0) for v in values]).T
        if agg in ('detect', 'count'):
            agg = 'mean'
        if panel.get('heat_norm', 'none') == 'none' and not panel.get('log_color'):
            tot = M.sum(axis=1, keepdims=True)
            M = np.divide(M, tot, out=np.zeros_like(M), where=tot > 0) * 100
            unit = '% of particle'
        else:
            unit = 'value'
        order = np.lexsort((-M.sum(axis=1), np.argmax(M, axis=1)))
        M = M[order]
        rows = []
        row_title = f'Particles ({M.shape[0]:,})'
    elif rows_mode == 'combinations':
        raw = [evaluate(e, table) for e in exprs]
        codes, patterns, counts = combination_codes(raw, base)
        shown = _styled_names(exprs, table, style)
        labels = np.array([_heat_row_label(p, exprs, shown) for p in patterns], dtype=str)
        symbols = [_heat_row_label(p, exprs, _symbol_names(exprs)) for p in patterns]
        uniq, first, merge = np.unique(labels, return_index=True, return_inverse=True)
        uniq = uniq.astype(object)
        merge = np.asarray(merge).reshape(-1)
        searchable = np.array([symbols[i] for i in first], dtype=object)
        patterns = np.vstack([np.logical_or.reduce(patterns[merge == k], axis=0)
                              for k in range(len(uniq))]) if len(uniq) else patterns
        counts = np.bincount(merge, weights=counts, minlength=len(uniq)).astype(np.intp)
        inside = codes >= 0
        codes[inside] = merge[codes[inside]]
        per_col = np.vstack([np.bincount(codes[inside], minlength=len(counts),
                                         weights=np.clip(np.nan_to_num(v[inside], nan=0.0), 0, None))
                             for v in raw]) if raw else np.zeros((0, len(counts)))
        amount = per_col.sum(axis=0)
        ok = counts >= int(panel.get('min_count') or 0)
        ok &= _search_mask(panel, searchable)
        ids = np.flatnonzero(ok)
        uniq, counts, amount = uniq[ids], counts[ids], amount[ids]
        shares = 100 * amount / amount.sum() if amount.sum() > 0 else amount
        min_share = float(panel.get('heat_min_share') or 0)
        if min_share > 0:
            keep = shares >= min_share
            ids, uniq, counts, amount, shares = ids[keep], uniq[keep], counts[keep], amount[keep], shares[keep]
        sort = panel.get('heat_sort', 'count')
        if sort == 'amount':
            rank = -amount
            report.stats.append('Heatmap rows by share of the summed amount: ' + ', '.join(
                f'{uniq[i]} {shares[i]:.1f}%' for i in np.argsort(rank)[:8]))
        elif sort == 'name':
            rank = np.argsort(np.argsort(uniq.astype(str)))
        else:
            rank = -counts
        order = np.argsort(rank, kind='stable')
        if sort == 'element':
            col = _sort_column(panel, exprs, table)
            cells = np.array([summarise(codes == ids[i])[col] for i in order], dtype=float)
            spreads.clear()
            order = order[np.argsort(-np.nan_to_num(cells, nan=-np.inf), kind='stable')]
        elif sort == 'element_total':
            col = _sort_column(panel, exprs, table)
            totals = per_col[col, ids]
            order = order[np.argsort(-totals[order], kind='stable')]
            report.stats.append(f'Heatmap rows by total {cols[col]}: ' + ', '.join(
                f'{uniq[i]} {totals[i]:.4g}' for i in order[:8]))
        elif sort == 'element_mean':
            col = _sort_column(panel, exprs, table)
            means = np.zeros(len(ids))
            per_count = np.bincount(codes[inside], minlength=len(counts),
                                    weights=(np.nan_to_num(raw[col][inside], nan=0.0) > 0).astype(float))
            held = per_count[ids]
            np.divide(per_col[col, ids], held, out=means, where=held > 0)
            order = order[np.argsort(-means[order], kind='stable')]
            report.stats.append(f'Heatmap rows by mean {cols[col]} per particle: ' + ', '.join(
                f'{uniq[i]} {means[i]:.4g}' for i in order[:8]))
        start = max(1, int(panel.get('heat_start') or 1))
        order = order[start - 1:start - 1 + max(1, int(panel.get('top_n') or 15))]
        limit = int(panel.get('heat_max_label') or 0)
        names_of = [(_short_row_label(patterns[ids[i]], per_col[:, ids[i]], exprs, shown, limit)
                     or str(uniq[i])) for i in order]
        rows = [f'{name} ({counts[i]})' if panel.get('show_n', True) else name
                for name, i in zip(names_of, order)]
        M = np.array([summarise(codes == ids[i]) for i in order], dtype=float)
        row_title = 'Particle combination'
        unit = ''
    else:
        groups = resolve_groups(panel, table)
        rows = [g.label for g in groups]
        M = np.array([summarise(g.mask) for g in groups], dtype=float)
        if panel.get('heat_sort') in ('element', 'element_total', 'element_mean', 'name') and len(rows) > 1:
            if panel.get('heat_sort') == 'element':
                col = _sort_column(panel, exprs, table)
                order = np.argsort(-np.nan_to_num(M[:, col], nan=-np.inf), kind='stable')
            elif panel.get('heat_sort') == 'element_total':
                col = _sort_column(panel, exprs, table)
                column = evaluate(exprs[col], table)
                totals = np.array([_element_total(column, g.mask) for g in groups])
                order = np.argsort(-totals, kind='stable')
            elif panel.get('heat_sort') == 'element_mean':
                col = _sort_column(panel, exprs, table)
                column = evaluate(exprs[col], table)
                means = np.array([_element_mean(column, g.mask) for g in groups])
                order = np.argsort(-means, kind='stable')
            else:
                order = np.argsort(np.array(rows, dtype=str), kind='stable')
            M = M[order]
            spreads[:] = [spreads[i] for i in order]
            rows = [rows[i] for i in order]
        row_title = ''
        unit = ''
    if M.size == 0:
        raise ExpressionError('Nothing to show')
    if rows_mode == 'combinations':
        used = np.isfinite(M).any(axis=0) & (np.nan_to_num(M, nan=0.0) != 0).any(axis=0)
        if used.any() and not used.all():
            M = M[:, used]
            cols = [c for c, u in zip(cols, used) if u]
            spreads[:] = [[x for x, u in zip(row, used) if u] for row in spreads]
    norm_mode = panel.get('heat_norm', 'none')
    S = np.array([[x if x is not None else '' for x in row] for row in spreads], dtype=object) \
        if spreads and len(spreads) == M.shape[0] else None
    with np.errstate(all='ignore'):
        if norm_mode == 'row':
            M = M / np.nanmax(np.abs(M), axis=1, keepdims=True)
        elif norm_mode == 'column':
            M = M / np.nanmax(np.abs(M), axis=0, keepdims=True)
        elif norm_mode == 'zscore':
            M = (M - np.nanmean(M, axis=0, keepdims=True)) / np.nanstd(M, axis=0, keepdims=True)
    label = {'mean': 'Mean', 'median': 'Median', 'sum': 'Sum', 'detect': 'Detected in (%)',
             'count': 'Particles detected', 'gmean': 'Geometric mean', 'mode': 'Mode'}.get(agg, agg)
    if (percent or norm_mode == 'particle') and agg not in ('detect', 'count'):
        if percent:
            short = _shown(HEAT_LABELS.get(quantity, HEAT_QUANTITIES[quantity]))
            label = short if agg == 'mean' else f'{label} ({short})'
        else:
            label += ' (% of particle)'
    elif quantity and agg not in ('detect', 'count'):
        label += f' ({_shown(HEAT_QUANTITIES[quantity])})'
    if rows_mode == 'particles':
        label = unit
    if norm_mode == 'row':
        label += ' (÷ row max)'
    elif norm_mode == 'column':
        label += ' (÷ column max)'
    elif norm_mode == 'zscore':
        label = 'z-score per column'
    transpose = bool(panel.get('transpose'))
    if transpose:
        M = M.T
        S = S.T if S is not None else None
        rows, cols = cols, rows
    cmap = cmap_name(panel)
    finite = M[np.isfinite(M)]
    norm = None
    if panel.get('log_color') and finite.size and (finite > 0).any():
        norm = mcolors.LogNorm(vmin=finite[finite > 0].min(), vmax=finite.max())
    img = ax.imshow(np.ma.masked_invalid(M), cmap=cmap, aspect='auto', interpolation='nearest',
                    norm=norm)
    handles(report, panel)['matrix'] = {'values': M, 'rows': list(rows), 'cols': list(cols),
                                         'label': label}
    if rows_mode == 'particles':
        rot = xtick_rotation(panel)
        if transpose:
            ax.set_yticks(range(len(rows)))
            ax.set_yticklabels(rows)
            ax.set_xticks([])
            ax.set_xlabel(panel.get('x_label') or row_title)
        else:
            ax.set_xticks(range(len(cols)))
            ax.set_xticklabels(cols, rotation=rot, ha='right' if 0 < rot < 90 else 'center',
                               rotation_mode='anchor' if rot % 90 else 'default')
            ax.set_yticks([])
            ax.set_ylabel(panel.get('y_label') or row_title)
        for side in ('top', 'right', 'left', 'bottom'):
            ax.spines[side].set_visible(False)
        if panel.get('title'):
            ax.set_title(panel['title'])
    else:
        _matrix_ticks(ax, panel, rows, cols)
        if row_title and not transpose and not panel.get('y_label'):
            ax.set_ylabel(row_title)
        if panel.get('x_label'):
            ax.set_xlabel(panel['x_label'])
        if panel.get('y_label'):
            ax.set_ylabel(panel['y_label'])
        if panel.get('annotate', True) and M.size <= 400 and finite.size:
            vmin, vmax = float(np.nanmin(finite)), float(np.nanmax(finite))
            size = cell_fontsize(fig, ax, M.shape[1], M.shape[0])
            for i in range(M.shape[0]):
                for j in range(M.shape[1]):
                    v = M[i, j]
                    if np.isfinite(v):
                        txt = f'{v:.0f}' if abs(v) >= 100 else f'{v:.3g}'
                        if S is not None and norm_mode in ('none', 'particle') and S[i, j]:
                            txt += S[i, j]
                        shade = v if norm is None else (np.log10(max(v, 1e-300)) if v > 0 else vmin)
                        lo = vmin if norm is None else np.log10(max(norm.vmin, 1e-300))
                        hi = vmax if norm is None else np.log10(norm.vmax)
                        _cell_text(ax, j, i, txt, shade, lo, hi, cmap, size)
    _colorbar(fig, ax, img, panel, report, label)
    report.counts[panel['id']] = int(base.sum())


def _shown(text):
    """*text* with its base unit shown in the app's chosen unit."""
    from utils.unit import units
    return units.relabel(text)


HEAT_QUANTITIES = {
    '': 'Same as the figure',
    'counts': 'Counts',
    'mass': 'Element mass (fg)',
    'pmass': 'Particle mass (fg)',
    'moles': 'Element moles (fmol)',
    'pmoles': 'Particle moles (fmol)',
    'mass_pct': 'Element mass %',
    'pmass_pct': 'Particle mass %',
    'moles_pct': 'Element mole %',
    'pmoles_pct': 'Particle mole %',
}
"""Quantities a heatmap can show, as in the canvas heatmap node.

The ``%`` choices give each element's share of the particle it sits in,
computed particle by particle over the listed isotopes, so a cell is the
typical composition of the particles in that row.
"""

HEAT_LABELS = {'mass_pct': 'Mass %', 'moles_pct': 'Mole %'}
"""Colour bar names of the element % quantities."""

HEAT_SORTS = {
    'count': 'Number of particles',
    'amount': 'Share of the summed amount',
    'element': 'Value of one element',
    'element_total': 'Total of one element',
    'element_mean': 'Mean of one element',
    'name': 'Name',
}
"""How heatmap rows can be ranked."""

HEAT_COL_ORDERS = {
    'atomic': 'By atomic number',
    'list': 'As listed',
    'mass': 'By isotope mass',
    'abundance': 'Most often detected first',
    'name': 'Alphabetical',
}
"""How heatmap columns can be ordered."""

HEAT_SEARCH_MODES = {
    'contains': 'Rows containing them (partial match)',
    'exact': 'Rows with exactly these elements',
}
"""How the element search narrows the heatmap rows."""


HEAT_SPREADS = {'none': 'None', 'sd': '± SD', 'sem': '± SEM', 'iqr': 'IQR (Q1–Q3)',
                'minmax': 'Min – max', 'cv': 'CV %'}
"""Spread written under each heatmap value."""


def _mode_estimate(v):
    """Midpoint of the densest histogram bin (bins = √n, between 5 and 50)."""
    if v.size < 2 or np.ptp(v) == 0:
        return float(v[0]) if v.size else np.nan
    counts, edges = np.histogram(v, bins=int(np.clip(np.sqrt(v.size), 5, 50)))
    k = int(np.argmax(counts))
    return float((edges[k] + edges[k + 1]) / 2)


def _fmt(v):
    return f'{v:.0f}' if abs(v) >= 100 else f'{v:.2g}'


def _spread(v, kind):
    """Text of one cell's spread (starting with a line break), or None."""
    if kind == 'none' or v.size < 2:
        return None
    if kind in ('sd', 'sem'):
        sd = float(np.std(v, ddof=1))
        return f'\n± {_fmt(sd if kind == "sd" else sd / np.sqrt(v.size))}'
    if kind == 'iqr':
        q1, q3 = np.percentile(v, [25, 75])
        return f'\n({_fmt(q1)}–{_fmt(q3)})'
    if kind == 'minmax':
        return f'\n({_fmt(v.min())}–{_fmt(v.max())})'
    if kind == 'cv':
        m = float(np.mean(v))
        return f'\n({100 * np.std(v, ddof=1) / m:.0f}%)' if m else None
    return None


def draw_cooccurrence(fig, ax, panel, table, report, style):
    """How often isotopes are detected together in the same particle."""
    exprs = item_exprs(panel, table)
    if len(exprs) < 2:
        raise ExpressionError('List at least two isotopes or expressions')
    base = base_mask(panel, table)
    det = np.vstack([(np.nan_to_num(evaluate(e, table), nan=0.0) > 0) & base for e in exprs])
    n = max(1, int(base.sum()))
    hits = det.astype(float)
    both = np.rint(hits @ hits.T).astype(int)
    mode = panel.get('cooc_mode', 'joint')
    with np.errstate(all='ignore'):
        if mode == 'conditional':
            M = 100.0 * both / np.diag(both)[:, None]
            label = '% of row particles with column isotope'
        elif mode == 'count':
            M = both.astype(float)
            label = 'Particles containing both'
        else:
            M = 100.0 * both / n
            label = '% of particles containing both'
    k = len(exprs)
    tri = panel.get('triangle', 'full')
    show = np.ones((k, k), dtype=bool)
    if tri == 'lower':
        show = np.tril(show)
    elif tri == 'upper':
        show = np.triu(show)
    data = np.where(show, M, np.nan)
    cmap = cmap_name(panel)
    img = ax.imshow(np.ma.masked_invalid(data), cmap=cmap, aspect='auto', interpolation='nearest')
    names = [item_label(panel, e, table, style, short=True) for e in exprs]
    _matrix_ticks(ax, panel, names, names)
    handles(report, panel)['matrix'] = {'values': data, 'rows': names, 'cols': names, 'label': label}
    finite = data[np.isfinite(data)]
    if panel.get('annotate', True) and k <= 20 and finite.size:
        vmin, vmax = float(finite.min()), float(finite.max())
        for i in range(k):
            for j in range(k):
                if show[i, j] and np.isfinite(M[i, j]):
                    txt = f'{M[i, j]:.0f}' if mode == 'count' else f'{M[i, j]:.1f}'
                    _cell_text(ax, j, i, txt, M[i, j], vmin, vmax, cmap, cell_fontsize(fig, ax, k, k))
    _colorbar(fig, ax, img, panel, report, label)
    report.counts[panel['id']] = int(base.sum())


def draw_pairs(fig, ax, panel, table, report, style):
    """Scatter matrix: every pair of isotopes, histograms on the diagonal."""
    exprs = item_exprs(panel, table)[:6]
    if len(exprs) < 2:
        raise ExpressionError('List two to six isotopes or expressions')
    groups = resolve_groups(panel, table)
    log = bool(panel.get('log_values'))
    drop = panel.get('drop_zeros', True)
    values = [evaluate(e, table) for e in exprs]
    names = [item_label(panel, e, table, style) for e in exprs]
    k = len(exprs)
    pos = ax.get_position()
    ax.axis('off')
    gap = 0.012
    w = (pos.width - gap * (k - 1)) / k
    h = (pos.height - gap * (k - 1)) / k
    grid = [[None] * k for _ in range(k)]
    extra = []
    size = max(1.0, float(panel.get('marker_size') or 12) * 0.5)
    alpha = float(panel.get('alpha') or 0.7)
    upper = panel.get('pairs_upper', 'r')
    method = panel.get('corr_method', 'pearson')
    for i in range(k):
        for j in range(k):
            if j > i and upper == 'empty':
                continue
            sub = fig.add_axes([pos.x0 + j * (w + gap), pos.y0 + (k - 1 - i) * (h + gap), w, h])
            sub.set_zorder(ax.get_zorder())
            grid[i][j] = sub
            extra.append(sub)
            xv, yv = values[j], values[i]
            if i == j:
                for g in groups:
                    m = g.mask & finite_mask(xv, log_flags=(log,))
                    if drop:
                        m &= xv != 0
                    if m.sum() < 2:
                        continue
                    edges = bin_edges(xv[m], 25, log)
                    sub.hist(xv[m], bins=edges, histtype='stepfilled', alpha=0.55, color=g.color)
                if log:
                    sub.set_xscale('log')
                sub.set_yticks([])
            elif j < i or upper == 'scatter':
                for g in groups:
                    m = g.mask & finite_mask(xv, yv, log_flags=(log, log))
                    if drop:
                        m &= (xv != 0) & (yv != 0)
                    sub.scatter(xv[m], yv[m], s=size, color=g.color, alpha=alpha, linewidths=0,
                                rasterized=True, label=g.label)
                if log:
                    sub.set_xscale('log')
                    sub.set_yscale('log')
            else:
                m = base_mask(panel, table) & finite_mask(xv, yv, log_flags=(log, log))
                if drop:
                    m &= (xv != 0) & (yv != 0)
                if m.sum() >= 3:
                    a, b = (np.log10(xv[m]), np.log10(yv[m])) if log else (xv[m], yv[m])
                    r, p = correlation(a, b, method)
                    t = sub.text(0.5, 0.5, f'{r:.2f}{_stars(p)}', transform=sub.transAxes,
                                 ha='center', va='center', fontsize='large',
                                 color='#b42318' if r < 0 else '#1c4f95')
                    t._fb_cell = True
                sub.set_xticks([])
                sub.set_yticks([])
            for side in ('top', 'right'):
                sub.spines[side].set_visible(False)
            if i < k - 1:
                sub.tick_params(labelbottom=False)
            else:
                sub.set_xlabel(names[j])
            if j > 0:
                sub.tick_params(labelleft=False)
            elif i > 0:
                sub.set_ylabel(names[i])
            sub.tick_params(labelsize='x-small')
    if panel.get('title'):
        ax.set_title(panel['title'])
        ax.title.set_visible(True)
    handles(report, panel)['extra_axes'] = extra
    if len(groups) > 1 and panel.get('legend', True):
        from matplotlib.lines import Line2D
        proxies = [Line2D([], [], ls='', marker='o', color=g.color, label=g.label) for g in groups]
        ax.legend(handles=proxies, loc='upper right', bbox_to_anchor=(1.0, 1.0), frameon=False,
                  fontsize=panel.get('legend_size') or 'small')
    report.counts[panel['id']] = int(base_mask(panel, table).sum())
