"""The figures with the scores of each sample, and how stable the clusters are."""

from __future__ import annotations

import matplotlib.ticker as mticker
import numpy as np

from results.cluster.best_k import K_RULE_USUAL, rule_words
from results.cluster.evaluation_figure import (
    METRIC_SHORT,
    compact_number,
    draw_line_legend,
    eval_font,
    fit_k_axis,
    k_text,
    style_eval_ax,
)
from results.cluster.look import (
    ALGO_LINE_STYLES,
    current_plot_palette,
    empty_message,
    font_scale,
    mix,
    plot_theme,
    style_ax,
)
from results.cluster.metrics import DEFAULT_METRICS, METRIC_KEYS, METRIC_REGISTRY
from results.cluster.names import cluster_label_short
from results.cluster.options import DENSITY_BASED_ALGOS


def _draw_ps_card(ax, cfg, pal, used_k, sample_picks, k_rule):
    """Draw the per-sample card: the pooled K ② Cluster uses and what each sample alone suggests."""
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
    ax.text(0.07, 0.92, '② Cluster uses the pooled K', fontproperties=fp_label,
            color=muted, va='top', transform=ax.transAxes)
    ax.text(0.07, 0.80, f"K = {used_k}" if used_k is not None else 'K = —',
            fontproperties=big, color=accent, va='top', transform=ax.transAxes)
    ax.text(0.07, 0.62, 'all samples in one fit, so a cluster is the\nsame particle type in every sample',
            fontproperties=fp_small, color=muted, va='top', transform=ax.transAxes,
            linespacing=1.25)
    ax.text(0.07, 0.45, 'Each sample alone suggests', fontproperties=fp_small,
            color=text, va='top', transform=ax.transAxes)
    names = list(sample_picks)
    shown = names[:5]
    step = min(0.075, 0.27 / max(len(shown), 1))
    y = 0.37
    for name in shown:
        ks = list((sample_picks[name] or {}).values())
        bold = fp_small.copy()
        if used_k is not None and used_k in ks:
            bold.set_weight('bold')
        label = str(name) if len(str(name)) <= 22 else str(name)[:21] + '…'
        ax.text(0.07, y, label, fontproperties=fp_small, color=text, va='top',
                transform=ax.transAxes)
        ax.text(0.93, y, f"K = {k_text(ks)}" if ks else '—', fontproperties=bold,
                color=text, va='top', ha='right', transform=ax.transAxes)
        y -= step
    if len(names) > len(shown):
        ax.text(0.07, y, f"+ {len(names) - len(shown)} more in the table",
                fontproperties=fp_small, color=muted, va='top', transform=ax.transAxes)
    agree = sum(1 for n in names if used_k in (sample_picks[n] or {}).values())
    ax.text(0.07, 0.07, f"{agree} of {len(names)} samples include K = {used_k}"
            if used_k is not None else '', fontproperties=fp_small, color=muted,
            va='bottom', transform=ax.transAxes)


