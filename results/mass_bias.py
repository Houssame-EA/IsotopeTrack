"""Mass-bias reference of each sample: Tl spike, standards before and after, or one value.

One setup, stored in a node's ``mass_bias`` setting, says how the measured
reference ratio of every sample is found. The rule, in order:

1. a spike of the reference element in the sample itself, such as Tl added
   to every sample and measured as ²⁰⁵Tl/²⁰³Tl from the sample's mean signal;
2. without a spike, the standards measured before and after the sample: the
   ratio is interpolated to the sample's analysis time, which follows the
   drift between them;
3. with a standard on one side only, that standard's ratio.

A standard carries the same reference pair: a Tl solution for a Tl
reference, or SRM 981 for a Pb reference. Its own ratio is also its
reference, so a corrected standard returns its certified value.

The exponential law (Russell et al., 1978) then gives each sample's factor
``K = (m_A / m_B) ** p`` with ``p = ln(certified / measured) / ln(m_ref1 / m_ref2)``
for a ratio ``A / B``. Every particle of a sample is multiplied by its
sample's K: mass bias belongs to the run, not to the particle.

Pure logic, no Qt dependency.
"""

from __future__ import annotations

import math
from datetime import datetime

MODES = {
    "spike_then_standards": "Spike, else standards before / after",
    "spike": "Spike in each sample",
    "standards": "Standards before / after",
    "value": "One typed value",
}
"""How the measured reference ratio of each sample is found."""

SPIKE_TOLERANCE = 0.25
"""Largest relative gap between a measured and the certified ratio for a sample's own
signal to count as a spike; background alone gives ratios far from the certified one."""

DEFAULTS = {
    "method": "none",
    "mode": "spike_then_standards",
    "ref_num": "",
    "ref_den": "",
    "certified": 0.0,
    "typed": 0.0,
    "standards": [],
    "skip": [],
    "resolved": {},
    "groups": {},
    "plot": {},
}
"""A setup with nothing chosen yet."""


def setup_of(cfg: dict | None) -> dict:
    """The mass-bias setup stored in a node config, with every key filled in."""
    out = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
           for k, v in DEFAULTS.items()}
    out.update((cfg or {}).get("mass_bias") or {})
    return out


def is_active(setup: dict | None) -> bool:
    """Whether the setup corrects anything: the exponential law with a complete reference."""
    if not setup or setup.get("method") != "exponential":
        return False
    try:
        certified = float(setup.get("certified") or 0)
    except (TypeError, ValueError):
        return False
    return bool(setup.get("ref_num")) and bool(setup.get("ref_den")) and certified > 0


def mean_ratio(means: dict | None, num: str, den: str) -> float | None:
    """Ratio of two mean signals, or ``None`` when either is missing or not positive."""
    means = means or {}
    a, b = means.get(num), means.get(den)
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(a) and math.isfinite(b)) or a <= 0 or b <= 0:
        return None
    return a / b


def plausible(measured: float | None, certified: float) -> bool:
    """Whether a measured reference ratio is close enough to the certified one to be a spike."""
    if measured is None or certified <= 0:
        return False
    return abs(measured / certified - 1.0) <= SPIKE_TOLERANCE


def seconds(value) -> float | None:
    """An analysis time as seconds, from a number, a datetime, an ISO text or a
    ``{raw, date, time}`` entry of ``sample_analysis_dates``."""
    if value is None:
        return None
    if isinstance(value, dict):
        value = value.get("raw") or " ".join(
            str(value.get(k) or "") for k in ("date", "time")).strip()
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, datetime):
        return value.timestamp()
    text = str(value).strip()
    if not text or text == "Unknown":
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _entry(measured, kind: str, text: str) -> dict:
    return {"measured": measured, "kind": kind, "text": text}


def _between(t: float | None, standards: list[tuple[str, float | None, float]]) -> dict | None:
    """The reference of a sample from the standards around its analysis time."""
    timed = sorted((ts, name, r) for name, ts, r in standards if ts is not None)
    if t is None or not timed:
        if not standards:
            return None
        mean = sum(r for _n, _t, r in standards) / len(standards)
        names = ", ".join(n for n, _t, _r in standards)
        why = "no analysis time" if t is None else "standards have no analysis time"
        return _entry(mean, "standards", f"mean of {names} ({why})")
    before = [s for s in timed if s[0] <= t]
    after = [s for s in timed if s[0] >= t]
    if before and after:
        (t0, n0, r0), (t1, n1, r1) = before[-1], after[0]
        if t1 == t0 or n0 == n1:
            return _entry(r0, "standard", f"{n0}")
        w = (t - t0) / (t1 - t0)
        return _entry(r0 + w * (r1 - r0), "between", f"between {n0} and {n1}")
    t0, n0, r0 = before[-1] if before else after[0]
    return _entry(r0, "nearest", f"{n0} only ({'before' if before else 'after'})")


