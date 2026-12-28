"""The figures about elements that go together: a pair, an interference, all pairs, the network."""

from __future__ import annotations

import math

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import (
    FigureContext,
    amount_label,
    amount_of,
    expression_of,
    quantity_name,
    unit_of,
)
from results.insights.figures.panels import (
    coincidence_sentence,
    detail_of,
    figure_panel,
    histogram_panel,
    with_and_without,
)
from results.insights.figures.particles import composition_story
from results.insights.figures.ratios import size_is_circular, where_most


def interference_story(s, ctx):
    parent, child = s.elements[0], s.elements[1]
    species = detail_of(s, "Likely species", f"an ion of {parent}")
    ratio = detail_of(s, "Median suspect/parent")
    spread = detail_of(s, "Spread of the ratio")
    slope = detail_of(s, "Slope on log axes")
    measured = ""
    if ctx.table is not None:
        r = ev.values(ctx.table, f"{child} / {parent}", f"{child} > 0 and {parent} > 0")
        n_parent = ev.values(ctx.table, parent).size
        if r.size >= 10:
            q1, med, q3 = np.percentile(r, [25, 50, 75])
            rcv = (q3 - q1) / (1.349 * med) if med > 0 else math.nan
            measured = (f" Measured: median {med:.3g}, interquartile range {q1:.3g}–{q3:.3g}, over "
                        f"{r.size:,} particles ({r.size / max(n_parent, 1):.0%} of the {parent} "
                        "particles).")
            ctx.checks.add(bool(rcv < 0.5), f"the {child}/{parent} share is "
                                            + ("fixed" if rcv < 0.5 else "variable")
                                            + f" (robust spread {rcv:.0%})"
                                            + (", as an interference gives" if rcv < 0.5 else
                                               ", more like a separate element"))
    return [
        (figure_panel("scatter", f"{child} against {parent}", x=parent, y=child, log_x=True,
                      log_y=True, show_fit=True, marker_size=10),
         f"Every particle with {child} also carries {parent}, and the two rise together"
         + (f" with a slope of {slope} on log axes" if slope and slope != "n/a" else "")
         + f", as expected when the {child} signal is made from {parent} in the plasma."),
        (figure_panel("histogram", f"{child}/{parent} in each particle", value=f"{child} / {parent}",
                      bins=40, x_label=f"{child}/{parent}"),
         f"The {child}/{parent} ratio of each particle stays near {ratio or 'one value'}"
         + (f" (spread {spread})" if spread else "")
         + "; a separate element would vary from particle to particle instead of keeping "
           "a fixed share." + measured),
        (figure_panel("histogram", f"{parent} with and without {child}", value=parent, log_x=True,
                      bins=40, x_label=f"{parent} counts", **with_and_without(parent, child)),
         f"{species} is a small fraction of {parent}, so it only clears the detection threshold "
         f"when there is a lot of {parent}: the particles with {child} should be those with the "
         f"largest {parent} signal."),
        (histogram_panel(ctx, "counts", child, f"{child} counts and detection limit"),
         f"The {child} counts against the detection limit (dashed line); in these "
         f"particles {child} is best read as {species}, not as a separate element."),
    ]


POPULATION_COLORS = ("#2563eb", "#7c3aed")
"""Colours of the low- and high-ratio populations when a ratio falls into two."""


def _populations(ratio: str, both: str, a: str, b: str, peaks: dict) -> dict:
    """Grouping rules splitting particles at the valley between two ratio peaks.

    Each rule is named after its population's centre, so the legend reads
    as the two kinds of particle rather than as a threshold.
    """
    cut = f"{peaks['split']:.6g}"
    r1, r2 = peaks["centres"]
    return {"group_by": "rules", "show_other": False, "rules": [
        {"name": f"{a}/{b} near {r1:.3g}", "when": f"{both} and {ratio} < {cut}",
         "color": POPULATION_COLORS[0]},
        {"name": f"{a}/{b} near {r2:.3g}", "when": f"{both} and {ratio} >= {cut}",
         "color": POPULATION_COLORS[1]},
    ]}