def _draw_ps_table(fig, spec, cfg, pal, metrics, pooled_picks, sample_picks, used_k,
                   k_rule):
    """Draw the K each metric picks, pooled and for each sample, as a clickable table."""
    from matplotlib.colors import ListedColormap
    rows = ['Pooled (used by ② Cluster)'] + [str(s) for s in sample_picks]
    sources = [pooled_picks or {}] + [sample_picks[s] or {} for s in sample_picks]
    ks = np.full((len(rows), len(metrics)), np.nan)
    for r, src in enumerate(sources):
        for c, m in enumerate(metrics):
            if src.get(m) is not None:
                ks[r, c] = src[m]
    match = np.where(np.isnan(ks), np.nan, (ks == used_k).astype(float))
    ax = fig.add_subplot(spec)
    accent = pal.get('accent', '#2563EB')
    text = pal.get('text', '#1E293B')
    soft = mix(pal.get('plot_bg', '#FFFFFF'), accent, 0.22)
    cmap = ListedColormap([pal.get('surface_alt', '#F1F5F9'), soft]).with_extremes(
        bad=pal.get('plot_bg', '#FFFFFF'))
    img = ax.imshow(np.ma.masked_invalid(match), aspect='auto', cmap=cmap, vmin=0, vmax=1,
                    interpolation='nearest', picker=True)
    img._eval_k_grid = ks
    fp = eval_font(cfg, 'legend', 0.95 if len(rows) <= 8 else 0.8)
    bold = fp.copy()
    bold.set_weight('bold')
    for r in range(len(rows)):
        for c in range(len(metrics)):
            if np.isfinite(ks[r, c]):
                on = match[r, c] == 1
                ax.text(c, r, f"{int(ks[r, c])}", ha='center', va='center',
                        fontproperties=bold if on else fp,
                        color=text)
    gap = pal.get('plot_bg', '#FFFFFF')
    for r in range(1, len(rows)):
        ax.axhline(r - 0.5, color=gap, lw=8 if r == 1 else 3)
    for c in range(1, len(metrics)):
        ax.axvline(c - 0.5, color=gap, lw=3)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels(rows, fontproperties=fp, color=text)
    ax.set_xticks(range(len(metrics)))
    ax.set_xticklabels([f"{METRIC_SHORT.get(m, m)}\n{rule_words(m, k_rule)}" for m in metrics],
                       fontproperties=fp, color=text)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(f"K each metric picks  ·  filled = the K in use ({used_k})",
                 fontproperties=eval_font(cfg, 'label', bold=True), color=text,
                 loc='left', pad=34)


