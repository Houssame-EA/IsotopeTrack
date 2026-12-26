"""The figures with the scores for each number of clusters."""

from __future__ import annotations

import math

import matplotlib.ticker as mticker
import numpy as np

from results.cluster.best_k import (
    K_RULE_ELBOW,
    K_RULE_USUAL,
    metric_pick_k,
    metric_rule,
    rule_words,
)
from results.cluster.look import (
    ALGO_LINE_STYLES,
    current_plot_palette,
    empty_message,
    font_scale,
    plot_theme,
    style_ax,
)
from results.cluster.metrics import DEFAULT_METRICS, METRIC_REGISTRY
from results.cluster.options import DENSITY_BASED_ALGOS

METRIC_CHIP = {'Silhouette': 'Sil', 'Calinski-Harabasz': 'CH', 'Davies-Bouldin': 'DB',
                'S_Dbw': 'S_Dbw', 'Xie-Beni': 'XB', 'PBM': 'PBM', 'Dunn-Sym': 'Dunn',
                'C-index': 'C-idx'}
"""Short metric names for the toolbar chips when more than three metrics are on."""


_METRIC_LINE_COLORS = ['#2563EB', '#E67E22', '#16A085', '#9333EA',
                       '#DC2626', '#0891B2', '#CA8A04', '#DB2777']


METRIC_SHORT = {'Calinski-Harabasz': 'Calinski-H.', 'Davies-Bouldin': 'Davies-B.'}


def eval_font(cfg, role, scale=0.82, bold=False):
    """Return a font for the ① Evaluation summary, a little smaller than other figures.

    The summary packs a card, a heatmap and one chart per metric into one
    figure, so its text uses the user's font settings at ``scale`` of their
    usual size.

    Args:
        cfg (dict): Node configuration with the font settings.
        role (str): A role accepted by :func:`font_scale`.
        scale (float): Size factor.
        bold (bool): Use a bold weight.

    Returns:
        matplotlib.font_manager.FontProperties: The font.
    """
    fp = font_scale(cfg, role)[0].copy()
    fp.set_size(max(fp.get_size_in_points() * scale, 6.5))
    if bold:
        fp.set_weight('bold')
    return fp


def style_eval_ax(ax, cfg, title='', xlabel=''):
    """Style one ① Evaluation chart with the summary's smaller fonts."""
    style_ax(ax, cfg)
    th = plot_theme(cfg)
    tick = eval_font(cfg, 'tick')
    for lab in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        lab.set_fontproperties(tick)
    ax.tick_params(labelsize=tick.get_size_in_points(), colors=th['text'])
    if xlabel:
        ax.set_xlabel(xlabel, fontproperties=eval_font(cfg, 'label'), color=th['text'])
    if title:
        ax.set_title(title, fontproperties=eval_font(cfg, 'label', bold=True),
                     color=th['text'], loc='left', pad=6)


def fit_k_axis(ax, k_values, tested):
    """Keep the tested numbers of clusters readable next to a much larger one.

    Algorithms that choose the number themselves (DBSCAN, OPTICS …) can find
    ten times more clusters than were tested. Their numbers get even steps
    after the tested ones, so the curves are not squeezed; every value stays
    at its own K.

    Args:
        ax (matplotlib.axes.Axes): The chart; its x values are K.
        k_values (Iterable[int]): Every K in the chart.
        tested (Iterable[int]): The K values that were tested one by one.
    """
    ks = sorted({int(k) for k in k_values})
    tested = sorted({int(k) for k in tested})
    far = [k for k in ks if tested and k > tested[-1] + 1]
    if len(tested) < 2 or not far:
        ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
        return
    first, last = min(ks[0], tested[0]), tested[-1]
    step = max((last - first) * 0.16, 0.8)
    knots = [first - 1000, last, *far, far[-1] + 1000]
    places = [first - 1000, last, *(last + step * (i + 1) for i in range(len(far)))]
    places.append(places[-1] + 1000)
    ax.set_xscale('function', functions=(lambda k: np.interp(k, knots, places),
                                         lambda x: np.interp(x, places, knots)))
    near = mticker.MaxNLocator(integer=True, nbins=6).tick_values(first, last)
    ax.xaxis.set_major_locator(mticker.FixedLocator([k for k in near if first <= k <= last] + far))
    ax.xaxis.set_minor_locator(mticker.NullLocator())
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda k, _pos: f"{k:.0f}"))
    edge = step * 0.45
    ax.set_xlim(first - edge, np.interp(places[-2] + edge, places, knots))


