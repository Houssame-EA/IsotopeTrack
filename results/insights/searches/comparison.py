"""How much of an element there is, compared between samples or groups of replicates."""

from __future__ import annotations

import math
import warnings

import numpy as np
from scipy import stats as _stats

from results.insights.context import AnalysisContext
from results.insights.replicates import ReplicateGroup
from results.insights.searches.common import MIN_GROUP_PARTICLES, say
from results.insights.searches.replicate_checks import REPLICATE_MARGIN
from results.insights.statistics import benjamini_hochberg, fmt_q
from results.insights.suggestion import Suggestion

MIN_GROUP_FOLD = 1.5
"""Smallest fold difference between groups worth a comparison card."""


def comparison_groups(ctx: AnalysisContext) -> list[tuple[ReplicateGroup, list[int]]]:
    """List the replicate groups available for a between-group comparison.

    Args:
        ctx: Context over the whole scope.

    Returns:
        ``(group, sample_indices)`` pairs, keeping only samples with enough
        particles to summarise. Groups left with no sample are dropped.
    """
    names = ctx.sample_names
    groups = ctx.scope.groups or tuple(ReplicateGroup(n, (n,)) for n in names)
    out = []
    for group in groups:
        indices = [names.index(m) for m in group.members if m in names]
        indices = [i for i in indices
                   if int((ctx.sample_idx == i).sum()) >= MIN_GROUP_PARTICLES]
        if indices:
            out.append((group, indices))
    return out


def group_selection(groups) -> dict:
    """Samples and selector grouping for a card about some replicate groups.

    Args:
        groups: The :class:`ReplicateGroup` objects the card is about.

    Returns:
        Keyword arguments for :class:`~results.insights.suggestion.Suggestion`: ``samples`` and
        ``sample_groups``.
    """
    samples: list[str] = []
    sample_groups: dict[str, str] = {}
    for g in groups:
        for m in g.members:
            if m not in sample_groups:
                samples.append(m)
                sample_groups[m] = g.name if g.is_replicated else ""
    return {"samples": tuple(samples), "sample_groups": sample_groups}


