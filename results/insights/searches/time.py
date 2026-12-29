"""Particles or signals that change during the run."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats as _stats

from results.insights.searches.common import arrival_times, figure_spec, say
from results.insights.suggestion import Suggestion

TIME_MIN_PARTICLES = 200
"""Particles a sample needs before its acquisition is checked over time."""

TIME_DRIFT_MIN_FOLD = 1.25
"""Signal change from start to end of a run that counts as drift."""


def analyse_time(ctx, progress=None) -> list:
    """Check each sample's acquisition for drift and bursts.

    Particle arrival counts in 20 equal time bins are tested against a steady
    Poisson process. A trend in those counts points to a change in transport,
    such as a clogging nebuliser; scatter without a trend points to bursts of
    particles. The median signal of the main elements is also followed over
    time, where a steady trend in several elements at once points to drifting
    sensitivity.

    Each sample is checked on its own, since every acquisition has its own
    clock.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        Figure Builder timeline suggestions, at most two per sample and four
        in all.
    """
    t_all = arrival_times(ctx)
    if not np.isfinite(t_all).any():
        return []
    say(progress, "Checking acquisitions over time…")
    out = []
    for index, name in enumerate(ctx.sample_names):
        in_sample = (ctx.sample_idx == index) & np.isfinite(t_all)
        if int(in_sample.sum()) < TIME_MIN_PARTICLES:
            continue
        t = t_all[in_sample]
        if np.ptp(t) <= 0:
            continue
        rate = _rate_finding(name, t)
        if rate is not None:
            out.append(rate)
        drift = _signal_drift(ctx, name, in_sample, t_all)
        if drift is not None:
            out.append(drift)
    out.sort(key=lambda s: -s.confidence)
    return out[:4]


def _rate_finding(name: str, t: np.ndarray):
    """Test one sample's particle arrival rate for drift or bursts."""
    bins = 20
    counts, _ = np.histogram(t, bins=bins)
    mean = float(counts.mean())
    if mean <= 0:
        return None
    chi2 = float(np.sum((counts - mean) ** 2) / mean)
    p = float(_stats.chi2.sf(chi2, bins - 1))
    dispersion = float(counts.var() / mean)
    if p >= 1e-4 or dispersion < 3.0:
        return None
    rho = float(_stats.spearmanr(np.arange(bins), counts)[0])
    first, last = float(counts[:3].mean()), float(counts[-3:].mean())
    fold = (last / first) if first > 0 else float("inf")
    sample_cfg = {"samples": (name,), "sample_groups": {name: ""}}
    if abs(rho) >= 0.7 and (fold >= 1.3 or fold <= 1 / 1.3):
        direction = "rises" if fold > 1 else "falls"
        size = fold if fold > 1 else (1 / fold if fold > 0 else float("inf"))
        title = f"Particle rate {direction} through {name}"
        reasoning = (
            f"The particle arrival rate {direction} about {size:.1f}× from the start to the end "
            f"of {name} (ρ = {rho:+.2f} over 20 time bins, χ² p = {p:.1g}). That usually means "
            "transport changed during the run, for example a nebuliser clogging or the uptake "
            "drifting, so particle concentrations from this sample deserve a check."
        )
        conf = min(0.6 + abs(rho) * 0.3, 0.9)
    else:
        title = f"Particles arrive in bursts in {name}"
        reasoning = (
            f"Arrivals in {name} scatter {dispersion:.1f}× more than a steady stream would "
            f"(χ² p = {p:.1g}), without a steady trend. Bursts like this come from "
            "agglomerates breaking up, a droplet or a contamination event."
        )
        conf = min(0.5 + 0.05 * dispersion, 0.8)
    spec = figure_spec("Counts", kind="timeline", time_mode="rate", bins=40,
                       title=f"Particle rate, {name}", group_by="sample")
    return Suggestion(title=title, reasoning=reasoning, category="time", confidence=conf,
                      node_type="figure_builder", config=spec, elements=(),
                      explain_key="time_rate",
                      details=[("Sample", name), ("Particles", f"{len(t):,}"),
                               ("Dispersion (variance / mean)", f"{dispersion:.1f}"),
                               ("Trend over time (ρ)", f"{rho:+.2f}"),
                               ("Last / first bins", f"{fold:.2f}×"),
                               ("χ² p", f"{p:.1g}")],
                      **sample_cfg)