def _population_fits(ctx: FigureContext, xa: str, xb: str, ratio: str, both: str,
                     peaks: dict, a: str, b: str) -> str:
    """Measured sentence giving each population's own slope and rank correlation."""
    cut = peaks["split"]
    parts = []
    for name, rule in ((f"near {peaks['centres'][0]:.3g}", f"{both} and {ratio} < {cut:.6g}"),
                       (f"near {peaks['centres'][1]:.3g}", f"{both} and {ratio} >= {cut:.6g}")):
        x, y = ev.values(ctx.table, xb, rule), ev.values(ctx.table, xa, rule)
        n = min(x.size, y.size)
        if n < 10:
            continue
        x, y = x[:n], y[:n]
        ok = (x > 0) & (y > 0)
        if int(ok.sum()) < 10:
            continue
        slope = float(np.polyfit(np.log10(x[ok]), np.log10(y[ok]), 1)[0])
        rho, _p, k = ev.spearman(x[ok], y[ok])
        parts.append(f"{a}/{b} {name}: slope {slope:.2f}, ρ = {rho:+.2f} ({k:,} particles)")
    return (" Measured within each population: " + "; ".join(parts) + ".") if parts else ""


def correlation_story(s, ctx):
    a, b = s.elements[0], s.elements[1]
    rho = detail_of(s, "Rank correlation (ρ)")
    rho_p = detail_of(s, "Proportionality (ρp)")
    xa, xb = amount_of(ctx, a), amount_of(ctx, b)
    name = quantity_name(unit_of(ctx))
    both = f"{a} > 0 and {b} > 0"
    ratio = f"{xa} / {xb}"
    holds = slope = peaks_text = spread = ""
    lines = "median"
    marks = {}
    peaks = None
    if ctx.table is not None:
        bounds = ev.slope_bounds(ctx.table, xb, xa, both)
        if bounds is not None:
            lo, hi, _n = bounds
            slope = (f" Measured: the slope lies between {lo:.2f} and {hi:.2f}; "
                     + ("1 lies inside, so a fixed ratio is not ruled out." if lo <= 1 <= hi else
                        f"1 lies outside, so {a} is not simply proportional to {b}."))
        peaks = ev.ratio_peaks(ev.values(ctx.table, ratio, both))
        if peaks is not None:
            r1, r2 = peaks["centres"]
            if peaks["two"]:
                peaks_text = (f" Measured: two populations, near {a}/{b} = {r1:.3g} "
                              f"({ev.pct(peaks['shares'][0])} of the particles) and {r2:.3g} "
                              f"({ev.pct(peaks['shares'][1])}), split at "
                              f"{peaks['split']:.3g} where the two peaks meet.")
                ctx.checks.add(False, f"the {a}/{b} ratio falls into two populations, near "
                                      f"{r1:.3g} and {r2:.3g}, so one line and one ρ over all "
                                      "particles describe neither")
            else:
                med = float(np.median(ev.values(ctx.table, ratio, both)))
                peaks_text = f" Measured: one population, median {a}/{b} = {med:.3g}."
                ctx.checks.add(True, f"the {a}/{b} ratio forms one population (median {med:.3g})")
        if peaks is not None and peaks["two"]:
            slope = _population_fits(ctx, xa, xb, ratio, both, peaks, a, b)
        circular = size_is_circular(ctx, xa, xb, both)
        rows = [r for r in ev.size_holds(ctx.table, xb, xa, both) if r[2] >= 10]
        if rows:
            holds = (" Measured within each size class: "
                     + "; ".join(f"{n} ρ = {r:+.2f} ({k:,})" for n, r, k in rows) + ".")
            if circular is not None:
                holds += (f" {a} and {b} make up most of each particle's amount (median "
                          f"{circular:.0%}), so a size class is a band across this plot and its "
                          "fit is flattened by the slicing itself; it is not used as a check.")
            else:
                same_sign = all(np.sign(r) == np.sign(rows[0][1]) and abs(r) >= 0.2
                                for _n, r, _k in rows)
                ctx.checks.add(same_sign, "the correlation "
                               + ("holds within every size class" if same_sign else
                                  "weakens within size classes, so particle size may drive it"))
        if "counts" in ctx.quantities and not (peaks and peaks["two"]):
            st = ev.ratio_spread(ctx.table, a, b, both)
            if st is not None:
                spread = (f" Measured: {ev.pct(st['inside'])} of particles inside the band, "
                          f"excess scatter {st['excess']:.2f}: "
                          + ("the spread is what counting alone gives, so the particles share "
                             "one composition." if st["excess"] <= ev.EXCESS_OK else
                             "more than counting alone gives, so the composition itself "
                             "varies from particle to particle."))
    two = bool(peaks and peaks["two"])
    if two:
        return _two_populations(ctx, a, b, xa, xb, name, both, ratio, peaks, rho_p,
                                slope + coincidence_sentence(ctx, a, b), peaks_text, holds)
    story = [
        (figure_panel("scatter", f"{a} against {b}", x=xb, y=xa, log_x=True, log_y=True,
                      fit_range=True, ratio_lines=lines, ratio_lines_label=f"{a}/{b}",
                      x_label=amount_label(ctx, b), y_label=amount_label(ctx, a), marker_size=10,
                      alpha=0.5),
         f"In particles carrying both, {a} rises with {b}" + (f" (ρ = {rho})" if rho else "")
         + ". The shaded wedge is the range the slope can lie in: its flatter edge is the "
           f"usual fit, which noise in {b} flattens, and its steeper edge the fit the other "
           "way round. Each dashed line is a fixed ratio, a slope of 1 on these axes."
         + slope + coincidence_sentence(ctx, a, b)),
        (figure_panel("histogram", f"{a}/{b} in each particle", value=ratio, log_x=True,
                      bins=60, filter=both, x_label=f"{a}/{b} ({name})", **marks),
         "The ratio of each particle. One peak means one kind of particle; two peaks mean two "
         "kinds, each with its own ratio, which a single fit line would run between."
         + peaks_text),
    ]
    if spread:
        story.append((
            figure_panel("scatter", f"{a}/{b} against {b} signal", x=b, y=f"{a} / {b}", log_x=True,
                         log_y=True, trend="median", poisson_band=2.0, filter=both,
                         x_label=f"{b} counts", y_label=f"{a}/{b} (counts)", marker_size=10),
            f"Each particle's {a}/{b} in counts against its {b} counts. The shaded band is the "
            "mean ratio ± 2σ that counting statistics alone would give, so it narrows as the "
            "signal grows; the solid line is the running median." + spread))
    story += [
        where_most(ctx, xb, xa, both, amount_label(ctx, b), amount_label(ctx, a)),
        (figure_panel("scatter", f"{a} against {b} by particle size", x=xb, y=xa, log_x=True,
                      log_y=True, group_by="size", show_other=False, show_fit=True, fit_band=False,
                      filter=both, x_label=amount_label(ctx, b), y_label=amount_label(ctx, a),
                      marker_size=10),
         "The same particles split into small, medium and large thirds by total mass, each "
         "with its own fit; elements that only grow together with particle size correlate "
         "overall but not within a size class." + holds),
        (figure_panel("scatter", "Ratio against particle size", x=f"{xa} + {xb}", y=ratio,
                      log_x=True, log_y=True, trend="median", x_label=f"{a} + {b} {name}",
                      y_label=f"{a}/{b}", marker_size=10),
         "A flat ratio means a fixed composition; a ratio that changes with size means the "
         "two only grow together"
         + (f" (proportionality ρp = {rho_p})" if rho_p and rho_p != "n/a" else "") + "."),
    ]
    return story


