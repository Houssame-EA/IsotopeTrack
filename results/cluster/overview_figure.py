"""The figure with what each cluster is made of."""

from __future__ import annotations

from results.cluster.look import (
    bar_edge,
    font_scale,
    muted_color,
    plot_theme,
)
from results.cluster.names import (
    build_cluster_label,
    cluster_per_ml_value,
    cluster_primary,
    order_clusters,
)
from results.figures.base.names import Renderer, format_element_label
from results.figures.base.palette import get_sample_color, isotope_colors
from results.figures.base.per_ml import format_per_ml, per_ml_active
from results.utils_sort import sort_elements_by_mass


def cluster_means(description):
    """The mean of each element over all particles of a cluster, also over those without the element.

    ``element_stats`` has the mean of the particles that hold the element. Taken as the composition of the
    cluster, it would make an element that only one particle holds as large as one that all of them hold.

    Args:
        description (dict): What :func:`results.cluster.fitter.describe` found for the cluster.

    Returns:
        dict[str, float]: Element -> mean, for the elements that were found.
    """
    found = {}
    for element, stats in (description.get('element_stats') or {}).items():
        mean = float(stats.get('mean') or 0.0) * float(stats.get('frequency') or 0.0)
        if mean > 0:
            found[element] = mean
    return found


def build_sample_data_from_characterisation(char_for_algo, elements,
                                             threshold_pct=0.1,
                                             max_elems=5,
                                             group_by_dominant=True,
                                             label_mode='Symbol',
                                             input_data=None):
    """Synthesise a ``sample_data`` dict from per-cluster characterisation data.

    Each cluster becomes one row in the heatmap. The row's ``total_values``
    carries the per-element mean wrapped in a single-element list so that
    ``draw_heatmap``'s internal mean of the values collapses
    back to the original mean.

    Args:
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        elements (list[str]): Full element list used as heatmap columns.
        threshold_pct (float): Minimum percentage threshold for row labels.
        max_elems (int): Maximum elements shown per row label.
        group_by_dominant (bool): Whether to group rows by primary element.
        label_mode (str): Element label style for row label tokens.

    Returns:
        dict: Mapping of row label strings to dicts with keys ``count``,
            ``particle_count``, and ``total_values``.
    """
    ordered = order_clusters(char_for_algo, group_by_dominant=group_by_dominant)
    out = {}
    for cid, _primary in ordered:
        cd = char_for_algo[cid]

        label = build_cluster_label(cd, threshold_pct, max_elems,
                                     include_count=False,
                                     label_mode=label_mode)

        if label in out:
            label = f"{label} #{cid}"
        means = cluster_means(cd)
        total_values = {el: [means[el]] for el in elements if el in means}
        out[label] = {
            'count': cd.get('particle_count', 0),
            'particle_count': cd.get('particle_count', 0),
            'pml': cluster_per_ml_value(cd, input_data),
            'total_values': total_values,
        }
    return out