def analyse_comparison(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Find elements whose signal differs between replicate groups.

    Groups are compared, never the replicates inside one group. When every
    compared group has at least two replicates, each replicate's median is one
    observation and the groups are compared with a one-way ANOVA on log
    medians, which is the honest test: the replicate, not the particle, is the
    unit that was repeated. Otherwise the particles of each group are pooled
    and compared with a Kruskal-Wallis test.

    Either way a difference must also be at least :data:`MIN_GROUP_FOLD` and,
    where replicates exist, more than :data:`~results.insights.searches.replicate_checks.REPLICATE_MARGIN`
    times the spread between replicates. The family of tests is corrected for
    false discovery, and survivors are ranked by fold difference.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        Up to two comparison suggestions, or nothing with fewer than two groups.
    """
    out: list[Suggestion] = []
    groups = comparison_groups(ctx)
    if len(groups) < 2:
        return out

    say(progress, "Comparing sample groups…")
    tests = []
    for el in [e for e in ctx.frequent_elements() if ctx.involves(e)]:
        column, detected = ctx.matrix[el], ctx.det_mask[el]
        summaries = []
        for group, indices in groups:
            rep_medians, pooled = [], []
            for i in indices:
                values = column[detected & (ctx.sample_idx == i)]
                if len(values) >= 5:
                    rep_medians.append(float(np.log10(np.median(values))))
                    pooled.append(np.log10(values))
            if pooled:
                summaries.append((group, rep_medians, np.concatenate(pooled)))
        if len(summaries) < 2:
            continue

        replicated = all(len(r) >= 2 for _g, r, _p in summaries)
        try:
            if replicated:
                _stat, p_value = _stats.f_oneway(*[r for _g, r, _p in summaries])
                method = "ANOVA on replicate medians"
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    _stat, p_value = _stats.kruskal(*[pooled for _g, _r, pooled in summaries])
                method = "Kruskal-Wallis on particles"
        except Exception:
            continue
        if not np.isfinite(p_value):
            continue

        centres = [(float(np.median(r)) if r else float(np.median(pooled)), g)
                   for g, r, pooled in summaries]
        centres.sort(key=lambda c: c[0])
        (lo_c, lo_g), (hi_c, hi_g) = centres[0], centres[-1]
        gap = hi_c - lo_c
        spreads = [max(r) - min(r) for _g, r, _p in summaries if len(r) >= 2]
        spread = max(spreads) if spreads else 0.0
        tests.append((el, float(p_value), gap, spread, hi_g, lo_g, method, len(summaries)))

    if not tests:
        return out

    significant, adjusted = benjamini_hochberg([t[1] for t in tests])
    kept = [
        (t, float(adjusted[k])) for k, t in enumerate(tests)
        if significant[k]
        and 10 ** t[2] >= MIN_GROUP_FOLD
        and t[2] > REPLICATE_MARGIN * t[3]
    ]
    kept.sort(key=lambda x: -x[0][2])

    for (el, _p, gap, spread, hi_g, lo_g, method, n_groups), q_value in kept[:ctx.cap(2)]:
        fold = 10 ** gap
        if spread > 0:
            rep_text = f", well beyond the ×{10 ** spread:.2f} spread between replicates"
        else:
            rep_text = " (no replicates, so particle-level only)"
        title = (f"{el}: {hi_g.name} vs {lo_g.name}" if n_groups == 2
                 else f"{el} highest in {hi_g.name}, lowest in {lo_g.name}")
        out.append(Suggestion(
            title=title,
            reasoning=(
                f"Median {el} is {fold:.1f}× higher in {hi_g.name} than in {lo_g.name}"
                f"{rep_text}. {method}, {fmt_q(q_value)} across {len(tests)} elements."
            ),
            category="comparison",
            confidence=min(0.5 + math.log10(fold) * 0.4, 0.92),
            explain_key="comparison",
            details=[("Element", el), ("Higher group", hi_g.name), ("Lower group", lo_g.name),
                     ("Fold difference in median", f"{fold:.2f}×"),
                     ("Spread between replicates", f"×{10 ** spread:.2f}" if spread else "no replicates"),
                     ("Test", method), ("Elements tested", str(len(tests))),
                     ("False discovery", fmt_q(q_value))],
            node_type="concentration_comparison",
            config={"element": el},
            elements=(el,),
            **group_selection([hi_g, lo_g]),
        ))
    return out


def sample_hits(ctx: AnalysisContext, mask: np.ndarray) -> np.ndarray:
    """In how many particles of each sample *mask* is true."""
    return np.bincount(ctx.sample_idx[mask], minlength=len(ctx.sample_names))


def group_rates(ctx: AnalysisContext, all_hits: np.ndarray, indices: list[int]) -> tuple[float, float, int, int]:
    """Summarise how often something is true across one group's replicates.

    Args:
        ctx: Context over the whole scope.
        all_hits: What :func:`sample_hits` gives, such as for a detection mask.
        indices: Sample indices of the group's replicates.

    Returns:
        ``(mean_rate, rate_spread, hits, size)``: the mean of the per-replicate
        rates, the gap between the highest and lowest replicate, and the pooled
        hit and particle counts for an exact test.
    """
    rates, hits, size = [], 0, 0
    sizes = ctx.cache.get("sample_sizes")
    if sizes is None:
        sizes = ctx.cache["sample_sizes"] = np.bincount(ctx.sample_idx, minlength=len(ctx.sample_names))
    for i in indices:
        n, h = int(sizes[i]), int(all_hits[i])
        rates.append(h / n if n else 0.0)
        hits += h
        size += n
    spread = (max(rates) - min(rates)) if len(rates) >= 2 else 0.0
    return float(np.mean(rates)), spread, hits, size