def draw_evaluation_per_sample(fig, per_sample_eval, cfg,
                                per_sample_optk=None,
                                view_algo='All Algorithms',
                                selected_metric=None, used_k=None,
                                pooled_picks=None):
    """Draw the per-sample check of ① Evaluation.

    ② Cluster always fits every sample together with one K, so this view
    compares each sample on its own against that pooled K. The top row has a
    card with the pooled K and what each sample alone suggests, and a table of
    the K every metric picks, pooled and per sample, filled where it matches
    the K in use; clicking a cell sets K. Below, one column per sample and one
    row per metric show the raw curves, one line per algorithm, with a dashed
    line at that sample's own pick and a shaded band at the K in use. Cells
    scale their y-axis independently: the shape of each curve and where each
    sample's K lands matter, not values across samples.

    Args:
        fig (Figure): Target figure (cleared and redrawn).
        per_sample_eval (dict): ``{sample_name: eval_results_dict}``.
        cfg (dict): Config (fonts, metric set, line/marker sizing, ``k_rule``).
        per_sample_optk (dict|None): ``{sample_name: {metric_label: k}}``.
        view_algo (str): ``'All Algorithms'`` or a single algorithm name.
        selected_metric (str|None): The metric whose K is in use.
        used_k (int|None): The K ② Cluster will use.
        pooled_picks (dict|None): ``{metric: k}`` from the pooled evaluation.
    """
    fig.clear()
    per_sample_optk = per_sample_optk or {}
    pal = cfg.get('_theme') or current_plot_palette()
    k_rule = cfg.get('k_rule', K_RULE_USUAL)
    enabled_metrics = cfg.get('enabled_metrics', list(DEFAULT_METRICS))
    active = [(m, METRIC_KEYS[m][0], METRIC_KEYS[m][1])
              for m in enabled_metrics if m in METRIC_KEYS]
    samples = list(per_sample_eval.keys())
    if not active or not samples:
        empty_message(fig.add_subplot(111), cfg,
                       'No metrics selected' if not active else 'No per-sample data')
        return
    metrics = [m for m, _, _ in active]
    sample_picks = {s: {m: k for m, k in (per_sample_optk.get(s) or {}).items()
                        if m in metrics} for s in samples}
    fig.set_layout_engine('none')
    fig.subplots_adjust(left=0.07, right=0.985, top=0.94, bottom=0.1)
    n_rows = len(active)
    n_cols = len(samples)
    top_in = 2.5
    rest_in = max(fig.get_figheight() * 0.85 - top_in, 1.0)
    outer = fig.add_gridspec(2, 1, height_ratios=[top_in, rest_in], hspace=0.3)
    top = outer[0].subgridspec(1, 3, width_ratios=[1.0, 0.62, 2.45], wspace=0.0)
    _draw_ps_card(fig.add_subplot(top[0]), cfg, pal, used_k, sample_picks, k_rule)
    _draw_ps_table(fig, top[2], cfg, pal, metrics, pooled_picks, sample_picks, used_k,
                   k_rule)
    grid = outer[1].subgridspec(n_rows, n_cols, hspace=0.95 if n_rows > 1 else 0.5,
                                wspace=0.3)
    legend_handles = {}
    accent = pal.get('accent', '#2563EB')
    muted = pal.get('text_muted', '#64748B')
    for r, (metric_label, metric_name, metric_key) in enumerate(active):
        for c, sname in enumerate(samples):
            ax = fig.add_subplot(grid[r, c])
            ev = per_sample_eval.get(sname, {}) or {}
            algos = (list(ev.keys()) if view_algo == 'All Algorithms'
                     else ([view_algo] if view_algo in ev else []))
            drew_any = False
            found, tested = [], []
            for algo_name in algos:
                res = ev.get(algo_name, {})
                k_vals = res.get('k_values', [])
                scores = res.get(metric_key, [])
                if not k_vals or not scores or len(k_vals) != len(scores):
                    continue
                style = ALGO_LINE_STYLES.get(
                    algo_name, dict(color='#64748B', ls='-', marker='o'))
                line, = ax.plot(
                    k_vals, scores, color=style['color'], linestyle=style['ls'],
                    marker=style['marker'],
                    markersize=cfg.get('eval_marker_size', 4) - 1,
                    linewidth=cfg.get('eval_line_width', 1.6),
                    alpha=0.9, label=algo_name, picker=5)
                legend_handles.setdefault(algo_name, line)
                found += k_vals
                tested += [] if algo_name in DENSITY_BASED_ALGOS else k_vals
                drew_any = True
            if used_k is not None:
                ax.axvspan(used_k - 0.4, used_k + 0.4, color=accent, alpha=0.12, lw=0)
            opt_k = (per_sample_optk.get(sname, {}) or {}).get(metric_label)
            if opt_k is not None:
                same = opt_k == used_k
                ax.axvline(opt_k, color=accent if same else muted, linestyle='--',
                           linewidth=1.4 if same else 1.1, alpha=0.9)
            if not drew_any:
                ax.text(0.5, 0.5, 'not enough\nparticles', ha='center', va='center',
                        fontproperties=eval_font(cfg, 'legend'), color=muted,
                        transform=ax.transAxes)
            arrow = '↓' if METRIC_REGISTRY[metric_label]['direction'] == 'min' else '↑'
            title = (f"{METRIC_SHORT.get(metric_label, metric_label)} {arrow}"
                     + (f" → {opt_k}" if opt_k is not None else ''))
            style_eval_ax(ax, cfg, title=title,
                           xlabel='K' if r == n_rows - 1 else '')
            if r == 0:
                ax.annotate(str(sname), xy=(0.5, 1.0), xycoords='axes fraction',
                            xytext=(0, 22), textcoords='offset points', ha='center',
                            va='bottom', color=pal.get('text', '#1E293B'),
                            fontproperties=eval_font(cfg, 'label', 1.05, bold=True))
            fit_k_axis(ax, found, tested)
            ax.yaxis.set_major_formatter(mticker.FuncFormatter(compact_number))
    if legend_handles:
        draw_line_legend(fig, cfg, pal, legend_handles)