def draw_composition_strips(ax, char_for_algo, elements, cfg,
                              algo_name='', input_data=None):
    """Draw one horizontal stacked bar per cluster showing mass composition.

    Each bar is normalised to 100% so segment widths read as composition
    proportions. Rows are grouped by primary dominant element with a small
    visual gap between groups when ``overview_group_by_dominant`` is enabled.

    Args:
        ax (matplotlib.axes.Axes): Target axes.
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        elements (list[str]): Element list; used for colour assignment.
        cfg (dict): Configuration dictionary.
        algo_name (str): Algorithm name appended to the axes title.
    """
    threshold = cfg.get('display_min_pct', 1.0)
    max_elems = int(cfg.get('display_max_isotopes', 4))
    group = cfg.get('overview_group_by_dominant', True)
    fp_title, col = font_scale(cfg, 'title')
    fp_lbl, _ = font_scale(cfg, 'label')
    fp_tick, _ = font_scale(cfg, 'tick')
    fp_legend, _ = font_scale(cfg, 'legend')
    fp_cell, _ = font_scale(cfg, 'cell')

    lm = cfg.get('label_mode', cfg.get('overview_label_mode', 'Symbol'))

    ordered = order_clusters(char_for_algo, group_by_dominant=group)
    if not ordered:
        ax.text(0.5, 0.5, 'No clusters to display',
                ha='center', va='center', transform=ax.transAxes,
                fontproperties=fp_lbl, color=muted_color(cfg))
        return

    sorted_elements = sort_elements_by_mass(list(elements))
    colors = isotope_colors(sorted_elements, input_data, cfg)

    y_pos = []
    labels = []
    primaries = []
    prev = None
    cursor = 0.0
    for cid, primary in ordered:
        if prev is not None and primary != prev and group:
            cursor += 0.5
        cd = char_for_algo[cid]
        y_pos.append(cursor)
        labels.append(build_cluster_label(
            cd, threshold, max_elems,
            label_mode=cfg.get('label_mode',
                               cfg.get('overview_label_mode', 'Symbol')),
            cfg=cfg, input_data=input_data))
        primaries.append(primary)
        cursor += 1.0
        prev = primary

    rendered_elements = set()
    for (cid, _), y in zip(ordered, y_pos):
        cd = char_for_algo[cid]

        means = cluster_means(cd)
        whole = sum(means.values())
        pcts = {e: v / whole * 100.0 for e, v in means.items()} if whole else cd.get('element_pcts') or {}

        ordered_pcts = [(e, pcts.get(e, 0.0)) for e in sorted_elements
                        if pcts.get(e, 0.0) > 0]
    
        kept = [(e, p) for e, p in ordered_pcts if p >= threshold]
        if not kept and ordered_pcts:
            kept = ordered_pcts[:1]
        total = sum(p for _, p in kept) or 1.0
        kept = [(e, p / total * 100.0) for e, p in kept]

        left = 0.0
        for elem, pct in kept:
            ax.barh(y, pct, left=left, height=0.78, color=colors[elem],
                    edgecolor=bar_edge(cfg), linewidth=1.2)
            rendered_elements.add(elem)

            if pct >= 8:
                name = format_element_label(elem, lm, Renderer.MATHTEXT)
                t = ax.text(left + pct / 2, y,
                            f'{name}  {pct:.0f}%' if pct >= 16 else name,
                            ha='center', va='center',
                            color='white', fontproperties=fp_cell)
                t.set_fontweight('bold')
            left += pct

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, color=col)
    for lab in ax.get_yticklabels():
        lab.set_fontproperties(fp_tick)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(['0%', '25%', '50%', '75%', '100%'], color=col)
    for lab in ax.get_xticklabels():
        lab.set_fontproperties(fp_tick)
    ax.get_xticklabels()[-1].set_ha('right')
    dt_label = cfg.get('data_type_display', 'Counts')
    ax.set_xlabel(f'Composition (% of cluster {dt_label.lower()})',
                  fontproperties=fp_lbl, color=col)
    for spine in ('top', 'right', 'left'):
        ax.spines[spine].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=plot_theme(cfg)['grid'])
    ax.set_axisbelow(True)
    ax.tick_params(colors=col)

    legend_elems = [e for e in sorted_elements if e in rendered_elements]
    if legend_elems:
        from matplotlib.patches import Patch
        handles = [Patch(facecolor=colors[e],
                         edgecolor=bar_edge(cfg),
                         label=format_element_label(e, lm,
                                                    Renderer.MATHTEXT))
                   for e in legend_elems]
        ax.legend(handles=handles,
                  loc='lower center',
                  bbox_to_anchor=(0.5, 1.0),
                  ncol=min(len(handles), 12),
                  frameon=False,
                  prop=fp_legend,
                  labelcolor=col,
                  handlelength=1.0,
                  handletextpad=0.5,
                  columnspacing=1.2,
                  borderaxespad=0.3)


