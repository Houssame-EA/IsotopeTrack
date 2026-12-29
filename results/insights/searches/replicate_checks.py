"""Whether the replicates of a group agree."""

from __future__ import annotations

import math

import numpy as np

from results.insights.figures.runs import agree_said, odd_said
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
    """Find runs that are not like the other runs of their sample.

    Each run is described by its particle rate, and by the median signal and the share of particles of the main
    isotopes. A run is only reported when it is clearly away from others that agree with each other; with two runs,
    nobody can say which one is wrong. All samples whose runs agree share one card, as it says how far their
    differences can be trusted.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        One card for each sample with a run that does not agree, and one for all others.
    """
    groups = [g for g in ctx.scope.groups if g.is_replicated]
    if not groups:
        return []
    say(progress, "Checking whether runs agree…")
    names, out, agree = list(ctx.sample_names), [], []
    for group in groups:
        indices = [names.index(m) for m in group.members if m in names]
        indices = [i for i in indices if int((ctx.sample_idx == i).sum()) >= MIN_GROUP_PARTICLES]
        if len(indices) < 2:
            continue
        in_group = np.isin(ctx.sample_idx, indices)
        elements = [e for e in ctx.elements_by_abundance()
                    if int((ctx.det_mask[e] & in_group).sum()) >= max(10, 0.05 * int(in_group.sum()))][:8]
        metrics = _replicate_metrics(ctx, indices, elements)
        found = [(result[1] / result[2], metric, kind, result) for metric, (kind, values) in metrics.items()
                 if (result := _disagreement(kind, values)) is not None]
        if found:
            out.append(_odd_card(group.name, [names[i] for i in indices], sorted(found, key=lambda one: -one[0])))
        else:
            agree.append((group.name, metrics, elements))
    return out + ([_agree_card(agree)] if agree else [])


def _odd_card(sample, runs, found):
    """The card about a run that does not agree with the others of its sample."""
    odd = runs[found[0][3][0]] if found[0][3][0] is not None else None
    mine = [one for one in found if one[3][0] == found[0][3][0]]
    gaps = [(metric.replace("detection rate", "share"), f"by {_size(kind, result[1])}") for _score, metric, kind, result in mine]
    said = odd_said(sample, runs, odd, gaps)
    isotopes = list(dict.fromkeys(metric.split(" ")[0] for _score, metric, _kind, _result in mine if metric != "particle rate"))
    return Suggestion(
        title=said.headline, reasoning=said.measured, category="replicate", explain_key="replicate_flag",
        confidence=min(0.6 + 0.08 * len(mine), 0.92), details=gaps[:6],
        node_type="concentration_comparison" if isotopes else "figure_builder",
        config={"element": isotopes[0]} if isotopes else figure_spec("Counts", kind="timeline", time_mode="cumulative", group_by="sample"),
        elements=tuple(isotopes[:4]), samples=tuple(runs), sample_groups={run: "" for run in runs},
        facts={"sample": sample, "runs": tuple(runs), "odd": odd, "gaps": gaps})


def _size(kind: str, gap: float) -> str:
    """The distance of a run from the others, in words."""
    return f"{10 ** gap:.1f} times" if kind == "log" else f"{gap * 100:.0f} points"


def _agree_card(agree):
    """The card about all samples whose runs agree."""
    fold, points = 0.0, 0.0
    for _name, metrics, _elements in agree:
        for kind, values in metrics.values():
            values = np.asarray(values, dtype=float)
            values = values[np.isfinite(values)]
            if len(values) >= 2 and kind == "log":
                fold = max(fold, float(np.ptp(values)))
            elif len(values) >= 2:
                points = max(points, 100.0 * float(np.ptp(values)))
    samples, elements = tuple(name for name, _metrics, _elements in agree), agree[0][2]
    facts = {"samples": samples, "fold": 10 ** fold, "points": points}
    said = agree_said(**facts)
    return Suggestion(
        title=said.headline, reasoning=said.measured, category="replicate", explain_key="replicate_agree", confidence=0.4,
        node_type="box_plot", config={"elements": list(elements[:4])}, elements=tuple(elements[:4]), facts=facts,
        details=[("Largest distance of a median", f"{facts['fold']:.2f} times"), ("Largest distance of a share", f"{points:.0f} points")])
