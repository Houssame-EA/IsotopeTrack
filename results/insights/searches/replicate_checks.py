"""Whether the replicates of a group agree."""

from __future__ import annotations

import math

import numpy as np

from results.insights.searches.common import (
    MIN_GROUP_PARTICLES,
    arrival_times,
    figure_spec,
    say,
)
from results.insights.suggestion import Suggestion

REPLICATE_FOLD = 1.5
"""Fold difference between replicates that counts as a disagreement."""

REPLICATE_RATE_GAP = 0.15
"""Detection-rate gap between replicates that counts as a disagreement."""

REPLICATE_MARGIN = 2.0
"""How many times the replicate spread a group difference must exceed."""


def _replicate_metrics(ctx, indices: list[int], elements: list[str]) -> dict:
    """Summarise each replicate on the measures used to judge agreement.

    Args:
        ctx: Analysis context over every sample in scope.
        indices: Sample indices of the replicates.
        elements: Elements to summarise.

    Returns:
        Metric name to ``(kind, values)``, where *values* holds one entry per
        replicate (``nan`` when that replicate has too little data) and *kind*
        is ``"log"`` for log10 medians and rates, ``"share"`` for detection
        rates.
    """
    metrics: dict[str, tuple[str, list[float]]] = {}
    t_all = arrival_times(ctx)
    rates = []
    for i in indices:
        m = (ctx.sample_idx == i) & np.isfinite(t_all)
        span = float(np.ptp(t_all[m])) if m.sum() >= 2 else 0.0
        rates.append(math.log10(m.sum() / span) if span > 0 else float("nan"))
    if sum(np.isfinite(rates)) >= 2:
        metrics["particle rate"] = ("log", rates)
    for el in elements:
        medians, shares = [], []
        for i in indices:
            in_sample = ctx.sample_idx == i
            size = int(in_sample.sum())
            hit = ctx.det_mask[el] & in_sample
            n_hit = int(hit.sum())
            shares.append(n_hit / size if size else float("nan"))
            medians.append(float(np.log10(np.median(ctx.matrix[el][hit]))) if n_hit >= 10
                           else float("nan"))
        metrics[f"{el} signal"] = ("log", medians)
        metrics[f"{el} detection rate"] = ("share", shares)
    return metrics


def _disagreement(kind: str, values: list[float]) -> tuple[int | None, float, float] | None:
    """Find a replicate that disagrees with its siblings on one measure.

    With two replicates the gap between them is all there is, and the odd one
    out cannot be named. With three or more, a replicate is flagged only when
    it sits clearly away from the others *and* the others agree among
    themselves, so a measure that is simply noisy flags nothing.

    Args:
        kind: ``"log"`` or ``"share"``, as from :func:`_replicate_metrics`.
        values: One value per replicate, ``nan`` where unavailable.

    Returns:
        ``(odd_index, gap, threshold)`` where *odd_index* is ``None`` for a
        two-replicate disagreement, or ``None`` when the replicates agree.
    """
    vals = np.asarray(values, dtype=float)
    ok = np.isfinite(vals)
    if ok.sum() < 2:
        return None
    threshold = math.log10(REPLICATE_FOLD) if kind == "log" else REPLICATE_RATE_GAP
    idx = np.flatnonzero(ok)
    if len(idx) == 2:
        gap = abs(vals[idx[0]] - vals[idx[1]])
        return (None, gap, threshold) if gap > threshold else None
    best = None
    for i in idx:
        others = vals[[j for j in idx if j != i]]
        gap = abs(vals[i] - float(np.median(others)))
        spread = float(others.max() - others.min())
        if gap > threshold and gap > 3.0 * spread:
            if best is None or gap > best[1]:
                best = (int(i), gap, threshold)
    return best