def draw_sample_share_strip(ax, char_for_algo, sample_names, cfg,
                              group_by_dominant=True):
    """Draw a per-cluster sample-fraction strip for multi-sample input.

    Each horizontal bar represents one cluster; segments are coloured by
    source sample and widths represent the fraction of particles from each
    sample. Rows are aligned with ``draw_composition_strips``.

    Args:
        ax (matplotlib.axes.Axes): Target axes (right panel).
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        sample_names (list[str]): Ordered list of sample identifiers.
        cfg (dict): Configuration dictionary.
        group_by_dominant (bool): Whether to apply the same group gaps as
            the left strip panel.
    """
    fp_tick, col = font_scale(cfg, 'tick')
    fp_legend, _ = font_scale(cfg, 'legend')
    ordered = order_clusters(char_for_algo,
                              group_by_dominant=group_by_dominant)


    sample_colors = {sn: get_sample_color(sn, i, cfg) for i, sn in enumerate(sample_names)}

    y_pos = []
    prev = None
    cursor = 0.0
    for cid, primary in ordered:
        if prev is not None and primary != prev and group_by_dominant:
            cursor += 0.5
        y_pos.append(cursor)
        cursor += 1.0
        prev = primary

    for (cid, _), y in zip(ordered, y_pos):
        cd = char_for_algo[cid]
        breakdown = cd.get('sample_breakdown') or {}
        total = sum(d.get('count', 0) for d in breakdown.values()) or 1
        left = 0.0
        for sn in sample_names:
            d = breakdown.get(sn) or breakdown.get(str(sn)) or {}
            frac = d.get('count', 0) / total * 100.0
            if frac <= 0:
                continue
            ax.barh(y, frac, left=left, height=0.78,
                    color=sample_colors[sn], edgecolor=bar_edge(cfg),
                    linewidth=1.2)
            left += frac

    ax.set_yticks([])
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 50, 100])
    ax.set_xticklabels(['0%', '50%', '100%'], color=col)
    for lab in ax.get_xticklabels():
        lab.set_fontproperties(fp_tick)
    ax.get_xticklabels()[0].set_ha('left')
    ax.get_xticklabels()[-1].set_ha('right')
    ax.set_xlabel('Samples (% of particles)', fontproperties=font_scale(cfg, 'label')[0], color=col)
    ax.tick_params(colors=col)
    ax.invert_yaxis()
    for spine in ('top', 'right', 'left'):
        ax.spines[spine].set_visible(False)
    ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=plot_theme(cfg)['grid'])
    ax.set_axisbelow(True)

    from matplotlib.patches import Patch
    handles = [Patch(facecolor=sample_colors[sn], edgecolor=bar_edge(cfg), label=sn)
               for sn in sample_names]
    ax.legend(handles=handles, loc='lower center', bbox_to_anchor=(0.5, 1.0),
              ncol=min(len(handles), 3), frameon=False,
              prop=fp_legend, labelcolor=col, handlelength=1.0,
              handletextpad=0.5, columnspacing=1.2, borderaxespad=0.3)


