"""The names of the clusters, their size and their order."""

from __future__ import annotations

import logging

from results.figures.base.names import Renderer, format_element_label
from results.figures.base.per_ml import format_per_ml, per_ml_active, per_ml_factor

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.names')


def cluster_label_short(cid):
    """Return a user-facing display tag for a cluster ID.

    sklearn returns 0-indexed labels; displayed labels are shifted by +1 so
    the first cluster reads C1. Noise (label -1) renders as 'Noise'. Internal
    dict keys and label arrays stay 0-based — this only affects what the user sees. Noise
    (label -1, from the density-based algorithms) renders as 'Noise'.

    Args:
        cid (int | str): Internal cluster identifier.
    Returns:
        str: Display label such as 'C1', 'C2', or 'Noise'.
    """
    try:
        c = int(cid)
    except (TypeError, ValueError):
        _itk_log.exception("Handled exception in cluster_label_short")
        return f'C{cid}'
    return 'Noise' if c < 0 else f'C{c + 1}'


def cluster_per_ml_value(cd, input_data):
    """Convert a cluster's particle count to particles per mL.

    Uses the per-sample breakdown when available (multi-sample input) so each
    sample's particles are scaled by its own transport factor, mirroring the
    heatmap convention. Falls back to ``particle_count`` times the single
    sample factor otherwise.

    Args:
        cd (dict): Cluster characterisation dict (holds ``particle_count`` and
            optionally ``sample_breakdown``).
        input_data (dict | None): Node input payload carrying concentration
            metadata.

    Returns:
        float: Concentration in particles per mL for this cluster.
    """
    meta = (input_data or {}).get('concentration_meta', {})
    breakdown = cd.get('sample_breakdown') or {}
    if isinstance(meta, dict) and len(breakdown) > 1:
        total = 0.0
        for sname, info in breakdown.items():
            total += int(info.get('count', 0)) * per_ml_factor(input_data, str(sname))
        return total
    single_key = None
    if isinstance(meta, dict) and len(meta) == 1:
        single_key = next(iter(meta))
    elif isinstance(meta, dict) and len(breakdown) == 1:
        single_key = next(iter(breakdown))
    return int(cd.get('particle_count', 0)) * per_ml_factor(input_data, single_key)


def _cluster_size_str(cd, cfg, input_data, renderer=Renderer.MATHTEXT):
    """Return the size annotation for a cluster honouring the y-axis unit.

    When the per-mL unit is active a transport-scaled concentration string is
    returned; otherwise the plain comma-grouped particle count is returned.

    Args:
        cd (dict): Cluster characterisation dict.
        cfg (dict): Plot configuration.
        input_data (dict | None): Node input payload.
        renderer (Renderer): Renderer for the per-mL formatter.

    Returns:
        str: Formatted size string (no surrounding parentheses).
    """
    if per_ml_active(cfg, input_data):
        return format_per_ml(cluster_per_ml_value(cd, input_data), renderer, cfg)
    return f"{int(cd.get('particle_count', 0)):,}"


def build_cluster_label(cd, threshold_pct=0.1, max_elems=5, include_count=True,
                         label_mode='Symbol', cfg=None, input_data=None):
    """Build a "Fe, O, Si (1,234)" style row label from a cluster's
    characterisation dict, honouring the user's threshold + cap settings.

    Uses ``composition`` (already sorted descending) if present, else
    falls back to ``dominant_elements``. Caps the element list so a really
    mixed cluster doesn't produce a 12-element label that breaks the axis.

    Args:
        include_count: When False, returns the bare element signature with no
            trailing "(count)". The heatmap renderer appends the count itself,
            so the count-free form avoids a doubled "(245) (245)" label.
        label_mode: Element label style ('Symbol' | 'Mass + Symbol' |
            'Atomic Notation'). Applied to every element token so the row
            labels match the rest of the figures.
    

    Returns:
        str: Formatted label such as ``'Fe, O, Si (1,234)'``.
    """
    sig = cd.get('composition') or []
    keep = [e for e, p in sig if p >= threshold_pct]
    if not keep:
        dom = cd.get('dominant_elements') or []
        keep = [e for e, _ in dom[:1]] or ['?']
    ellipsis = len(keep) > max_elems
    if ellipsis:
        keep = keep[:max_elems]
    disp = [format_element_label(e, label_mode, Renderer.MATHTEXT) for e in keep]
    if ellipsis:
        disp.append('…')
    sig_str = ', '.join(disp)
    if not include_count:
        return sig_str
    if cfg is not None and per_ml_active(cfg, input_data):
        return f"{sig_str} ({_cluster_size_str(cd, cfg, input_data)})"
    n = cd.get('particle_count', 0)
    return f"{sig_str} ({n:,})"


