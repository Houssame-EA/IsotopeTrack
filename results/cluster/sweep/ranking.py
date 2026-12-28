"""Which clusterings of a sweep are the best, and which scores can be trusted."""

from __future__ import annotations

import logging

import numpy as np

from results.cluster.metrics import METRIC_REGISTRY
from results.cluster.prep import dr_params_str
from results.cluster.sweep.known_samples import (
    EXTERNAL_METRICS,
    PRIMARY_EXTERNAL_METRIC,
)

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.sweep.ranking')


def best_dr_suffix(row):
    """Return ``" [perplexity=50, ...]"`` for a result row, or an empty string.

    Kept separate from :func:`dr_params_str` because the summary line reads
    better without brackets when a pipeline used no reduction at all.

    Args:
        row (dict): A leaderboard result row.

    Returns:
        str: The bracketed parameter string, or ``''``.
    """
    txt = row.get('dr_params_str') or dr_params_str(row.get('dim_reduction'),
                                                     row.get('dr_params'))
    return f" [{txt}]" if txt else ''


def rank_results(results, metric=PRIMARY_EXTERNAL_METRIC):
    """Return results sorted best-first by ``metric`` (NaNs last).

    Args:
        results (list[dict]): Result rows from :func:`run_sweep`.
        metric (str): Metric name to rank by.

    Returns:
        list[dict]: A new list sorted best-first.
    """
    spec = EXTERNAL_METRICS.get(metric) or METRIC_REGISTRY.get(metric)
    reverse = (spec.get('direction', 'max') == 'max') if spec else True

    def key(r):
        """Sort key placing NaNs last and ordering by the metric direction."""
        v = r.get(metric, float('nan'))
        if v != v:
            return (1, 0.0)
        return (0, -v if reverse else v)

    return sorted(results, key=key)


def _spearman(a, b):
    """Return the tie-corrected Spearman rank correlation of two sequences.

    Spearman's rho is Pearson's correlation computed on the ranks of the two
    inputs, measuring monotone (not merely linear) association. Across a
    clustering sweep many configurations collapse to identical or near-identical
    label assignments and therefore identical metric values, so ties are common;
    the midrank (average-rank) treatment of ties is used so that tied values do
    not bias the coefficient, as in the standard formulation. Non-finite pairs
    are dropped pairwise before ranking, and fewer than three valid pairs yields
    ``nan`` because the coefficient is then ill-determined.

    References:
        C. Spearman, "The proof and measurement of association between two
        things," *Am. J. Psychol.* 15(1), 1904, 72-101, doi:10.2307/1412159.
        M. G. Kendall, *Rank Correlation Methods*, 4th ed., Griffin, 1970
        (midrank tie correction).

    Args:
        a (Sequence[float]): First sequence of values.
        b (Sequence[float]): Second sequence of values, aligned to ``a``.

    Returns:
        float: Spearman rank correlation in ``[-1, 1]``, or ``nan`` when fewer
            than three finite pairs remain or either ranked vector is constant.
    """
    from scipy.stats import spearmanr

    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3:
        return float('nan')
    rho, _ = spearmanr(a[ok], b[ok])
    return float(rho) if rho == rho else float('nan')