def draw_line_legend(fig, cfg, pal, lines):
    """Name the lines of all charts once, below them.

    Args:
        fig (matplotlib.figure.Figure): The figure.
        cfg (dict): Node configuration with the font settings.
        pal (dict): Colours of the theme.
        lines (dict): Algorithm → one of its lines.
    """
    fig.legend(list(lines.values()), list(lines), loc='lower center',
               ncol=min(len(lines), 6), prop=eval_font(cfg, 'legend'), frameon=False,
               labelcolor=pal.get('text', '#1E293B'), bbox_to_anchor=(0.5, 0.003))


def summary_height(n_rows):
    """Return the height in inches of the top row of the evaluation summary.

    Args:
        n_rows (int): Rows of the heatmap, one for each algorithm and metric.
    """
    return float(np.clip(0.115 * n_rows + 0.5, 3.0, 4.6))


def compact_number(x, _pos=None):
    """Format an axis value briefly: 6,072 → 6.1k, 1.5e7 → 15M."""
    a = abs(x)
    if a >= 1e6:
        return f"{x / 1e6:.3g}M"
    if a >= 1e4:
        return f"{x / 1e3:.3g}k"
    if a >= 1e3:
        return f"{x:,.0f}"
    return f"{x:.3g}"


def k_text(ks):
    """Describe one or more candidate K values: ``5``, ``4 or 5``, ``2, 3 or 5``, ``3–9``."""
    ks = sorted(set(int(k) for k in ks))
    if not ks:
        return '—'
    if len(ks) == 1:
        return str(ks[0])
    if len(ks) <= 3:
        return ', '.join(str(k) for k in ks[:-1]) + f" or {ks[-1]}"
    return f"{ks[0]}–{ks[-1]}"


def _scaled_better_up(scores, metric):
    """Rescale a metric curve to 0–1 with 1 at its best value.

    Args:
        scores (list[float]): The metric at each K.
        metric (str): Metric name, for its direction.

    Returns:
        np.ndarray: Values in [0, 1]; NaN where the score is not finite, and
            0.5 everywhere when the curve is flat.
    """
    v = np.asarray(scores, dtype=float)
    if METRIC_REGISTRY[metric]['direction'] == 'min':
        v = -v
    ok = np.isfinite(v)
    out = np.full(v.shape, np.nan)
    if not ok.any():
        return out
    lo, hi = np.nanmin(v[ok]), np.nanmax(v[ok])
    out[ok] = 0.5 if hi - lo <= 1e-12 else (v[ok] - lo) / (hi - lo)
    return out


def _eval_rows(eval_results, algos, metrics):
    """Return ``[(algo, metric, k_values, scores)]`` for curves with data."""
    rows = []
    for algo in algos:
        res = eval_results.get(algo, {})
        k_vals = list(res.get('k_values', []))
        for metric in metrics:
            scores = res.get(METRIC_REGISTRY[metric]['key'], [])
            if k_vals and scores and len(scores) == len(k_vals):
                rows.append((algo, metric, k_vals, list(scores)))
    return rows