def cluster_primary(cd):
    """Return the primary dominant element of a cluster.

    Args:
        cd (dict): Cluster characterisation dict.

    Returns:
        str: Element symbol of the most dominant element, or '?' when none
            is available.
    """
    dom = cd.get('dominant_elements') or []
    if dom:
        return dom[0][0]
    sig = cd.get('composition') or []
    if sig:
        return sig[0][0]
    return '?'


def order_clusters(char_for_algo, group_by_dominant=True):
    """Return cluster IDs in display order.

    With ``group_by_dominant=True`` (default), clusters sharing the same
    primary dominant element are placed adjacent (Fe-block, then Ti-block,
    etc.); within a group, sorted by particle count descending. Returns
    a list of ``(cid, primary_elem)`` tuples so the caller can insert
    small visual gaps between groups.
    

    Args:
        char_for_algo (dict): ``{cluster_id: characterisation_dict}`` for one
            algorithm.
        group_by_dominant (bool): Whether to group by primary element.

    Returns:
        list[tuple[int, str]]: Ordered ``(cluster_id, primary_element)`` pairs.
    """
    items = list(char_for_algo.items())
    if not group_by_dominant:
        items.sort(key=lambda kv: kv[1].get('particle_count', 0), reverse=True)
        return [(cid, cluster_primary(cd)) for cid, cd in items]

    buckets = {}
    for cid, cd in items:
        buckets.setdefault(cluster_primary(cd), []).append((cid, cd))
    bucket_totals = {
        elem: sum(cd.get('particle_count', 0) for _, cd in lst)
        for elem, lst in buckets.items()
    }
    out = []
    for elem in sorted(buckets, key=lambda e: bucket_totals[e], reverse=True):
        lst = sorted(buckets[elem],
                     key=lambda kv: kv[1].get('particle_count', 0),
                     reverse=True)
        for cid, cd in lst:
            out.append((cid, elem))
    return out


def write_cluster_names(characterisation, cfg):
    """Write the names shown for the clusters from what they are made of.

    ``display_min_pct`` and ``display_max_isotopes`` of the settings say which
    elements are named, so a changed setting shows without clustering again.

    Args:
        characterisation (dict): ``{algorithm: {cluster id: description}}``;
            ``cluster_type`` and ``cluster_type_short`` are filled in.
        cfg (dict): Settings of the node.
    """
    _min_pct = cfg.get('display_min_pct', 1.0)
    _max_iso = int(cfg.get('display_max_isotopes', 4))
    _lm = cfg.get('label_mode', cfg.get('overview_label_mode', 'Symbol'))
    for algo in characterisation:
        for cd in characterisation[algo].values():
            full_sig = cd.get('composition', [])
            sig = [(e, p) for e, p in full_sig if p >= _min_pct]
            if sig:
                ctype_full = '  '.join(
                    f"{format_element_label(e, _lm, Renderer.MATHTEXT)} {p:.1f}%"
                    for e, p in sig
                )
                ctype_short = '+'.join(
                    format_element_label(e, _lm, Renderer.MATHTEXT)
                    for e, _ in sig[:_max_iso]
                )
                if len(sig) > _max_iso:
                    ctype_short += f'+{len(sig) - _max_iso}…'
            else:
                ctype_full = 'No signal'
                ctype_short = 'No signal'
            cd['cluster_type'] = ctype_full
            cd['cluster_type_short'] = ctype_short