def _timed_hits(ctx, t_all: np.ndarray) -> dict:
    """In how many particles of every sample each element was detected, only those with a time."""
    hits = ctx.cache.get("timed_hits")
    if hits is None:
        timed = np.isfinite(t_all)
        hits = ctx.cache["timed_hits"] = {
            el: np.bincount(ctx.sample_idx[mask & timed], minlength=len(ctx.sample_names))
            for el, mask in ctx.det_mask.items()}
    return hits


def _signal_drift(ctx, name: str, in_sample: np.ndarray, t_all: np.ndarray):
    """Follow the median signal of the main elements in one sample over time."""
    here = np.flatnonzero(in_sample)
    if not len(here):
        return None
    hits, sample = _timed_hits(ctx, t_all), ctx.sample_idx[here[0]]
    ranked = sorted(ctx.det_mask, key=lambda e: -int(hits[e][sample]))
    drifting = []
    for el in ranked[:6]:
        m = here[ctx.det_mask[el][here]]
        if len(m) < 100:
            continue
        v = np.log10(ctx.matrix[el][m])
        t = t_all[m]
        edges = np.linspace(t.min(), t.max(), 11)
        which = np.clip(np.digitize(t, edges) - 1, 0, 9)
        medians, centres = [], []
        for b in range(10):
            sel = which == b
            if sel.sum() >= 10:
                medians.append(float(np.median(v[sel])))
                centres.append(b)
        if len(medians) < 6:
            continue
        rho, p = _stats.spearmanr(centres, medians)
        if not np.isfinite(rho):
            continue
        fold = 10 ** (np.mean(medians[-2:]) - np.mean(medians[:2]))
        if abs(rho) >= 0.8 and p < 0.01 and (fold >= TIME_DRIFT_MIN_FOLD or fold <= 1 / TIME_DRIFT_MIN_FOLD):
            drifting.append((abs(rho), el, float(fold), float(rho)))
    if not drifting:
        return None
    drifting.sort(reverse=True)
    directions = {d[2] > 1 for d in drifting}
    lead = drifting[0][1]
    spec = figure_spec("Counts", kind="timeline", time_mode="signal", value=lead, log_y=True,
                       title=f"{lead} signal over time, {name}")
    sample_cfg = {"samples": (name,), "sample_groups": {name: ""}}
    if len(drifting) >= 2 and len(directions) == 1:
        up = drifting[0][2] > 1
        els = ", ".join(d[1] for d in drifting[:4])
        change = np.mean([abs(math.log10(d[2])) for d in drifting])
        return Suggestion(
            title=f"Signals drift {'up' if up else 'down'} through {name}",
            reasoning=(
                f"The median signal of {els} {'rises' if up else 'falls'} steadily over the run "
                f"(about {10 ** change:.2f}× from start to end). Several elements moving together "
                "points to a change in instrument sensitivity rather than in the sample."
            ),
            category="time",
            confidence=min(0.6 + 0.05 * len(drifting), 0.88),
            explain_key="time_signal",
            details=[("Sample", name)] + [(f"{d[1]} change", f"{d[2]:.2f}× (ρ = {d[3]:+.2f})")
                                          for d in drifting[:5]],
            node_type="figure_builder",
            config=spec,
            elements=(),
            **sample_cfg,
        )
    rho_abs, el, fold, rho = drifting[0]
    return Suggestion(
        title=f"{el} signal drifts through {name}",
        reasoning=(
            f"The median {el} signal {'rises' if fold > 1 else 'falls'} about "
            f"{max(fold, 1 / fold):.2f}× from the start to the end of {name} (ρ = {rho:+.2f}). "
            "Only this element moves, so the particles themselves may change during the run."
        ),
        category="time",
        confidence=min(0.5 + rho_abs * 0.3, 0.8),
        explain_key="time_signal",
        details=[("Sample", name), ("Element", el), ("Change start to end", f"{fold:.2f}×"),
                 ("Trend (ρ)", f"{rho:+.2f}")],
        node_type="figure_builder",
        config=spec,
        elements=(),
        **sample_cfg,
    )
