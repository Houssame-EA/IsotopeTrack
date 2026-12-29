"""The particles of a figure as a table, and whether their ratios have one value or two."""

from __future__ import annotations

import numpy as np

from results.particle_reader import join_particles, with_values

TWO_PEAKS_MIN = 60
"""Particles needed before a ratio is searched for two populations."""

TWO_PEAKS_SEPARATION = 2.0
"""Ashman's D above which two populations stand apart as separate peaks."""

TWO_PEAKS_SHARE = 0.10
"""Smallest share of the particles the lesser population must hold."""


def table_from(units, pool) -> object | None:
    """The particle table a figure's selector will produce.

    Args:
        units: ``(label, members)`` pairs from
            :func:`results.insights.panel.selection_units`; a label shared by
            several members is a pooled replicate group.
        pool: Sample name to its particles.

    Returns:
        A Figure Builder :class:`ParticleTable`, or ``None`` without particles.
        Its masses, moles and diameters are in the app's chosen units, as
        the figure on the canvas will be.
    """
    from results.figure_builder.core.expressions import ParticleTable
    particles = []
    names = []
    for label, members in units:
        names.append(label)
        for member in members:
            mine = pool.get(member) or []
            particles.append(with_values(mine, {"source_sample": [label] * len(mine),
                                                "original_sample": [member] * len(mine)}))
    particles = join_particles(particles)
    if not particles:
        return None
    from utils.unit import units as app_units
    data = app_units.convert_input({"type": "multiple_sample_data", "sample_names": names,
                                    "particle_data": particles})
    return ParticleTable.from_input(data, "Counts")


def _eval(table, expr: str) -> np.ndarray:
    """Evaluate an expression on the table as floats."""
    from results.figure_builder.core.expressions import evaluate
    return np.asarray(evaluate(expr, table), dtype=float)


def ratio_peaks(ratios) -> dict | None:
    """Whether particle ratios form one population or two.

    The log ratios are fitted with one normal distribution and with a
    mixture of two. Two populations are reported only when the mixture is
    clearly the better description (BIC lower by 10), its two centres stand
    apart by more than their widths (Ashman's D above
    :data:`TWO_PEAKS_SEPARATION`), and the lesser one holds at least
    :data:`TWO_PEAKS_SHARE` of the particles. A single peak with long tails
    is therefore not split.

    Args:
        ratios: One positive ratio per particle.

    Returns:
        ``two`` (bool), ``centres`` (the ratio at each centre, lower first),
        ``shares``, ``separation`` and ``split``, the ratio between the two
        centres where a particle is as likely to belong to either; ``None``
        with too few particles.
    """
    v = np.asarray(ratios, dtype=float)
    v = np.log10(v[np.isfinite(v) & (v > 0)])
    n = int(v.size)
    if n < TWO_PEAKS_MIN or np.ptp(v) == 0:
        return None
    lo, hi = np.percentile(v, [0.5, 99.5])
    v = v[(v >= lo) & (v <= hi)]
    n = int(v.size)
    mu0, sd0 = float(v.mean()), float(v.std())

    def log_normal(x, mu, sd):
        return -0.5 * ((x - mu) / sd) ** 2 - np.log(sd) - 0.5 * np.log(2 * np.pi)

    one = float(np.sum(log_normal(v, mu0, sd0)))
    mu = np.percentile(v, [25, 75]).astype(float)
    sd = np.array([sd0 / 2, sd0 / 2])
    w = np.array([0.5, 0.5])
    floor = max(sd0 * 0.02, 1e-6)
    two = one
    for _ in range(300):
        parts = np.vstack([np.log(w[k]) + log_normal(v, mu[k], sd[k]) for k in (0, 1)])
        top = parts.max(axis=0)
        total = top + np.log(np.exp(parts - top).sum(axis=0))
        new = float(total.sum())
        resp = np.exp(parts - total)
        nk = resp.sum(axis=1)
        if nk.min() < 1.0:
            break
        w = nk / n
        mu = (resp * v).sum(axis=1) / nk
        sd = np.maximum(np.sqrt((resp * (v - mu[:, None]) ** 2).sum(axis=1) / nk), floor)
        if abs(new - two) < 1e-7 * max(1.0, abs(new)):
            two = new
            break
        two = new
    order = np.argsort(mu)
    mu, sd, w = mu[order], sd[order], w[order]
    bic_one = -2 * one + 2 * np.log(n)
    bic_two = -2 * two + 5 * np.log(n)
    separation = float(np.sqrt(2) * abs(mu[1] - mu[0]) / np.sqrt(sd[0] ** 2 + sd[1] ** 2))
    found = bool(bic_two < bic_one - 10 and separation > TWO_PEAKS_SEPARATION
                 and w.min() >= TWO_PEAKS_SHARE)
    grid = np.linspace(mu[0], mu[1], 400)
    gap = ((np.log(w[0]) + log_normal(grid, mu[0], sd[0]))
           - (np.log(w[1]) + log_normal(grid, mu[1], sd[1])))
    cross = np.flatnonzero(np.diff(np.sign(gap)) != 0)
    valley = float(grid[cross[0]]) if cross.size else float((mu[0] + mu[1]) / 2)
    return {"two": found, "centres": (float(10 ** mu[0]), float(10 ** mu[1])),
            "shares": (float(w[0]), float(w[1])), "separation": separation,
            "split": float(10 ** valley)}