def _two_populations(ctx, a, b, xa, xb, name, both, ratio, peaks, rho_p, fits, peaks_text,
                     holds):
    """The correlation story when the ratio falls into two populations.

    The particles are split at the valley between the two ratio peaks and
    each population keeps one colour through the figure: in the ratio
    histogram, in the cloud with its own fit line, slope and ρ, and in the
    ratio against particle size with its own running median. A single fit,
    its slope wedge and fixed-ratio lines would run between the two and
    describe neither, so they are left out. With several samples the
    histogram overlays the samples instead and marks the split.
    """
    pops = _populations(ratio, both, a, b, peaks)
    cut = f"{peaks['split']:.6g}"
    if ctx.multi_sample:
        hist = figure_panel("histogram", f"{a}/{b} in each particle", value=ratio, log_x=True,
                            bins=60, filter=both, x_label=f"{a}/{b} ({name})", vlines=cut)
        hist_caption = ("The ratio of each particle. One peak means one kind of particle; two "
                        "peaks mean two kinds, each with its own ratio. The dashed line marks "
                        "where the two populations are split for the other panels.")
    else:
        hist = figure_panel("histogram", f"{a}/{b} in each particle", value=ratio, log_x=True,
                            bins=60, x_label=f"{a}/{b} ({name})", mark_stats="median",
                            mark_labels=True, **pops)
        hist_caption = ("The ratio of each particle, each population in its own colour with its "
                        "median marked. One peak means one kind of particle; two peaks mean two "
                        "kinds, each with its own ratio, which a single fit line would run "
                        "between.")
    return [
        (hist, hist_caption + peaks_text),
        (figure_panel("scatter", f"{a} against {b}, by population", x=xb, y=xa, log_x=True,
                      log_y=True, show_fit=True, fit_band=False, show_rho=True,
                      x_label=amount_label(ctx, b), y_label=amount_label(ctx, a), marker_size=10,
                      alpha=0.5, **pops),
         f"In particles carrying both, {a} against {b}, each population in its own colour "
         "with its own fit line; its slope, ρ and number of particles are written on the "
         "panel. A slope of 1 on these axes is a fixed ratio." + fits),
        (figure_panel("scatter", "Ratio against particle size, by population", x=f"{xa} + {xb}",
                      y=ratio, log_x=True, log_y=True, trend="median", x_label=f"{a} + {b} {name}",
                      y_label=f"{a}/{b}", marker_size=10, alpha=0.4, **pops),
         "Each population's ratio against particle size, with its running median. A flat line "
         "means that population has a fixed composition; a line that changes with size means "
         "its two elements only grow together"
         + (f" (proportionality over all particles ρp = {rho_p})"
            if rho_p and rho_p != "n/a" else "") + "."),
        where_most(ctx, xb, xa, both, amount_label(ctx, b), amount_label(ctx, a)),
        (figure_panel("scatter", f"{a} against {b} by particle size", x=xb, y=xa, log_x=True,
                      log_y=True, group_by="size", show_other=False, show_fit=True, fit_band=False,
                      filter=both, x_label=amount_label(ctx, b), y_label=amount_label(ctx, a),
                      marker_size=10),
         "The same particles split into small, medium and large thirds by total mass, each "
         "with its own fit; elements that only grow together with particle size correlate "
         "overall but not within a size class." + holds),
    ]


