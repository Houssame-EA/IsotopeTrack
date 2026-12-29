"""The names of the clusters, their size and their order."""

from __future__ import annotations

import logging

from core.model import Isotope
from results.figures.base.names import Renderer, format_element_label
from results.figures.base.per_ml import format_per_ml, per_ml_active, per_ml_factor

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.names')


NAMED_FROM = 0.5
"""Share of the particles of a cluster that must have an element before the cluster is named after it."""

MOST_NAMED = 5
"""Most elements in the name of a cluster."""


def element_of(label) -> str:
    """The element of an isotope, or the label itself when it is not the name of one."""
    try:
        return Isotope.named(str(label)).element
    except ValueError:
        return str(label)


def usual_isotopes(shares, order=None):
    """The isotopes that a typical particle of a cluster has, one for each element.

    A few particles with a lot of an element must not name the whole cluster, so the amounts do not count: at least
    half of the particles must have the isotope (:data:`NAMED_FROM`). When no isotope is that common, the most common
    one is named.

    Args:
        shares (dict): Isotope -> share of the particles of the cluster that have it, 0 to 1.
        order: Isotopes in the order they are named; the most common first when it is not given.

    Returns:
        list[str]: Isotopes; empty when no particle has any.
    """
    found = sorted((label for label, share in shares.items() if share > 0), key=lambda label: -shares[label])
    if not found:
        return []
    usual = [label for label in found if shares[label] >= NAMED_FROM] or found[:1]
    if order is not None:
        place = {label: index for index, label in enumerate(order)}
        usual.sort(key=lambda label: place.get(label, len(place)))
    chosen = {}
    for label in usual:
        chosen.setdefault(element_of(label), label)
    return list(chosen.values())


def isotopes_in_name(description):
    """The isotopes that a described cluster is named after, the largest part of its signal first.

    Args:
        description (dict): One cluster, see :func:`results.cluster.fitter.describe_clusters`.
    """
    stats = description.get('element_stats') or {}
    parts = [label for label, _percent in description.get('composition') or []]
    if not stats:
        return parts[:1]
    return usual_isotopes({label: one.get('frequency', 0) for label, one in stats.items()}, parts)


def short_name(isotopes, joined=' + ', most=MOST_NAMED):
    """``Fe + Si + Al`` for isotopes, with an ellipsis when there are more than *most*."""
    symbols = [element_of(label) for label in isotopes]
    return joined.join(symbols[:most]) + (joined + '…' if len(symbols) > most else '')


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
    """Build a "Fe, O, Si (1,234)" style row label of a cluster.

    The elements are those that at least half of its particles have (see :func:`isotopes_in_name`). The list is cut
    so that a really mixed cluster does not give a label that breaks the axis.

    Args:
        threshold_pct: Smallest share of the signal, in percent, that is named.
        include_count: When False, returns the bare element signature with no
            trailing "(count)". The heatmap renderer appends the count itself,
            so the count-free form avoids a doubled "(245) (245)" label.
        label_mode: Element label style ('Symbol' | 'Mass + Symbol' |
            'Atomic Notation'). Applied to every element token so the row
            labels match the rest of the figures.
    

    Returns:
        str: Formatted label such as ``'Fe, O, Si (1,234)'``.
    """
    share = dict(cd.get('composition') or [])
    keep = [e for e in isotopes_in_name(cd) if share.get(e, 0) >= threshold_pct]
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

    The full text lists every element above ``display_min_pct``. The short one, used in legends, has the elements that
    at least half of the particles have (see :func:`isotopes_in_name`), at most ``display_max_isotopes``. A changed
    setting shows without clustering again.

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
            usual = [e for e in isotopes_in_name(cd) if (e in dict(sig))]
            if sig:
                usual = usual or [sig[0][0]]
                ctype_full = '  '.join(
                    f"{format_element_label(e, _lm, Renderer.MATHTEXT)} {p:.1f}%"
                    for e, p in sig
                )
                ctype_short = '+'.join(
                    format_element_label(e, _lm, Renderer.MATHTEXT)
                    for e in usual[:_max_iso]
                )
                if len(usual) > _max_iso:
                    ctype_short += f'+{len(usual) - _max_iso}…'
            else:
                ctype_full = 'No signal'
                ctype_short = 'No signal'
            cd['cluster_type'] = ctype_full
            cd['cluster_type_short'] = ctype_short