def borda_count_rank(results, metrics, registry=None):
    """Rank results by Borda count across *metrics* (internal or external).

    Each metric independently ranks all N configurations best-first
    (direction from *registry*). Rank 1 earns N-1 points, rank N earns 0.
    NaN values tie for last place and earn 0 points.  Tied finite values
    receive averaged points.  Scores are summed; higher total = stronger
    consensus winner.

    Args:
        results (list[dict]): Result rows from :func:`run_sweep`.
        metrics (list[str]): Metric names to aggregate.
        registry (dict or None): Lookup for ``'direction'`` key.
            Defaults to merging METRIC_REGISTRY and EXTERNAL_METRICS.

    Returns:
        list[dict]: Copies of rows, each with ``'borda_score'`` added,
                    sorted best-first (highest score first).
    """
    if registry is None:
        registry = {**METRIC_REGISTRY, **EXTERNAL_METRICS}
    n = len(results)
    if n == 0 or not metrics:
        return [dict(r) for r in results]

    scores = np.zeros(n, dtype=float)

    for metric in metrics:
        direction = registry.get(metric, {}).get('direction', 'max')
        vals = np.array(
            [r.get(metric, float('nan')) for r in results], dtype=float)
        finite_idx = np.where(np.isfinite(vals))[0]
        n_fin = len(finite_idx)
        if n_fin == 0:
            continue

        fin_vals = vals[finite_idx]
        order = (np.argsort(-fin_vals, kind='stable')
                 if direction == 'max'
                 else np.argsort(fin_vals, kind='stable'))
        ranked_vals = fin_vals[order]

        pts = np.zeros(n_fin, dtype=float)
        i = 0
        while i < n_fin:
            j = i + 1
            while j < n_fin and ranked_vals[j] == ranked_vals[i]:
                j += 1
            avg = float(np.mean([n_fin - 1 - p for p in range(i, j)]))
            pts[i:j] = avg
            i = j

        for rank_pos, fin_pos in enumerate(order):
            scores[finite_idx[fin_pos]] += pts[rank_pos]

    out = [dict(r) for r in results]
    for i, row in enumerate(out):
        row['borda_score'] = float(scores[i])
    out.sort(key=lambda r: -r['borda_score'])
    return out


def analyze_metric_trust(results, internal_metrics,
                         reference=PRIMARY_EXTERNAL_METRIC):
    """Report how well each internal index tracks the ground-truth reference.

    For each internal metric this returns the external reference score of the
    configuration that metric ranks best, and the Spearman correlation between
    that metric and the reference across the whole grid.

    Args:
        results (list[dict]): Result rows from :func:`run_sweep`.
        internal_metrics (list[str]): Internal index names present in results.
        reference (str): External metric to validate against.

    Returns:
        list[dict]: One entry per internal metric, most trustworthy first.
    """
    out = []
    ref_vals = [r.get(reference, float('nan')) for r in results]
    for m in internal_metrics:
        spec = METRIC_REGISTRY.get(m, {})
        direction = spec.get('direction', 'max')
        vals = [r.get(m, float('nan')) for r in results]
        finite = [(i, v) for i, v in enumerate(vals) if v == v]
        if not finite:
            out.append({'metric': m, 'top_pick_ref': float('nan'),
                        'spearman': float('nan'), 'top_config': None})
            continue
        best_i = (max(finite, key=lambda iv: iv[1]) if direction == 'max'
                  else min(finite, key=lambda iv: iv[1]))[0]
        out.append({
            'metric': m,
            'top_pick_ref': ref_vals[best_i],
            'spearman': _spearman(vals, ref_vals),
            'top_config': results[best_i],
        })
    out.sort(key=lambda d: (d['top_pick_ref'] != d['top_pick_ref'],
                            -(d['top_pick_ref'] if d['top_pick_ref'] == d['top_pick_ref'] else 0)))
    return out