def network_story(s, ctx):
    els = ", ".join(s.elements)
    quantity = {"data_type": "Element Mass (fg)"} if unit_of(ctx) == "mass" else {}
    return [
        (figure_panel("network", "Correlated elements", isotopes=els, net_r_min=0.5, log_values=True,
                      net_method="spearman", **quantity),
         "These elements form one connected group; each link is a significant correlation "
         "with |ρ| of at least 0.5."),
        (figure_panel("corr_matrix", "Correlation matrix", isotopes=els, corr_method="spearman",
                      log_values=True, **quantity),
         "The rank correlation of every pair"
         + (", on element mass." if quantity else ", on counts.")),
        (figure_panel("cooccurrence", "How often they share particles", isotopes=els),
         "Elements that also share particles likely come from one source."),
        (figure_panel("combinations", "Most common combinations", top_n=10, isotopes=els),
         "The particle types these elements form. Links are pairwise, so two elements in the "
         "group need not correlate directly."),
    ]


LINKED = 0.5
"""Rank correlation from which two elements are called linked."""


def _matrix_elements(s) -> list[str]:
    """The elements of a correlation-matrix finding, from the finding itself or its details."""
    if len(s.elements) >= 2:
        return list(s.elements)
    listed = detail_of(s, "Elements")
    return [e.strip() for e in listed.split(",") if e.strip()]