def _draw_k_card(ax, cfg, pal, metrics, optimal_per_metric, optimal_k,
                 selected_metric, k_rule, bootstrap_stability, scope=None):
    """Draw the "Metrics suggest" card: candidate K, each metric's pick, the K in use.

    Args:
        scope (str or None): An algorithm name when the card shows only that
            algorithm's picks; None when it shows the picks voted across all
            algorithms.
    """
    from matplotlib.patches import FancyBboxPatch
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    accent = pal.get('accent', '#2563EB')
    text = pal.get('text', '#1E293B')
    muted = pal.get('text_muted', '#64748B')
    ax.add_patch(FancyBboxPatch((0.01, 0.01), 0.98, 0.98,
                                boxstyle='round,pad=0,rounding_size=0.03',
                                transform=ax.transAxes, fc=pal.get('plot_bg', '#FFFFFF'),
                                ec=accent, lw=1.4, clip_on=False))
    fp_label = eval_font(cfg, 'label')
    fp_small = eval_font(cfg, 'legend', 0.9)
    big = eval_font(cfg, 'title', 1.9, bold=True)
    picks = {m: optimal_per_metric[m] for m in metrics if m in (optimal_per_metric or {})}
    ax.text(0.07, 0.92, f"Metrics suggest{f' for {scope}' if scope else ''}",
            fontproperties=fp_label, color=muted, va='top', transform=ax.transAxes)
    ax.text(0.07, 0.80, f"K = {k_text(picks.values())}", fontproperties=big,
            color=accent, va='top', transform=ax.transAxes)
    agree = len(set(picks.values()))
    note = ('all metrics agree' if agree == 1 and picks
            else f"{len(picks)} metrics, {agree} answers" if picks else 'no metric could pick')
    ax.text(0.07, 0.63, note, fontproperties=fp_small, color=muted, va='top',
            transform=ax.transAxes)
    y = 0.54
    if len(picks) > 4:
        rows = []
        for k in sorted(set(picks.values())):
            names = [METRIC_CHIP.get(m, m) for m, v in picks.items() if v == k]
            rows.append((', '.join(names), k))
    else:
        rows = [(f"{METRIC_SHORT.get(m, m)} · {rule_words(m, k_rule)}", k)
                for m, k in picks.items()]
    step = min(0.075, 0.24 / max(len(rows), 1))
    for label, k in rows:
        bold = fp_small.copy()
        if optimal_k is not None and k == optimal_k:
            bold.set_weight('bold')
        ax.text(0.07, y, label, fontproperties=fp_small, color=text, va='top',
                transform=ax.transAxes)
        ax.text(0.93, y, f"K = {k}", fontproperties=bold, color=text, va='top',
                ha='right', transform=ax.transAxes)
        y -= step
    if optimal_k is not None:
        used = f"② Cluster uses K = {optimal_k}"
        if selected_metric and picks.get(selected_metric) == optimal_k:
            used += f" ({METRIC_SHORT.get(selected_metric, selected_metric)})"
        bold = fp_small.copy()
        bold.set_weight('bold')
        ax.text(0.07, 0.27, used, fontproperties=bold, color=text, va='top',
                transform=ax.transAxes)
    stab = (bootstrap_stability or {}).get(selected_metric) if selected_metric else None
    if stab and stab.get('n'):
        hint = (f"Bootstrap: K = {stab['mode_k']} in {stab['mode_frac']:.0%} "
                f"of {stab['n']} resamples")
    elif agree > 1:
        hint = 'They disagree: Bootstrap K shows\nwhich K is more stable'
    else:
        hint = 'Click a point or a column\nto use another K'
    ax.text(0.07, 0.17, hint, fontproperties=fp_small, color=muted, va='top',
            transform=ax.transAxes, linespacing=1.3)


