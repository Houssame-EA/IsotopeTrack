"""Small helpers that several searches use."""

from __future__ import annotations

import json

import numpy as np

from results.particle_reader import particle_values


def say(progress, message: str) -> None:
    """Report progress if the caller supplied a callback.

    Args:
        progress: Callable taking a status string, or ``None``.
        message: Status to report.
    """
    if progress is not None:
        progress(message)


MIN_GROUP_PARTICLES = 20
"""Particles a sample needs before it counts as a replicate in a comparison."""


def robust_sd(values: np.ndarray) -> float:
    """Spread of *values* from the median absolute deviation, scaled to a standard deviation."""
    if len(values) == 0:
        return 0.0
    med = float(np.median(values))
    return 1.4826 * float(np.median(np.abs(values - med)))


def config_key(config: dict) -> str:
    """Stable text form of a node config, used to tell findings apart."""
    try:
        return json.dumps(config, sort_keys=True, default=str)
    except Exception:
        return repr(sorted(config.items()))


def n_elements(ctx) -> np.ndarray:
    """Number of elements detected in each particle, cached on the context."""
    cached = ctx.cache.get("n_elements")
    if cached is None:
        cached = np.zeros(ctx.n, dtype=np.int32)
        for mask in ctx.det_mask.values():
            cached += mask
        ctx.cache["n_elements"] = cached
    return cached


def arrival_times(ctx) -> np.ndarray:
    """Particle start times in seconds, ``nan`` where missing, cached on the context."""
    cached = ctx.cache.get("start_time")
    if cached is None and ctx.whole is not None:
        cached = ctx.cache["start_time"] = arrival_times(ctx.whole)[ctx.rows]
    if cached is None:
        cached = np.full(ctx.n, np.nan)
        for i, start in enumerate(particle_values(ctx.particles, "start_time")):
            try:
                cached[i] = float(start)
            except (TypeError, ValueError):
                continue
        ctx.cache["start_time"] = cached
    return cached


def figure_spec(data_type: str, **panel) -> dict:
    """Build a one-panel Figure Builder design.

    Args:
        data_type: Default quantity of the figure, e.g. ``"Counts"``.
        **panel: Panel settings overriding the defaults.

    Returns:
        A full, normalised Figure Builder spec.
    """
    from results.figure_builder.core.spec import (
        default_spec,
        make_panel,
        normalise_spec,
    )
    spec = default_spec()
    spec["data_type"] = data_type
    spec["panels"] = [make_panel(rect=[0.0, 0.0, 1.0, 1.0], **panel)]
    return normalise_spec(spec)