def resolve(setup: dict, samples, means: dict, times: dict) -> dict[str, dict]:
    """The measured reference ratio of every sample, and where it comes from.

    Args:
        setup: The mass-bias setup.
        samples: Sample (replicate) names.
        means: ``{sample: {isotope label: mean signal}}``.
        times: ``{sample: analysis time}`` in anything :func:`seconds` reads.

    Returns:
        ``{sample: {measured, kind, text}}``. *kind* is ``spike``,
        ``standard``, ``between``, ``nearest``, ``standards``, ``typed`` or
        ``none``; *measured* is ``None`` for ``none``.
    """
    num, den = setup.get("ref_num", ""), setup.get("ref_den", "")
    certified = float(setup.get("certified") or 0)
    mode = setup.get("mode", "spike_then_standards")
    out: dict[str, dict] = {}
    if mode == "value":
        typed = float(setup.get("typed") or 0)
        for s in samples:
            out[s] = (_entry(typed, "typed", "typed value") if typed > 0
                      else _entry(None, "none", "no value typed"))
        return out
    standard_names = [s for s in setup.get("standards") or [] if s in set(samples)]
    standards = []
    for s in standard_names:
        r = mean_ratio(means.get(s), num, den)
        if r is not None:
            standards.append((s, seconds(times.get(s)), r))
    own = {s: r for s, _t, r in standards}
    for s in samples:
        if s in standard_names:
            out[s] = (_entry(own[s], "standard", "standard") if s in own
                      else _entry(None, "none", f"standard without {num}/{den} signal"))
            continue
        if mode in ("spike", "spike_then_standards"):
            r = mean_ratio(means.get(s), num, den)
            if plausible(r, certified):
                out[s] = _entry(r, "spike", "spike")
                continue
            if mode == "spike":
                out[s] = _entry(None, "none", "no spike found")
                continue
        found = _between(seconds(times.get(s)), standards)
        out[s] = found or _entry(None, "none", "no spike and no standard")
    return out


def factor(setup: dict, num: str, den: str, measured: float | None) -> float | None:
    """Exponential-law factor K of the ratio ``num / den`` for one measured reference."""
    if measured is None or not is_active(setup):
        return None
    from results.figure_builder.core.isotopes import exponential_factor
    return exponential_factor(num, den, setup["ref_num"], setup["ref_den"],
                              float(setup["certified"]), float(measured))


def measured_for(setup: dict, sample: str | None, members=None) -> float | None:
    """The measured reference used for a sample, or ``None`` when it is left uncorrected.

    A sample that is not resolved itself, such as a group pooling replicates,
    takes the mean over *members*, or over its members in the setup's
    ``groups``; with *sample* ``None``, the mean over every resolved sample.
    """
    resolved = setup.get("resolved") or {}
    if members is None and sample is not None:
        members = (setup.get("groups") or {}).get(sample)
    skip = set(setup.get("skip") or [])

    def used(name):
        entry = resolved.get(name) or {}
        value = entry.get("measured")
        return None if name in skip or value is None else float(value)

    if sample is not None and sample in resolved:
        return used(sample)
    names = list(members) if members is not None else (list(resolved) if sample is None else [])
    values = [v for v in (used(n) for n in names) if v is not None]
    return sum(values) / len(values) if values else None


def legacy_config(setup: dict, sample: str | None, members=None) -> dict:
    """The node's older per-sample correction keys for one sample, from the setup.

    Lets the reference lines and the counting band, which read those keys,
    use the setup's correction.
    """
    measured = measured_for(setup, sample, members)
    if measured is None or not is_active(setup):
        return {"correction_method": "None"}
    return {
        "correction_method": "Exponential Law (instrumental mass fractionation)",
        "ref_isotope_num": setup["ref_num"],
        "ref_isotope_den": setup["ref_den"],
        "ref_certified_ratio": float(setup["certified"]),
        "ref_measured_ratio": float(measured),
    }
