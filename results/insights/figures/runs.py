"""Short figures about the runs: what changes during a run, from the first run to the last, and runs that do not agree."""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
from scipy import stats

from results.figure_builder.core.ordering import natural_key
from results.insights.figures.context import FigureContext, expression_of, unit_of
from results.insights.figures.difference import FEWEST, element_of
from results.insights.figures.pairs import (
    SEVERAL,
    Said,
    _by_sample,
    _text,
    _unit_text,
    _where,
    number,
    percent,
)
from results.insights.figures.short import (
    BLUE,
    GREY,
    MOST_NAMED,
    PLAIN,
    WITH_LEGEND,
    between,
    listed,
    short_page,
)
from results.insights.figures.view import View, view_of_table

FEWEST_RUNS = 5
"""Runs of a sample that are needed to see a change from the first to the last."""

CLEAR_ORDER = 4.0
"""How many standard errors away from no order the runs have to be. Every isotope is tried, so 2 would not be enough."""

SMALLEST_FOLD = 1.2
"""Smallest factor between the first and the last runs that is reported."""

ENDS = 3
"""The first and the last runs are a third of all runs, at most this many."""

MOST_RUNS = 12
"""With more runs than this, only the first and the last ones are drawn one by one."""


@dataclass(frozen=True)
class Order(Said):
    """An isotope that is found more or less often from run to run.

    Attributes:
        ends (int): How many runs are taken together at the start and at the end.
    """

    ends: int = 1


def in_order(view: View, name) -> list:
    """The runs of a sample from the first to the last, as ``(name, particles)``."""
    return sorted(zip(view.run_names[name], view.runs[name]), key=lambda run: natural_key(run[0]))


def run_rule(names) -> str:
    """The Figure Builder rule for the particles of some runs."""
    return " or ".join(f"replicate == {json.dumps(name)}" for name in names)