def analyse_replicates(ctx, progress=None) -> list:
    """Check that replicates of one material agree, and say which one does not.

    Each replicate is summarised by its particle arrival rate, and by the
    median signal and detection rate of the group's main elements. A
    replicate that sits well away from siblings that agree with each other is
    flagged; with only two replicates the disagreement is reported without
    guessing which one is off. Groups whose replicates agree on everything get
    a short card saying so, since that agreement is what makes the group's
    comparisons trustworthy.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        One suggestion per replicate group with at least two usable replicates.
    """
    groups = [g for g in ctx.scope.groups if g.is_replicated]
    if not groups:
        return []
    say(progress, "Checking replicate agreement…")
    names = list(ctx.sample_names)
    out = []
    for group in groups:
        indices = [names.index(m) for m in group.members if m in names]
        indices = [i for i in indices if int((ctx.sample_idx == i).sum()) >= MIN_GROUP_PARTICLES]
        if len(indices) < 2:
            continue
        in_group = np.isin(ctx.sample_idx, indices)
        n_group = int(in_group.sum())
        elements = [e for e in ctx.elements_by_abundance()
                    if int((ctx.det_mask[e] & in_group).sum()) >= max(10, 0.05 * n_group)][:8]
        metrics = _replicate_metrics(ctx, indices, elements)
        members = tuple(names[i] for i in indices)
        flags = []
        for metric, (kind, values) in metrics.items():
            result = _disagreement(kind, values)
            if result is not None:
                flags.append((result[1] / result[2], metric, kind, result, values))
        flags.sort(key=lambda f: -f[0])
        sample_cfg = {"samples": members, "sample_groups": {m: "" for m in members}}
        flagged_elements = [f[1].rsplit(" ", 2)[0] for f in flags
                            if f[1] != "particle rate"]
        flagged_elements = list(dict.fromkeys(e for e in flagged_elements if e in ctx.det_mask))

        if flags:
            out.append(_replicate_flag_card(group, members, flags, flagged_elements,
                                            sample_cfg))
        else:
            out.append(_replicate_agree_card(group, members, metrics, elements, sample_cfg))
    return out


def _describe_gap(kind: str, gap: float) -> str:
    """Word a replicate gap as a fold or a percentage-point difference."""
    if kind == "log":
        return f"{10 ** gap:.2f}×"
    return f"{gap * 100:.0f} points"


def _replicate_flag_card(group, members, flags, flagged_elements, sample_cfg):
    """Build the card for a replicate group with a disagreement."""
    _score, metric, kind, (odd, gap, _thr), _values = flags[0]
    listed = "; ".join(f"{f[1]} ({_describe_gap(f[2], f[3][1])})" for f in flags[:3])
    if odd is not None:
        odd_name = members[odd] if odd < len(members) else "one replicate"
        others = ", ".join(m for k, m in enumerate(members) if k != odd)
        title = f"Replicate {odd_name} disagrees with {others}"
        reasoning = (
            f"In group {group.name}, {odd_name} is off from its siblings, which agree with each "
            f"other: {listed}. Check it for contamination, a blocked nebuliser or a "
            "preparation error before pooling it with the rest."
        )
    else:
        title = f"Replicates of {group.name} disagree"
        reasoning = (
            f"{members[0]} and {members[1]} differ on {listed}. With two replicates it is not "
            "possible to tell which one is off; a third would settle it."
        )
    if flagged_elements:
        node_type = "concentration_comparison"
        config = {"element": flagged_elements[0]}
        elements = tuple(flagged_elements[:4])
    else:
        node_type = "figure_builder"
        config = figure_spec("Counts", kind="timeline", time_mode="cumulative",
                             group_by="sample", title=f"Particle arrivals, {group.name}")
        elements = ()
    return Suggestion(
        title=title,
        reasoning=reasoning,
        category="replicate",
        confidence=min(0.6 + 0.08 * len(flags), 0.92),
        explain_key="replicate_flag",
        details=[(f[1], _describe_gap(f[2], f[3][1])) for f in flags[:6]],
        node_type=node_type,
        config=config,
        elements=elements,
        **sample_cfg,
    )


def _replicate_agree_card(group, members, metrics, elements, sample_cfg):
    """Build the card for a replicate group whose replicates agree."""
    fold_gaps, share_gaps = [], []
    for kind, values in metrics.values():
        vals = np.asarray(values, dtype=float)
        vals = vals[np.isfinite(vals)]
        if len(vals) < 2:
            continue
        (fold_gaps if kind == "log" else share_gaps).append(float(vals.max() - vals.min()))
    worst_fold = 10 ** max(fold_gaps) if fold_gaps else 1.0
    worst_share = max(share_gaps) if share_gaps else 0.0
    return Suggestion(
        title=f"Replicates of {group.name} agree",
        reasoning=(
            f"{len(members)} replicates ({', '.join(members)}) match on {len(elements)} "
            f"element{'s' if len(elements) != 1 else ''}: median signals within "
            f"{worst_fold:.2f}× and detection rates within {worst_share * 100:.0f} points. "
            "Differences between this group and others can be trusted at that level."
        ),
        category="replicate",
        confidence=0.5,
        explain_key="replicate_agree",
        details=[("Replicates", ", ".join(members)),
                 ("Largest gap in median signal", f"{worst_fold:.2f}×"),
                 ("Largest gap in detection rate", f"{worst_share * 100:.0f} points")],
        node_type="box_plot",
        config={"elements": list(elements[:4])},
        elements=tuple(elements[:4]),
        **sample_cfg,
    )