def summarize_sweep_failures(failures, total=None):
    """Summarise where a sweep produced no usable partition, per algorithm.

    :func:`run_sweep` wraps every fit in a broad guard and silently skips any
    configuration that raised, returned no labels, or produced a cluster count
    outside the accepted range. That robustness is desirable during a large grid
    search, but it hides a failure mode that matters for interpretation: if every
    Spectral-on-raw-counts fit died (a likely outcome, since an RBF affinity is
    ill-conditioned on data spanning many orders of magnitude), the algorithm
    looks like it merely "never won" rather than "could not run." This helper
    rolls the per-configuration failure tally into a per-algorithm report so such
    silent wipe-outs are visible and can be reported in the methods.

    Args:
        failures (list[dict]): Failure records from :func:`run_sweep`, each with
            keys ``'algorithm'``, ``'data_type'``, ``'scaling'``,
            ``'dim_reduction'`` and ``'reason'`` (``'error'``, ``'no_labels'``,
            ``'out_of_range'`` or ``'metric_undefined'``).
        total (dict or None): Optional ``{algorithm: attempted_fits}`` mapping so
            the report can express failures as a fraction of attempts.

    Returns:
        list[dict]: One entry per algorithm with the failure count, a breakdown
            by reason, the distinct preprocessing combinations affected and, when
            ``total`` is supplied, the failure fraction. Sorted by descending
            failure count.
    """
    by_algo = {}
    for f in failures:
        algo = f.get('algorithm', '?')
        entry = by_algo.setdefault(algo, {
            'algorithm': algo, 'n_failed': 0,
            'reasons': {}, 'combos': set(),
        })
        entry['n_failed'] += 1
        reason = f.get('reason', 'error')
        entry['reasons'][reason] = entry['reasons'].get(reason, 0) + 1
        entry['combos'].add((f.get('data_type'), f.get('scaling'),
                             f.get('dim_reduction')))
    out = []
    for algo, entry in by_algo.items():
        attempted = (total or {}).get(algo)
        out.append({
            'algorithm': algo,
            'n_failed': entry['n_failed'],
            'reasons': dict(entry['reasons']),
            'n_combos_affected': len(entry['combos']),
            'attempted': attempted,
            'failure_fraction': (entry['n_failed'] / attempted
                                 if attempted else float('nan')),
        })
    out.sort(key=lambda d: -d['n_failed'])
    return out


def compact_payload(payload):
    """Return a sweep payload trimmed for long-term storage.

    A sweep keeps one record per configuration that produced no usable
    partition, and on a large grid those out-of-range and skipped records can
    outnumber the results themselves. Nothing in the dialog reads them
    individually — only the per-algorithm rollup is ever shown — so the
    per-configuration list is replaced by :func:`summarize_sweep_failures`
    output under ``'failure_summary'`` before the snapshot is written into a
    project file. Everything the results tab redraws from (the scored results,
    the ground truth, the fit counts) is kept intact, so a reopened project
    shows exactly the leaderboard the sweep produced.

    Args:
        payload (dict or None): A :func:`run_sweep` return value, possibly
            already compacted by an earlier save.

    Returns:
        dict or None: A shallow copy with the failure list rolled up, or the
            input unchanged when it is empty.
    """
    if not payload:
        return payload
    out = dict(payload)
    failures = out.pop('failures', None)
    if failures:
        out['failure_summary'] = summarize_sweep_failures(
            failures, out.get('attempts'))
    return out


def per_cluster_silhouette(data, labels):
    """Return the mean silhouette width of each individual cluster.

    The silhouette width is defined per sample, so it decomposes naturally into
    a per-cluster mean: the average silhouette of the points assigned to one
    cluster measures how tight and well-separated that single cluster is, which
    is more diagnostic than the single global mean when one cluster is clean and
    another is smeared. Noise points (negative labels) are excluded, matching
    how the internal indices treat them elsewhere in this module.

    Reference:
        P. J. Rousseeuw, "Silhouettes: a graphical aid to the interpretation and
        validation of cluster analysis," *J. Comput. Appl. Math.* 20, 1987,
        53-65, doi:10.1016/0377-0427(87)90125-7.

    Args:
        data (np.ndarray): Preprocessed matrix the labels were produced on.
        labels (np.ndarray): Integer cluster label per row; negatives are noise.

    Returns:
        dict[int, float]: ``{cluster_id: mean_silhouette}``; empty when fewer
            than two non-noise clusters exist (silhouette is then undefined).
    """
    from sklearn.metrics import silhouette_samples

    labels = np.asarray(labels)
    mask = labels >= 0
    if mask.sum() < 2 or len(np.unique(labels[mask])) < 2:
        return {}
    try:
        sample_sil = silhouette_samples(data[mask], labels[mask])
    except Exception:
        _itk_log.exception("Handled exception in per_cluster_silhouette")
        return {}
    out = {}
    masked_labels = labels[mask]
    for c in np.unique(masked_labels):
        out[int(c)] = float(np.mean(sample_sil[masked_labels == c]))
    return out