def _pair_correlations(ctx: FigureContext, els, quantity: str) -> list[tuple[str, str, float, int]]:
    """Rank correlation of every pair of *els* among the particles carrying both.

    Returns:
        ``(a, b, rho, n)`` for each pair with ten particles or more, strongest first.
    """
    rows = []
    for i, a in enumerate(els):
        for b in els[i + 1:]:
            x, y = ev._eval(ctx.table, expression_of(quantity, a)), ev._eval(ctx.table, expression_of(quantity, b))
            m = (x > 0) & (y > 0)
            rho, _p, n = ev.spearman(np.log10(x[m]), np.log10(y[m])) if m.sum() else (math.nan, 0, 0)
            if n >= 10 and math.isfinite(rho):
                rows.append((a, b, float(rho), int(n)))
    return sorted(rows, key=lambda r: -abs(r[2]))


def matrix_story(s, ctx):
    els = _matrix_elements(s)
    if len(els) < 2:
        return composition_story(s, ctx)
    listed = ", ".join(els)
    unit = unit_of(ctx)
    quantity = {"data_type": "Element Mass (fg)"} if unit == "mass" else {}
    measured = ""
    if ctx.table is not None:
        try:
            pairs = _pair_correlations(ctx, els, unit)
        except Exception:
            pairs = []
        if pairs:
            linked = [p for p in pairs if abs(p[2]) >= LINKED]
            (a, b, rho, n), (wa, wb, wrho, wn) = pairs[0], pairs[-1]
            measured = (f" Measured over all particles: {len(linked)} of {len(pairs)} pairs "
                        f"reach |ρ| ≥ {LINKED:g}; the strongest is {a} with {b} (ρ = {rho:+.2f}, "
                        f"{n:,} particles) and the weakest {wa} with {wb} (ρ = {wrho:+.2f}, "
                        f"{wn:,}).")
            ctx.checks.add(len(linked) == len(pairs),
                           (f"every pair of the {len(els)} elements is linked (|ρ| ≥ {LINKED:g})"
                            if len(linked) == len(pairs) else
                            f"{len(pairs) - len(linked)} of {len(pairs)} pairs stay below "
                            f"|ρ| = {LINKED:g}, so the elements do not all move as one block"))
            few = [p for p in pairs if p[3] < 100]
            ctx.checks.add(not few,
                           ("every correlation rests on 100 particles or more" if not few else
                            "; ".join(f"{x} with {y} rests on {k} particles" for x, y, _r, k in few[:3])
                            + ", so those correlations are loosely known"))
    return [
        (figure_panel("corr_matrix", "Correlation matrix", isotopes=listed, corr_method="spearman",
                      log_values=True, **quantity),
         "The rank correlation of every pair, among the particles carrying both"
         + (", on element mass." if quantity else ", on counts.")
         + " A block of high values is a set of elements that rise and fall together."
         + measured),
        (figure_panel("network", "Which elements are linked", isotopes=listed, net_r_min=LINKED,
                      log_values=True, net_method="spearman", **quantity),
         f"The same correlations as links: a line joins two elements whose |ρ| reaches {LINKED:g}, "
         "thicker for a stronger link, and a node grows with the element's summed amount."),
        (figure_panel("cooccurrence", "How often they share particles", isotopes=listed),
         "The share of all particles carrying both elements of a pair. A high correlation "
         "between two elements that rarely share particles rests on few particles."),
        (figure_panel("composition", "Average composition", isotopes=listed, other_pct=1.0, **quantity),
         "The average make-up of the particles, counting only these elements."),
        (figure_panel("combinations", "Most common combinations", top_n=10, isotopes=listed),
         "The particle types these elements form, each defined by which of them are detected."),
    ]