def _draw_k_heatmap(fig, spec, cfg, pal, rows, picks, used_k, k_rule):
    """Draw every algorithm × metric as a row coloured from worst to best, plus a vote row."""
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle
    all_k = sorted({k for _, _, ks, _ in rows for k in ks})
    grid = np.full((len(rows), len(all_k)), np.nan)
    stars = []
    for r, (algo, metric, ks, scores) in enumerate(rows):
        scaled = _scaled_better_up(scores, metric)
        for k, v in zip(ks, scaled):
            grid[r, all_k.index(k)] = v
        stars.append(all_k.index(picks[(algo, metric)]))
    votes = np.zeros(len(all_k))
    for c in stars:
        votes[c] += 1
    sub = spec.subgridspec(2, 1, height_ratios=[max(len(rows), 1), 1.3], hspace=0.08)
    ax = fig.add_subplot(sub[0])
    vx = fig.add_subplot(sub[1], sharex=ax)
    face = pal.get('plot_bg', '#FFFFFF')
    accent = pal.get('accent', '#2563EB')
    text = pal.get('text', '#1E293B')
    cmap = LinearSegmentedColormap.from_list('better', [face, accent]).with_extremes(
        bad=pal.get('surface_alt', '#F1F5F9'))
    img = ax.imshow(np.ma.masked_invalid(grid), aspect='auto', cmap=cmap, vmin=0, vmax=1,
                    interpolation='nearest', picker=True)
    img._eval_k_values = list(all_k)
    fp_tick = eval_font(cfg, 'tick')
    dense = len(rows) > 14
    fp_cell = eval_font(cfg, 'legend', 0.75 if dense else 0.9)
    values = [grid[r, c] for r, c in enumerate(stars)]
    ax.scatter(stars, range(len(rows)), marker='*', s=26 if dense else 60, lw=0, zorder=4,
               c=['white' if v > 0.55 else text for v in values])
    prev = None
    for r, (algo, _, _, _) in enumerate(rows):
        if prev is not None and algo != prev:
            ax.axhline(r - 0.5, color=face, lw=2.5)
        prev = algo
    order = list(dict.fromkeys(m for _, m, _, _ in rows))
    if dense and len(order) > 1:
        places = {}
        for r, (algo, _, _, _) in enumerate(rows):
            places.setdefault(algo, []).append(r)
        ax.set_yticks([sum(p) / len(p) for p in places.values()])
        ax.set_yticklabels(list(places), fontproperties=eval_font(cfg, 'legend', 0.95),
                           color=text)
        lines = ', '.join(METRIC_SHORT.get(m, m) for m in order)
        title = f"Best K of each algorithm  ·  lines: {lines}  ·  stronger colour = better  ·  ★ = pick"
    else:
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([f"{a} · {METRIC_SHORT.get(m, m)}" for a, m, _, _ in rows],
                           fontproperties=fp_cell, color=text)
        title = "Every algorithm and metric  ·  stronger colour = better  ·  ★ = each row's pick"
    for c in range(1, len(all_k)):
        ax.axvline(c - 0.5, color=face, lw=1.5)
        vx.axvline(c - 0.5, color=face, lw=1.5)
    ax.tick_params(axis='x', bottom=False, labelbottom=False)
    ax.tick_params(axis='y', length=0)
    vimg = vx.imshow(votes[None, :], aspect='auto', cmap=cmap, vmin=0,
                     vmax=max(votes.max(), 1), interpolation='nearest', picker=True)
    vimg._eval_k_values = list(all_k)
    bold = fp_cell.copy()
    bold.set_weight('bold')
    for c, v in enumerate(votes):
        if v:
            vx.text(c, 0, f"{int(v)}", ha='center', va='center', fontproperties=bold,
                    color='white' if v > votes.max() / 2 else text)
    vx.set_yticks([0])
    vx.set_yticklabels(['Votes'], fontproperties=bold, color=text)
    vx.set_xticks(range(len(all_k)))
    vx.set_xticklabels([str(k) for k in all_k], fontproperties=fp_tick, color=text)
    vx.tick_params(length=0)
    vx.set_xlabel('Number of clusters (K)', fontproperties=eval_font(cfg, 'label'),
                  color=text)
    for a in (ax, vx):
        for sp in a.spines.values():
            sp.set_visible(False)
    if used_k in all_k:
        c = all_k.index(used_k)
        for a, n in ((ax, len(rows)), (vx, 1)):
            a.add_patch(Rectangle((c - 0.5, -0.5), 1, n, fill=False, ec=accent, lw=2,
                                  zorder=5))
    ax.set_title(title,
                 fontproperties=eval_font(cfg, 'label', bold=True), color=text, loc='left',
                 pad=6)


def _draw_k_single(fig, spec, cfg, pal, rows, picks, used_k, algo):
    """Draw one algorithm's metrics on a shared 0–1 'higher is better' scale."""
    ax = fig.add_subplot(spec)
    style_eval_ax(ax, cfg, xlabel='Number of clusters (K)',
                   title=f"{algo}  ·  every metric scaled 0–1, higher = better")
    for i, (_, metric, ks, scores) in enumerate(rows):
        color = _METRIC_LINE_COLORS[i % len(_METRIC_LINE_COLORS)]
        g = _scaled_better_up(scores, metric)
        ax.plot(ks, g, '-o', color=color, lw=cfg.get('eval_line_width', 1.8) + 0.4,
                ms=cfg.get('eval_marker_size', 5), label=metric, picker=5)
        k = picks[(algo, metric)]
        if k in ks:
            ax.plot([k], [g[ks.index(k)]], marker='*', ms=15, color=color,
                    mec=pal.get('plot_bg', '#FFFFFF'), zorder=6)
    if used_k is not None:
        ax.axvspan(used_k - 0.4, used_k + 0.4, color=pal.get('accent', '#2563EB'),
                   alpha=0.12, lw=0)
    ax.set_ylim(-0.06, 1.1)
    ax.set_yticks([0, 0.5, 1])
    ax.set_yticklabels(['worst', '', 'best'])
    ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    leg = ax.legend(prop=eval_font(cfg, 'legend'), loc='best', framealpha=0.9,
                    facecolor=pal.get('plot_bg', '#FFFFFF'),
                    edgecolor=pal.get('border_str', '#CBD5E1'),
                    labelcolor=pal.get('text', '#1E293B'))
    if leg:
        leg.get_frame().set_linewidth(0.5)