def draw_stability(fig, stab, cfg):
    """Draw bootstrap stability results: cluster Jaccard bars + particle histogram.

    Left panel: one horizontal bar per reference cluster showing its mean
    bootstrap Jaccard coefficient, colour-coded with the thresholds of Hennig
    (2007): >= 0.85 highly stable, 0.6-0.85 usable, < 0.6 unreliable
    (< 0.5 "dissolved"). Right panel: histogram of per-particle stability —
    the fraction of resamples in which each particle was reassigned to its
    original cluster.

    References:
        C. Hennig, "Cluster-wise assessment of cluster stability,"
        *Comput. Stat. Data Anal.* 52(1), 2007, 258-271,
        doi:10.1016/j.csda.2006.11.025.

    Args:
        fig (Figure): Target matplotlib figure; cleared on entry.
        stab (dict): Payload with ``cluster_jaccard`` (``{cid: mean_j}``),
            ``particle_stability`` (np.ndarray), ``algo`` and ``n_boot``.
        cfg (dict): Node configuration for fonts and theming.
    """
    fig.clear()
    theme = plot_theme(cfg)
    fig.patch.set_facecolor(theme['face'])

    cj = stab.get('cluster_jaccard') or {}
    ps = np.asarray(stab.get('particle_stability', []))
    if not cj or ps.size == 0:
        ax = fig.add_subplot(111)
        empty_message(ax, cfg, "No stability results.")
        return

    algo = stab.get('algo', '')
    n_boot = stab.get('n_boot', 0)
    lbl_fp, lbl_col = font_scale(cfg, 'label')
    tick_fp, _ = font_scale(cfg, 'tick')

    ax1 = fig.add_subplot(121)
    cids = sorted(cj)
    vals = [cj[c] for c in cids]

    def _bar_color(j):
        """Return the traffic-light colour for one Jaccard value."""
        if j >= 0.85:
            return '#16A34A'
        if j >= 0.6:
            return '#F59E0B'
        return '#DC2626'

    ypos = np.arange(len(cids))
    ax1.barh(ypos, vals, color=[_bar_color(v) for v in vals],
             edgecolor=theme['border'], height=0.6)
    for y, v in zip(ypos, vals):
        ax1.text(min(v + 0.02, 0.98), y, f'{v:.2f}', va='center',
                 fontproperties=tick_fp, color=lbl_col)
    ax1.axvline(0.85, color='#16A34A', linestyle='--', linewidth=1.2,
                alpha=0.7, label='stable ≥ 0.85')
    ax1.axvline(0.5, color='#DC2626', linestyle='--', linewidth=1.2,
                alpha=0.7, label='dissolved < 0.5')
    ax1.set_yticks(ypos)
    ax1.set_yticklabels([cluster_label_short(c) for c in cids],
                        fontproperties=tick_fp, color=lbl_col)
    ax1.set_xlim(0, 1.05)
    ax1.invert_yaxis()
    style_ax(ax1, cfg, xlabel='Mean bootstrap Jaccard',
              title=f'Cluster stability — {algo} (B={n_boot})')
    leg = ax1.legend(prop=font_scale(cfg, 'legend')[0], loc='lower right',
                     framealpha=0.9, edgecolor=theme['border'], facecolor=theme['face'], labelcolor=lbl_col)
    if leg:
        leg.get_frame().set_linewidth(0.5)

    ax2 = fig.add_subplot(122)
    ax2.hist(ps, bins=20, range=(0, 1), color='#2563EB',
             edgecolor=theme['border'], alpha=0.85)
    ax2.axvline(float(np.mean(ps)), color='#DC2626', linestyle='--',
                linewidth=1.5, label=f'mean = {np.mean(ps):.2f}')
    style_ax(ax2, cfg, xlabel='Per-particle stability',
              ylabel='Particles',
              title='Assignment stability across resamples')
    leg2 = ax2.legend(prop=font_scale(cfg, 'legend')[0], loc='upper left',
                      framealpha=0.9, edgecolor=theme['border'], facecolor=theme['face'], labelcolor=lbl_col)
    if leg2:
        leg2.get_frame().set_linewidth(0.5)

    fig.tight_layout(pad=1.5)