def along_runs(view: View, isotope) -> Order | None:
    """Whether an isotope is found more or less often from the first run of the samples to the last.

    Args:
        view: The particles.
        isotope: Such as ``"209Bi"``.

    Returns:
        What was found, or None when the runs have no clear order, or when samples have fewer than
        :data:`FEWEST_RUNS` runs.
    """
    has, rows = view.has(isotope), {}
    for name in view.samples:
        shares = [100.0 * has[run].mean() for _called, run in in_order(view, name) if run.sum() >= FEWEST]
        if len(shares) >= FEWEST_RUNS:
            rows[name] = np.array(shares)
    rows = {name: shares for name, shares in rows.items() if np.ptp(shares) > 0}
    if not rows:
        return None
    steps = {name: float(stats.spearmanr(np.arange(len(shares)), shares)[0]) for name, shares in rows.items()}
    clear = sum(steps.values()) / np.sqrt(sum(1 / (len(shares) - 1) for shares in rows.values()))
    exact = len(rows) == 1 and stats.spearmanr(np.arange(len(shares := next(iter(rows.values())))), shares)[1] < 1e-3
    if abs(clear) < CLEAR_ORDER and not exact:
        return None
    same_way = [name for name, step in steps.items() if step * clear > 0.3 * abs(clear)]
    if len(same_way) < 0.75 * len(rows):
        return None
    ends = max(1, min(ENDS, min(map(len, rows.values())) // 3))
    first, last = ([float(rows[name][part].mean()) for name in same_way] for part in (slice(0, ends), slice(-ends, None)))
    start, end = float(np.mean(first)), float(np.mean(last))
    if max(start, end) < SMALLEST_FOLD * min(start, end) or max(start, end) < 1:
        return None
    words = "first run" if ends == 1 else f"first {ends} runs", "last run" if ends == 1 else f"last {ends} runs"
    return Order(f"{isotope} is found {'less' if end < start else 'more'} often from the first run to the last"
                 f"{_where(same_way, rows, view)}",
                 f"{percent(start)}% of the particles have it in the {words[0]}, {percent(end)}% in the {words[1]}. The runs are "
                 "repeats of one sample, so this comes from the measurement: a rest from before, or particles that settle.",
                 tuple(same_way) if len(same_way) < len(view.samples) else (), ends=ends)


def order_figure(s, ctx: FigureContext) -> dict | None:
    """How often the isotope is found in each run, and in the first and the last runs of each sample."""
    if ctx.table is None or not s.elements or s.elements[0] not in ctx.table.labels:
        return None
    view, isotope = view_of_table(ctx), s.elements[0]
    said = along_runs(view, isotope)
    if not said:
        return None
    names = [name for name in view.samples if len(view.runs[name]) >= FEWEST_RUNS]
    runs = {name: [called for called, _mine in in_order(view, name)] for name in names}
    count = min(max(map(len, runs.values())), MOST_RUNS)
    rules = [{"name": str(place + 1), "when": run_rule(runs[name][place] for name in names if place < len(runs[name])),
              "color": BLUE} for place in range(count)]
    each = {"kind": "bar", "title": f"Particles with {isotope} in each run", "value": isotope, "agg": "detect_pct",
            "group_by": "rules", "rules": rules, "show_other": False, "error": "ci95", "edge_width": 0, "x_label": "Run",
            "y_label": "% of the particles" + (" (all samples)" if len(names) > 1 else ""), "show_n": False, **PLAIN}
    ends = [run_rule(called for name in names for called in (runs[name][:said.ends] if place == 0 else runs[name][-said.ends:]))
            for place in (0, 1)]
    shares = [f"100 * ({isotope} > 0) * ({rule}) / ({rule})" for rule in ends]
    label = "run" if said.ends == 1 else f"{said.ends} runs"
    first_last = {"kind": "bar", "title": "The first and the last runs", "value": ", ".join(shares), "agg": "mean", "error": "none",
                  "drop_zeros": False, "item_labels": {shares[0]: f"first {label}", shares[1]: f"last {label}"},
                  "item_colors": {shares[0]: BLUE, shares[1]: GREY}, "edge_width": 0, "y_label": f"% of the particles with {isotope}",
                  **_by_sample(names, ()), **WITH_LEGEND, "xtick_rotation": 30 if len(names) > 4 else 0}
    return short_page([each, first_last] if len(names) > 1 or count >= MOST_RUNS else [each], _text(said), ctx)


def _run_colors(names) -> list:
    """One rule for each run, each with a colour of its own."""
    return [{"name": name, "when": run_rule([name]), "color": color} for name, color in zip(names, SEVERAL)]


def rate_said(runs) -> Said | None:
    """What is said about runs in which the particles do not arrive steadily.

    Args:
        runs (dict[str, tuple[str, float]]): Run -> ``("falls", 1.8)``, ``("rises", 1.5)`` or ``("bursts", 12.0)``.
    """
    changed = {name: found for name, found in runs.items() if found[0] != "bursts"}
    if changed:
        ways = {found[0] for found in changed.values()}
        size = between([found[1] for found in changed.values()], number)
        return Said(f"The particle rate {ways.pop() if len(ways) == 1 else 'changes'} during {_runs(changed)}",
                    f"From start to end by {size} times. Check the uptake and the nebuliser: numbers per volume from "
                    f"{'this run' if len(changed) == 1 else 'these runs'} are not sure.")
    if runs:
        size = between([found[1] for found in runs.values()], number)
        return Said(f"Particles arrive in bursts in {_runs(runs)}",
                    f"The number per second varies {size} times more than for a steady stream. In a burst, two particles are "
                    "easily counted as one.")
    return None


def _runs(names) -> str:
    names = list(names)
    return listed(names) if len(names) <= 3 else f"{len(names)} runs"


def rate_figure(s, ctx: FigureContext) -> dict | None:
    """The particles per second of the worst runs, and how they add up."""
    runs = (s.facts or {}).get("runs") or {}
    said = rate_said(runs)
    known = _known_runs(ctx, runs)
    if not said or not known:
        return None
    worst = sorted(known, key=lambda name: -runs[name][1])[:len(SEVERAL)]
    look = {"group_by": "rules", "rules": _run_colors(worst), "show_other": False, **WITH_LEGEND, "legend_cols": 1}
    return short_page([
        {"kind": "timeline", "title": "Particles per second", "time_mode": "rate", "bins": 40, "y_label": "Particles per second", **look},
        {"kind": "timeline", "title": "Added up (a straight line is steady)", "time_mode": "cumulative", "bins": 60,
         "y_label": "Particles so far", **look}], _text(said), ctx)


def _known_runs(ctx, names) -> list:
    """The runs that are in the particles of the figure."""
    there = set() if ctx.table is None else set(map(str, np.unique(ctx.table.column("replicate"))))
    return [name for name in names if str(name) in there]


def signal_said(run, isotopes) -> Said | None:
    """What is said about signals that change during a run.

    Args:
        run: The name of the run.
        isotopes (dict[str, float]): Isotope -> signal at the end divided by that at the start.
    """
    if not isotopes:
        return None
    names = list(isotopes)
    ways = {"rises" if fold > 1 else "falls" for fold in isotopes.values()}
    sizes = between([max(fold, 1 / fold) for fold in isotopes.values()], number)
    if len({element_of(name) for name in names}) > 1:
        several = f"{len(names)} isotopes" if len(names) > 3 else listed(names)
        way = ways.pop() if len(ways) == 1 else "changes"
        return Said(f"The signal of {several} {way} during {run}",
                    f"From start to end {sizes} times. Several elements change together, so it is the sensitivity of the "
                    "instrument, not the particles." if way != "changes" else f"From start to end {sizes} times, not all in the same way.")
    return Said(f"The {names[0]} signal {ways.pop()} during {run}",
                f"From start to end {sizes} times. The other elements stay the same, so the particles themselves change.")


def signal_figure(s, ctx: FigureContext) -> dict | None:
    """The signal of the isotope that changes most over the run, and that of another element."""
    facts = s.facts or {}
    run, isotopes = facts.get("run"), facts.get("isotopes") or {}
    said = signal_said(run, isotopes)
    if not said or not _known_runs(ctx, [run]):
        return None
    lead = max(isotopes, key=lambda name: abs(np.log(isotopes[name])))
    mine = ctx.table.column("replicate") == run
    others = [name for name in ctx.table.labels if element_of(name) != element_of(lead)]
    counts = {name: int((np.nan_to_num(ctx.table.column(name))[mine] > 0).sum()) for name in others}
    second = next((name for name in isotopes if name in counts), None) or (max(counts, key=counts.get) if counts else None)
    look = {"kind": "timeline", "time_mode": "signal", "log_y": True, "bins": 12, "marker_size": 8, "alpha": 0.45,
            "filter": run_rule([run]), **PLAIN}
    panels = [{**look, "title": f"{lead} over the run", "value": f"counts:{lead}", "y_label": f"{lead} (counts)", "color": BLUE}]
    if second:
        panels.append({**look, "title": f"{second} over the same run", "value": f"counts:{second}", "y_label": f"{second} (counts)",
                       "color": BLUE if second in isotopes else "#8b95a1"})
    return short_page(panels, _text(said), ctx)


def odd_said(sample, runs, odd, gaps) -> Said:
    """What is said about a run that is not like the other runs of its sample.

    Args:
        sample: The name of the sample.
        runs: The names of all its runs.
        odd: The run, or None when there are only two and nobody can say which one is wrong.
        gaps: ``(quantity, distance)`` in words, such as ``("60Ni signal", "2.1 times")``, the largest first.
    """
    what = "; ".join(f"{quantity} {size}" for quantity, size in gaps[:3])
    if odd is None:
        return Said(f"The two runs of {sample} do not agree", f"They differ in: {what}. A third run would show which one is wrong.", tuple(runs))
    return Said(f"{odd} is not like the other runs of {sample}",
                f"It differs in: {what}. The other {len(runs) - 1} agree with each other. Check it before it is used with them.", (odd,))


def odd_figure(s, ctx: FigureContext) -> dict | None:
    """The quantities in which a run differs, for each run of its sample."""
    facts = s.facts or {}
    runs = _known_runs(ctx, facts.get("runs") or ())
    if len(runs) < 2:
        return None
    said = odd_said(facts["sample"], facts["runs"], facts.get("odd"), facts["gaps"])
    rules = [{"name": name, "when": run_rule([name]), "color": BLUE if name in said.blue else GREY} for name in runs]
    look = {"group_by": "rules", "rules": rules, "show_other": False, "show_n": False, **PLAIN,
            "xtick_rotation": 30 if len(runs) > 4 else 0}
    unit, panels = unit_of(ctx), []
    for quantity, _size in facts["gaps"]:
        isotope, _space, kind = quantity.partition(" ")
        if isotope not in ctx.table.labels:
            panels.append({"kind": "timeline", "title": "Particles added up over the run", "time_mode": "cumulative", "bins": 60,
                           "y_label": "Particles so far", **{**look, **WITH_LEGEND, "legend_cols": 1}})
        elif kind == "signal":
            panels.append({"kind": "box", "title": f"How much {isotope} is in one particle?", "value": expression_of(unit, isotope),
                           "log_y": True, "show_outliers": False, "y_label": f"{isotope} ({_unit_text(ctx, unit)})", **look})
        else:
            panels.append({"kind": "bar", "title": f"How many particles have {isotope}?", "value": isotope, "agg": "detect_pct",
                           "error": "ci95", "edge_width": 0, "y_label": "% of particles", **look})
        if len(panels) == 2:
            break
    return short_page(panels, _text(said), ctx)


def agree_said(samples, fold, points) -> Said:
    """What is said about samples whose runs all agree.

    Args:
        samples: The names of the samples.
        fold: The largest factor between two runs in a median signal.
        points: The largest difference between two runs in how many particles have an isotope, in percentage points.
    """
    return Said(f"The runs of {listed(samples)} agree", f"Medians are within {number(fold)} times and shares within {points:.0f} points. A larger difference "
                "between samples can be trusted.", tuple(samples))


def agree_figure(s, ctx: FigureContext) -> dict | None:
    """The share of the most frequent isotopes in every sample, with a dot for each run."""
    facts = s.facts or {}
    if ctx.table is None or not facts.get("samples"):
        return None
    said = agree_said(facts["samples"], facts["fold"], facts["points"])
    names, isotopes, seen = list(map(str, ctx.table.samples())), [], set()
    for isotope in s.elements:
        if isotope in ctx.table.labels and element_of(isotope) not in seen:
            seen.add(element_of(isotope))
            isotopes.append(isotope)
    panels = [{"kind": "bar", "title": f"How many particles have {isotope}?", "value": isotope, "agg": "detect_pct", "error": "none",
               "bar_rep_dots": True, "horizontal": len(names) <= MOST_NAMED, "edge_width": 0,
               "y_label": "% of particles (a dot is one run)", **_by_sample(names, names), "group_labels": {}} for isotope in isotopes[:2]]
    return short_page(panels, _text(said), ctx) if panels else None