def draw_evaluation(fig, eval_results, cfg, optimal_k=None,
                     view_algo='All Algorithms',
                     optimal_per_metric=None, selected_metric=None,
                     bootstrap_stability=None):
    """Draw the ① Evaluation summary on a matplotlib Figure.

    The top row answers "which K?": a card with the K the metrics suggest
    (a range when they disagree), each metric's own pick and rule, and the K
    ② Cluster will use. Next to it, with every algorithm shown, a heatmap has
    one row per algorithm and metric scaled from worst to best, a ★ at each
    row's pick and a row counting the votes per K; with one algorithm shown,
    its metrics share one 0–1 "higher is better" chart instead. The bottom row
    keeps one chart per metric with the raw values. Clicking a point, a heatmap
    cell or a vote sets K.

    Args:
        fig (matplotlib.figure.Figure): Figure to draw on.
        eval_results (dict): ``{algo: {'k_values': [...], '<key>': [...]}}``.
        cfg (dict): Node configuration (metrics, fonts, theme, ``k_rule``).
        optimal_k (int or None): The K ② Cluster will use.
        view_algo (str): ``'All Algorithms'`` or a single algorithm name.
        optimal_per_metric (dict or None): ``{metric: k}`` picked per metric.
        selected_metric (str or None): The metric whose K is in use.
        bootstrap_stability (dict or None): Bootstrap summary per metric.
    """
    fig.clear()
    pal = cfg.get('_theme') or current_plot_palette()
    k_rule = cfg.get('k_rule', K_RULE_USUAL)
    enabled_metrics = cfg.get('enabled_metrics', list(DEFAULT_METRICS))
    metrics = [m for m in enabled_metrics if m in METRIC_REGISTRY]
    if not metrics:
        empty_message(fig.add_subplot(111), cfg, 'No metrics selected')
        return
    algos = list(eval_results.keys()) if view_algo == 'All Algorithms' else (
        [view_algo] if view_algo in eval_results else [])
    rows = _eval_rows(eval_results, algos, metrics)
    if not rows:
        empty_message(fig.add_subplot(111), cfg, 'No algorithm data')
        return
    picks = {(a, m): metric_pick_k(ks, sc, m, k_rule=k_rule) for a, m, ks, sc in rows}
    shown_metrics = [m for m in metrics if any(r[1] == m for r in rows)]
    gmm_res = (eval_results.get('Gaussian Mixture', {})
               if 'Gaussian Mixture' in algos else {})
    has_bic = bool(gmm_res.get('gmm_bic'))
    n_panels = len(shown_metrics) + (1 if has_bic else 0)
    cols = min(n_panels, 4)
    n_rows = math.ceil(n_panels / cols)
    fig.set_layout_engine('none')
    fig.subplots_adjust(left=0.055, right=0.985, top=0.965, bottom=0.075 + (0.055 if len(algos) > 1 else 0.0))
    top_in = summary_height(len(rows))
    rest_in = max(fig.get_figheight() * 0.86 - top_in, 1.0)
    outer = fig.add_gridspec(2, 1, height_ratios=[top_in, rest_in], hspace=0.3)
    many = len(algos) > 1
    top = outer[0].subgridspec(1, 3, width_ratios=[1.0, 0.78 if many else 0.24, 2.45],
                               wspace=0.0)
    card_ax = fig.add_subplot(top[0])
    if many:
        _draw_k_card(card_ax, cfg, pal, shown_metrics, optimal_per_metric, optimal_k,
                     selected_metric, k_rule, bootstrap_stability)
    else:
        own = {m: picks[(algos[0], m)] for m in shown_metrics if (algos[0], m) in picks}
        _draw_k_card(card_ax, cfg, pal, shown_metrics, own, optimal_k,
                     selected_metric, k_rule, bootstrap_stability, scope=algos[0])
    if many:
        _draw_k_heatmap(fig, top[2], cfg, pal, rows, picks, optimal_k, k_rule)
    else:
        _draw_k_single(fig, top[2], cfg, pal, rows, picks, optimal_k, algos[0])
    bottom = outer[1].subgridspec(n_rows, cols, hspace=0.55, wspace=0.28)
    lines = {}
    tested = [k for a, _, ks, _ in rows if a not in DENSITY_BASED_ALGOS for k in ks]
    for i, metric in enumerate(shown_metrics):
        ax = fig.add_subplot(bottom[i // cols, i % cols])
        for algo, m, ks, scores in rows:
            if m != metric:
                continue
            style = ALGO_LINE_STYLES.get(algo, dict(color='#64748B', ls='-', marker='o'))
            lines[algo], = ax.plot(
                    ks, scores, color=style['color'], linestyle=style['ls'],
                    marker=style['marker'], markersize=cfg.get('eval_marker_size', 5) - 1,
                    linewidth=cfg.get('eval_line_width', 1.8), label=algo, alpha=0.9,
                    picker=5)
            if k_rule == K_RULE_ELBOW or metric_rule(metric, k_rule) == 'elbow':
                if len(algos) == 1 and len(ks) >= 3:
                    ax.plot([ks[0], ks[-1]], [scores[0], scores[-1]], ls=':', lw=1,
                            color=pal.get('text_muted', '#64748B'))
            k = picks[(algo, metric)]
            if k in ks:
                ax.plot([k], [scores[ks.index(k)]], marker='*', ms=11,
                        color=style['color'], mec=pal.get('plot_bg', '#FFFFFF'), zorder=6)
        if many:
            k_metric = (optimal_per_metric or {}).get(metric)
        else:
            k_metric = picks.get((algos[0], metric))
        if k_metric is not None:
            active = metric == selected_metric and k_metric == optimal_k
            ax.axvline(k_metric, color=pal.get('accent', '#2563EB') if active
                       else pal.get('text_muted', '#94A3B8'),
                       linestyle='--', linewidth=1.6 if active else 1.0,
                       alpha=0.9 if active else 0.6)
        arrow = '↓' if METRIC_REGISTRY[metric]['direction'] == 'min' else '↑'
        style_eval_ax(ax, cfg, xlabel='K',
                       title=f"{METRIC_SHORT.get(metric, metric)} {arrow}  ·  "
                             f"{rule_words(metric, k_rule)}"
                             + (f" → {k_metric}" if k_metric is not None else ''))
        fit_k_axis(ax, [k for _, m, ks, _ in rows if m == metric for k in ks], tested)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(compact_number))
    if many:
        draw_line_legend(fig, cfg, pal, lines)
    if has_bic:
        i = len(shown_metrics)
        ax = fig.add_subplot(bottom[i // cols, i % cols])
        k_vals = gmm_res.get('k_values', [])
        bic = gmm_res.get('gmm_bic', [])
        aic = gmm_res.get('gmm_aic', [])
        if k_vals and len(bic) == len(k_vals):
            ax.plot(k_vals, bic, color='#9333EA', marker='o',
                    markersize=cfg.get('eval_marker_size', 5) - 1,
                    linewidth=cfg.get('eval_line_width', 1.8), label='BIC', picker=5)
            if len(aic) == len(k_vals):
                ax.plot(k_vals, aic, color='#F59E0B', marker='s', linestyle='--',
                        markersize=cfg.get('eval_marker_size', 5) - 2,
                        linewidth=cfg.get('eval_line_width', 1.8) - 0.2, label='AIC',
                        picker=5)
            best_k = k_vals[int(np.argmin(bic))]
            ax.axvline(best_k, color=pal.get('text_muted', '#94A3B8'), linestyle='--',
                       linewidth=1.0)
            style_eval_ax(ax, cfg, xlabel='K',
                           title=f"BIC / AIC (GMM) ↓  ·  lowest → {best_k}")
            ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
            ax.yaxis.set_major_formatter(mticker.FuncFormatter(compact_number))
            leg = ax.legend(prop=eval_font(cfg, 'legend'), loc='best', framealpha=0.9,
                            facecolor=pal.get('plot_bg', '#FFFFFF'),
                            edgecolor=pal.get('border_str', '#CBD5E1'),
                            labelcolor=pal.get('text', '#1E293B'))
            if leg:
                leg.get_frame().set_linewidth(0.5)