def draw_detection_panel(ax, char_for_algo, selected_elements, cfg,
                           group_by_dominant=True, input_data=None):
    """Draw per-cluster real detection counts for selected elements.

    For each cluster, shows ``particle_count × frequency[elem]`` — the
    number of particles where ``elem`` was actually detected. Falls back
    to a plain cluster-size bar when no elements are selected.

    Args:
        ax (matplotlib.axes.Axes): Target axes (right panel).
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        selected_elements (list[str]): Elements to validate; empty list
            triggers the cluster-size fallback.
        cfg (dict): Configuration dictionary.
        group_by_dominant (bool): Whether to apply group gaps matching
            the left strip panel.
    """
    fp_title, col = font_scale(cfg, 'title')
    fp_lbl, _ = font_scale(cfg, 'label')
    fp_annot, _ = font_scale(cfg, 'annot')
    metric = cfg.get('overview_panel_metric', 'Detections')
    ordered = order_clusters(char_for_algo,
                              group_by_dominant=group_by_dominant)
    sel = list(selected_elements or [])

    y_pos = []
    prev = None
    cursor = 0.0
    for cid, primary in ordered:
        if prev is not None and primary != prev and group_by_dominant:
            cursor += 0.5
        y_pos.append(cursor)
        cursor += 1.0
        prev = primary

    per_ml = per_ml_active(cfg, input_data)
    if not sel:
        sizes = [(cluster_per_ml_value(char_for_algo[cid], input_data)
                  if per_ml else char_for_algo[cid].get('particle_count', 0))
                 for cid, _ in ordered]
        colors = isotope_colors({cluster_primary(char_for_algo[cid]) for cid, _ in ordered} - {'?'},
                                input_data, cfg)
        for (cid, _), y, sz in zip(ordered, y_pos, sizes):
            primary = cluster_primary(char_for_algo[cid])
            ax.barh(y, sz, left=0, height=0.78, color=colors.get(primary, '#94A3B8'),
                    edgecolor=bar_edge(cfg), linewidth=0.6)
            txt = (format_per_ml(sz, Renderer.MATHTEXT, cfg) if per_ml
                   else f'{sz:,}')
            ax.text(sz, y, f' {txt}', va='center', ha='left',
                    fontproperties=fp_annot, color=col)
        ax.set_yticks([])
        ax.set_xlabel('Particles/mL' if per_ml else 'Particle count',
                      fontproperties=fp_lbl, color=col)
        ax.set_title('Cluster sizes', fontproperties=fp_title, color=col, pad=10)
        ax.tick_params(colors=col)
        if sizes:
            ax.set_xlim(0, max(sizes) * 1.18)
        ax.invert_yaxis()
        for spine in ('top', 'right', 'left'):
            ax.spines[spine].set_visible(False)
        ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=plot_theme(cfg)['grid'])
        ax.set_axisbelow(True)
        return

    sorted_elements = sort_elements_by_mass(sel)
    colors = isotope_colors(sorted_elements, input_data, cfg)
    n_sel = len(sorted_elements)
    bar_h = 0.78 / max(n_sel, 1)

    is_pct = metric == 'Detections %'
    is_mean = metric == 'Mean'

    max_val = 0.0
    for (cid, _), y in zip(ordered, y_pos):
        cd = char_for_algo[cid]
        n = cd.get('particle_count', 0)
        n_scaled = cluster_per_ml_value(cd, input_data) if per_ml else n
        estats = cd.get('element_stats', {})
        for i, elem in enumerate(sorted_elements):
            es = estats.get(elem, {})
            freq = es.get('frequency', 0.0)
            mean = es.get('mean', 0.0)
            if is_pct:
                value = freq * 100.0
            elif is_mean:
                value = mean
            else:
                value = freq * n_scaled
            max_val = max(max_val, value)
            yi = y - 0.39 + (i + 0.5) * bar_h
            ax.barh(yi, value, left=0, height=bar_h * 0.92, color=colors[elem],
                    edgecolor=bar_edge(cfg), linewidth=0.4)

            if value > 0:
                sym = format_element_label(
                    elem,
                    cfg.get('label_mode',
                            cfg.get('overview_label_mode', 'Symbol')),
                    Renderer.MATHTEXT)
                if is_pct:
                    vtxt = f'{value:.1f}%'
                elif is_mean:
                    vtxt = f'{value:.2f}'
                elif per_ml:
                    vtxt = format_per_ml(value, Renderer.MATHTEXT, cfg)
                else:
                    vtxt = f'{int(round(value)):,}'
                ax.text(value, yi, f'  {sym} ({vtxt})', va='center', ha='left',
                        fontproperties=fp_annot, color=col)

    ax.set_yticks([])
    if is_pct:
        ax.set_xlabel('Detection frequency (%)',
                      fontproperties=fp_lbl, color=col)
        ax.set_xlim(0, 125)
    elif is_mean:
        ax.set_xlabel('Mean per particle',
                      fontproperties=fp_lbl, color=col)
        if max_val > 0:
            ax.set_xlim(0, max_val * 1.30)
    else:
        ax.set_xlabel('Detected particles/mL' if per_ml else 'Detected particles',
                      fontproperties=fp_lbl, color=col)
        if max_val > 0:
            ax.set_xlim(0, max_val * 1.30)
    ax.set_title('Real detections', fontproperties=fp_title, color=col, pad=10)
    ax.tick_params(colors=col)
    ax.invert_yaxis()
    for spine in ('top', 'right', 'left'):
        ax.spines[spine].set_visible(False)
    ax.grid(axis='x', alpha=0.25, linewidth=0.5, color=plot_theme(cfg)['grid'])
    ax.set_axisbelow(True)
