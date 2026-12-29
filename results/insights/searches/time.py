"""Particles or signals that change during the run."""

from __future__ import annotations

import numpy as np
from scipy import stats as _stats

from results.insights.figures.runs import rate_said, signal_said
from results.insights.searches.common import arrival_times, figure_spec, say
from results.insights.suggestion import Suggestion

TIME_MIN_PARTICLES = 200
"""Particles a sample needs before its acquisition is checked over time."""

TIME_DRIFT_MIN_FOLD = 1.25
"""Signal change from start to end of a run that counts as drift."""

RATE_MIN_FOLD = 1.3
"""The same for the number of particles per second."""

TIME_ISOTOPES = 6
"""How many isotopes of a run are followed, the most frequent ones."""

MOST_SIGNAL_CARDS = 3
"""Most cards about signals that change during a run."""


def analyse_time(ctx, progress=None) -> list:
    """Look for runs in which particles do not arrive steadily, or in which signals change.

    The particles that arrive in 20 equal parts of a run are compared with a steady stream. A trend points to the
    transport, scatter without a trend to bursts. The median signal of the main isotopes is followed too.

    Args:
        ctx: Analysis context over every sample in scope.
        progress: Optional callable receiving status strings.

    Returns:
        One card for all runs with a trend, one for all with bursts, and one for each run with changing signals, at
        most :data:`MOST_SIGNAL_CARDS`.
    """
    t_all = arrival_times(ctx)
    if not np.isfinite(t_all).any():
        return []
    say(progress, "Checking acquisitions over time…")
    changed, bursts, signals = {}, {}, []
    for index, name in enumerate(ctx.sample_names):
        in_sample = (ctx.sample_idx == index) & np.isfinite(t_all)
        if int(in_sample.sum()) < TIME_MIN_PARTICLES or np.ptp(t_all[in_sample]) <= 0:
            continue
        found = _rate(t_all[in_sample])
        if found is not None:
            (bursts if found[0] == "bursts" else changed)[name] = found
        drifting = _signal_drift(ctx, in_sample, t_all)
        if drifting:
            signals.append((name, drifting))
    out = []
    for runs, mode in ((changed, "rate"), (bursts, "rate")):
        said = rate_said(runs)
        if said is not None:
            out.append(Suggestion(
                title=said.headline, reasoning=said.measured, category="time", explain_key="time_rate", node_type="figure_builder",
                confidence=0.8 if runs is changed else 0.7, facts={"runs": runs},
                config=figure_spec("Counts", kind="timeline", time_mode=mode, bins=40, group_by="sample"),
                details=[(name, f"{way}, {size:.2g} times") for name, (way, size) in list(runs.items())[:8]]))
    signals.sort(key=lambda one: -len(one[1]))
    for name, drifting in signals[:MOST_SIGNAL_CARDS]:
        said, lead = signal_said(name, drifting), next(iter(drifting))
        out.append(Suggestion(
            title=said.headline, reasoning=said.measured, category="time", explain_key="time_signal", node_type="figure_builder",
            confidence=min(0.6 + 0.05 * len(drifting), 0.88), facts={"run": name, "isotopes": drifting},
            config=figure_spec("Counts", kind="timeline", time_mode="signal", value=lead, log_y=True),
            details=[(isotope, f"{fold:.2f} times") for isotope, fold in drifting.items()]))
    return out


def _rate(t: np.ndarray):
    """What the arrival times of a run show: ``("falls", 1.8)``, ``("rises", 1.5)``, ``("bursts", 12.0)``, or None."""
    counts, _ = np.histogram(t, bins=20)
    mean = float(counts.mean())
    p = float(_stats.chi2.sf(float(np.sum((counts - mean) ** 2) / mean), len(counts) - 1))
    dispersion = float(counts.var() / mean)
    if p >= 1e-4 or dispersion < 3.0:
        return None
    rho = float(_stats.spearmanr(np.arange(len(counts)), counts)[0])
    first, last = float(counts[:3].mean()), float(counts[-3:].mean())
    if abs(rho) >= 0.7 and max(first, last) >= RATE_MIN_FOLD * min(first, last):
        return ("rises", last / max(first, 1 / 3)) if last > first else ("falls", first / max(last, 1 / 3))
    return "bursts", dispersion


def _timed_hits(ctx, t_all: np.ndarray) -> dict:
    """In how many particles of every sample each element was detected, only those with a time."""
    hits = ctx.cache.get("timed_hits")
    if hits is None:
        timed = np.isfinite(t_all)
        hits = ctx.cache["timed_hits"] = {
            el: np.bincount(ctx.sample_idx[mask & timed], minlength=len(ctx.sample_names))
            for el, mask in ctx.det_mask.items()}
    return hits


def _signal_drift(ctx, in_sample: np.ndarray, t_all: np.ndarray) -> dict:
    """The main isotopes of a run whose median signal rises or falls steadily.

    Returns:
        dict[str, float]: Isotope -> signal at the end divided by that at the start, the largest change first.
    """
    here = np.flatnonzero(in_sample)
    hits, sample = _timed_hits(ctx, t_all), ctx.sample_idx[here[0]]
    ranked = sorted(ctx.det_mask, key=lambda e: -int(hits[e][sample]))[:TIME_ISOTOPES]
    unlikely = 0.05 / (TIME_ISOTOPES * max(len(ctx.sample_names), 1))
    drifting = {}
    for el in ranked:
        m = here[ctx.det_mask[el][here]]
        if len(m) < 100:
            continue
        v, t = np.log10(ctx.matrix[el][m]), t_all[m]
        which = np.clip(np.digitize(t, np.linspace(t.min(), t.max(), 11)) - 1, 0, 9)
        medians = [float(np.median(v[which == b])) for b in range(10) if (which == b).sum() >= 10]
        rho, p = _stats.spearmanr(t, v)
        if len(medians) < 6 or not np.isfinite(rho) or p >= unlikely:
            continue
        steady = float(_stats.spearmanr(np.arange(len(medians)), medians)[0])
        fold = float(10 ** (np.mean(medians[-2:]) - np.mean(medians[:2])))
        if abs(steady) >= 0.8 and max(fold, 1 / fold) >= TIME_DRIFT_MIN_FOLD:
            drifting[el] = fold
    return dict(sorted(drifting.items(), key=lambda one: -abs(np.log(one[1]))))
