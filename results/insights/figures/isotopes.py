"""The figures about isotope ratios."""

from __future__ import annotations

import math

import numpy as np

from results.insights import evidence as ev
from results.insights.figures.context import (
    amount_label,
    amount_of,
    quantity_name,
    unit_of,
)
from results.insights.figures.group_rows import MAX_SPLIT_GROUPS
from results.insights.figures.isotope_panels import (
    band_sentence,
    bias_factor,
    bias_sentence,
    cut_line,
    cut_line_sentence,
    cut_sentence,
    drift_check,
    estimate_panel,
    natural_check,
    pooled_rules,
    ratio_expression,
    ratio_label,
    ratio_lines,
    ratio_signal_panel,
    spread_sentence,
    three_isotope,
    upper_cut,
    used_particles,
)
from results.insights.figures.panels import (
    detail_of,
    figure_panel,
    histogram_panel,
    significance_sentence,
    significance_settings,
    with_and_without,
)


def isotope_pair_story(s, ctx, natural=None):
    num, den = s.elements[0], s.elements[1]
    ratio = ratio_expression(ctx, num, den)
    name = ratio_label(ctx, num, den)
    used = used_particles(s, num, den)
    median = detail_of(s, "Median") or detail_of(s, "Measured median")
    found = (f"The {num}/{den} ratio of each particle; the card's median is {median}"
             + (f", against {natural:.4g} for natural abundance (line)" if natural else "")
             + ".")
    if s.explain_key == "isotope_two":
        found = (f"The {num}/{den} ratio of each particle falls into two groups, near "
                 f"{detail_of(s, 'Lower population')} and {detail_of(s, 'Upper population')}, "
                 "so the sample holds two kinds of particles with different isotope "
                 "signatures.")
    if ctx.table is not None:
        k = bias_factor(ctx, num, den) or 1.0
        st = ev.ratio_spread(ctx.table, num, den, used, k)
        if st is not None:
            v = ev.values(ctx.table, ratio, used)
            m, lo, hi = ev.median_ci(v)
            found += (f" Measured on the {st['n']:,} particles shown: median {m:.4g} "
                      f"(95% CI {ev.fmt(lo, 4)}–{ev.fmt(hi, 4)}).")
            try:
                from results.figure_builder.charts.estimate import group_estimate
                from results.figure_builder.core.estimates import fmt_pm
                keep = ev.mask(ctx.table, used) & (ev._eval(ctx.table, ratio) > 0)
                whole = group_estimate(ctx.table, ratio, keep)
            except Exception:
                whole = None
            if whole is not None:
                found += (f" The ratio of the summed counts, which large particles decide, is "
                          f"{fmt_pm(whole.value, whole.half)} (95% interval).")
    story = [
        (figure_panel("histogram", f"{num}/{den} in each particle", value=ratio, bins=50,
                      filter=used, x_label=name, **ratio_lines(natural, "x")),
         found + cut_sentence(s) + bias_sentence(ctx, num, den, natural)),
        (ratio_signal_panel(ctx, num, den, f"{num}/{den} against {den} signal", natural,
                            filter=f"{num} > 0 and {den} > 0", **cut_line(s, den)),
         f"Every particle carrying both isotopes, its {num}/{den} ratio against its {den} counts."
         + band_sentence(den, natural) + cut_line_sentence(s, den)
         + spread_sentence(ctx, s, num, den) + drift_check(ctx, s, num, den)),
    ]
    three = three_isotope(ctx, s, num, den, **({"group_by": "sample"} if ctx.multi_sample else {}))
    if three:
        story.append(three)
    story.append((histogram_panel(ctx, "counts", den, f"{den} counts and detection limit"),
                  f"{den} counts against the detection limit (dashed line): the closer most "
                  "particles sit to it, the wider their ratios scatter."))
    if ctx.multi_sample:
        panel, caption = estimate_panel(ctx, s, num, den, natural)
        story.insert(1, (panel, caption + " A sample far from the others should be looked at "
                                          "before the samples are pooled."))
    natural_check(ctx, s, num, den, natural)
    return story


def isotope_track_story(s, ctx, natural=None):
    num, den, other = s.elements[0], s.elements[1], s.elements[2]
    ratio = ratio_expression(ctx, num, den)
    name = ratio_label(ctx, num, den)
    rho = detail_of(s, "Rank correlation (ρ)")
    split = with_and_without(num, other)
    with_text = ""
    if ctx.table is not None:
        a = ev.values(ctx.table, ratio, used_particles(s, num, den, f"{other} > 0"))
        b = ev.values(ctx.table, ratio, used_particles(s, num, den, f"{other} == 0"))
        if a.size >= 5 and b.size >= 5:
            fold, lo, hi = ev.fold_ci(a, b)
            with_text = (f" Measured: median {np.median(a):.4g} with {other} ({a.size:,} particles) "
                         f"against {np.median(b):.4g} without ({b.size:,}), a {fold - 1:+.1%} "
                         f"difference (95% CI {ev.fmt((lo - 1) * 100, 2)}% to "
                         f"{ev.fmt((hi - 1) * 100, 2)}%).")
            ctx.checks.add(bool(np.isfinite(lo) and (lo > 1 or hi < 1)),
                           f"ratio with and without {other} "
                           + ("differs beyond its 95% interval" if np.isfinite(lo) and (lo > 1 or hi < 1)
                              else "overlaps within its 95% interval"))
            sig_a = ev.values(ctx.table, den, used_particles(s, num, den, f"{other} > 0"))
            sig_b = ev.values(ctx.table, den, used_particles(s, num, den, f"{other} == 0"))
            if sig_a.size and sig_b.size:
                size_ratio = float(np.median(sig_a) / np.median(sig_b))
                same = 0.67 <= size_ratio <= 1.5
                ctx.checks.add(same, f"particles with {other} carry "
                                     + (f"a similar {den} signal ({size_ratio:.2f}×)" if same else
                                        f"{size_ratio:.2f}× the {den} signal, so counting noise "
                                        "differs between the two groups"))
    return [
        (figure_panel("scatter", f"{num}/{den} against {other}", x=amount_of(ctx, other), y=ratio,
                      log_x=True, trend="median", natural_line=bool(natural),
                      filter=used_particles(s, num, den, f"{other} > 0"), marker_size=10,
                      x_label=amount_label(ctx, other), y_label=name),
         f"In particles carrying {other}, a different element, the {num}/{den} isotope ratio "
         f"changes with the amount of {other}" + (f" (ρ = {rho})" if rho else "")
         + "; the solid line is the running median"
         + (" and the dash-dot line the natural ratio." if natural else ".")
         + cut_sentence(s) + bias_sentence(ctx, num, den, natural)),
        (figure_panel("box", f"{num}/{den} with and without {other}", value=ratio,
                      filter=used_particles(s, num, den), y_label=name, **split,
                      **ratio_lines(natural, "y"), **significance_settings(2, log_values=False)),
         f"The ratio in particles with and without {other}."
         + significance_sentence(2, "ratios", log_values=False) + with_text),
        (ratio_signal_panel(ctx, num, den, f"{num}/{den} against {den} signal, with and without {other}",
                            natural, filter=f"{num} > 0 and {den} > 0", **split),
         f"The same ratio against the {den} signal, coloured by whether the particle carries "
         f"{other}." + band_sentence(den, natural, grouped=True)
         + f" Medians that run apart at the same signal mean the two kinds of particles differ "
           f"in isotope signature; if the {other} particles only sit at a different signal "
           "inside one shared band, the trend comes from particle size and counting statistics "
           f"rather than from {other}."),
        (histogram_panel(ctx, unit_of(ctx), other,
                         f"{other} {quantity_name(unit_of(ctx))} and detection limit"),
         f"Particles whose {other} is below its detection limit (dashed line) are counted "
         "as without it, so the two groups overlap a little."),
    ]


def isotope_groups_story(s, ctx, natural=None):
    num, den = s.elements[0], s.elements[1]
    ratio = ratio_expression(ctx, num, den)
    name = ratio_label(ctx, num, den)
    used = used_particles(s, num, den)
    diff = detail_of(s, "Difference")
    spread = detail_of(s, "Scatter of one replicate") or detail_of(s, "Spread between replicates")
    measured = ""
    if ctx.table is not None:
        meds = ev.replicate_medians(ctx.table, ratio, used)
        listed = [f"{smp}: {np.median(m):.4g}" + (f" ({len(m)} replicates, {min(m):.4g}–{max(m):.4g})"
                                                   if len(m) > 1 else "")
                  for smp, m in meds.items() if m]
        if listed:
            measured = " Measured medians: " + "; ".join(listed) + "."
        p, method = ev.replicate_test(meds, log=False)
        if p is not None:
            ctx.checks.add(p < 0.05, f"{method}: {ev.p_text(p)}")
        else:
            ctx.checks.add(None, "samples not replicated, so the test counts particles")
    est_panel, est_caption = estimate_panel(ctx, s, num, den, natural, check=True)
    story = [
        (est_panel,
         f"The samples differ in their {num}/{den} isotope ratio"
         + (f" by {diff}" if diff else "")
         + (f", while one replicate scatters by {spread}" if spread and "%" in spread
            else "") + ". " + est_caption
         + measured.replace(" Measured medians:", " Medians of the particles' ratios:")
         + cut_sentence(s) + bias_sentence(ctx, num, den, natural)),
        (figure_panel("ecdf", f"{num}/{den} distribution by sample", value=ratio, group_by="sample",
                      filter=used, x_label=name, **ratio_lines(natural, "x")),
         "The whole distribution of the ratio in each sample; curves shifted sideways mean "
         "the difference is shared by most particles, not a few."),
        (ratio_signal_panel(ctx, num, den, f"{num}/{den} against {den} signal, by sample", natural,
                            group_by="sample", filter=used, band_shared=True),
         f"Every particle's ratio against its {den} counts, by sample."
         + band_sentence(den, natural, grouped=True) + cut_line_sentence(s, den)
         + " The difference is in isotope signature when the medians stay apart from small to "
           "large particles, not only among small, noisy ones."
         + spread_sentence(ctx, s, num, den, grouped=True)),
    ]
    three = three_isotope(ctx, s, num, den, group_by="sample")
    if three:
        story.append(three)
    story.append((histogram_panel(ctx, "counts", den, f"{den} counts by sample", group_by="sample"),
                  "Samples with very different signal ranges have different counting noise, which "
                  "matters when comparing their ratios."))
    return story


def isotope_combinations_story(s, ctx, natural=None):
    """The isotope ratio of each element combination, at the same signal and by stage."""
    num, den = s.elements[0], s.elements[1]
    facts = getattr(s, "facts", None) or {}
    rules = [dict(r) for r in facts.get("combinations") or []]
    if len(rules) < 2:
        return []
    word, words = "combination", "combinations"
    ratio = ratio_expression(ctx, num, den)
    name = ratio_label(ctx, num, den)
    used = used_particles(s, num, den)
    grouping = {"group_by": "rules", "rules": rules, "show_other": False}
    low, high = facts.get("combo_low", ""), facts.get("combo_high", "")
    gap = facts.get("combo_gap")
    major = facts.get("combo_major") or den
    names = ", ".join(r["name"] for r in rules)
    measured = ""
    if ctx.table is not None:
        try:
            rows = pooled_rules(ctx.table, ratio, used, rules)
        except Exception:
            rows = []
        if rows:
            from results.figure_builder.core.estimates import difference, fmt_pm
            measured = (" Measured: " + "; ".join(f"{n} {fmt_pm(e.value, e.half)} ({e.n:,} particles)"
                                                   for n, e in rows) + ".")
            est = dict(rows)
            if low in est and high in est:
                z, p = difference(est[high], est[low])
                if math.isfinite(z):
                    ctx.checks.add(p < 0.05 and est[high].value > est[low].value,
                                   f"pooled ratios of {high} and {low} "
                                   + ("differ" if p < 0.05 else "overlap")
                                   + f": {fmt_pm(est[high].value, est[high].half)} against "
                                     f"{fmt_pm(est[low].value, est[low].half)} ({ev.p_text(p)})")
    if gap is not None:
        ctx.checks.add(True, f"at the same {major} signal {high} sits {gap:.1%} above {low}")
    member = (f"A particle belongs to the combination of the elements it carries among the most "
              f"often detected ones: {names}.")
    story = [
        (figure_panel("estimate", f"{num}/{den} by element {word}", value=ratio, filter=used,
                      x_label=name, **grouping, **ratio_lines(natural, "x")),
         f"Each {word}'s {num}/{den} as the ratio of its summed counts, with its 95% "
         "interval; the open diamond is the median of the particles' own ratios. " + member
         + measured + cut_sentence(s) + bias_sentence(ctx, num, den, natural)),
        (ratio_signal_panel(ctx, num, den, f"{num}/{den} against {den} signal, by {word}", natural,
                            filter=used, band_shared=True, **grouping),
         f"Every particle's ratio against its {den} counts, one running median per {word}. "
         "The grey band is the mean ratio of all of them ± 2σ that counting statistics alone "
         f"would give. Medians that stay apart at the same counts mean the {words} differ "
         "in isotope signature; medians that only part among small particles, inside the band, "
         "come from counting noise. Only the particles of panel a are drawn."),
    ]
    three = three_isotope(ctx, s, num, den, **grouping)
    if three:
        story.append(three)
    story.append((figure_panel("box", f"{den} counts by {word}", value=den, filter=used, log_y=True,
                               y_label=f"{den} counts", **grouping),
                  f"How strongly each {word}'s particles are counted. {words.capitalize()} with "
                  f"smaller signals scatter more in their ratio, which is why the finding compares "
                  f"them at the same {major} signal."))
    if ctx.multi_sample and ctx.table is not None:
        samples = [str(n) for n in ctx.table.samples()]
        if len(samples) > MAX_SPLIT_GROUPS:
            shown = [r for r in rules if r["name"] in (low, high)]
            for r in reversed(shown):
                story.insert(1, (
                    figure_panel("estimate", f"{num}/{den} of {r['name']} by sample", value=ratio,
                                 group_by="sample", filter=f"({used}) and ({r['when']})", x_label=name,
                                 **ratio_lines(natural, "x")),
                    f"The {r['name']} particles of each sample, as the ratio of their summed "
                    f"counts with its 95% interval, so the {word}'s ratio can be followed from "
                    "stage to stage."))
    return story


def isotope_saturation_story(s, ctx, natural=None):
    """Why the biggest particles are left out of an isotope ratio, and what it changes."""
    num, den = s.elements[0], s.elements[1]
    facts = getattr(s, "facts", None) or {}
    cut, rules = facts.get("ratio_cut"), facts.get("saturation_classes")
    if not cut or upper_cut(cut) is None or not rules:
        return []
    major, lo, upper = cut[0], cut[1], upper_cut(cut)
    ratio = ratio_expression(ctx, num, den)
    name = ratio_label(ctx, num, den)
    both = f"{num} > 0 and {den} > 0"
    shift = facts.get("ratio_top_shift")
    if shift is not None:
        ctx.checks.add(True, f"above {upper:.4g} counts of {major} the ratio is {shift:+.1%} off "
                             "the lower half, beyond three standard errors")
    if ctx.table is not None and ctx.multi_sample:
        try:
            inside = dict(ev.pooled(ctx.table, ratio, f"{both} and {major} >= {lo:.6g} "
                                                      f"and {major} < {upper:.6g}"))
            every = dict(ev.pooled(ctx.table, ratio, f"{both} and {major} >= {lo:.6g}"))
        except Exception:
            inside, every = {}, {}
        moves = [inside[n].value / every[n].value - 1 for n in inside if n in every]
        if moves and shift:
            same = all(np.sign(m) == -np.sign(shift) or abs(m) < 0.001 for m in moves)
            ctx.checks.add(same, f"leaving them out moves every sample's ratio the same way "
                                 f"({min(moves):+.1%} to {max(moves):+.1%})" if same else
                                 f"leaving them out moves the samples' ratios both ways "
                                 f"({min(moves):+.1%} to {max(moves):+.1%})")
    return [
        (figure_panel("estimate", f"{num}/{den} in each class of {major} signal", value=ratio,
                      filter=both, group_by="rules", rules=rules, show_other=False, x_label=name,
                      y_label=f"{major} counts", est_replicates=False, annotate=False,
                      show_n=False), ""),
        (figure_panel("histogram", f"{major} counts per particle and the limit", value=major,
                      filter=both, log_x=True, log_y=True, bins=50, vlines=f"{upper:.6g}",
                      x_label=f"{major} counts"), ""),
        (figure_panel("bar", f"Share of particles above {upper:.4g} counts, by sample",
                      value=f"{major} - {upper:.6g}", agg="detect_pct", group_by="sample",
                      filter=f"{both} and {major} >= {lo:.6g}", y_label="% of particles",
                      legend=False), ""),
        (figure_panel("estimate", f"{num}/{den} by sample, without them", value=ratio,
                      group_by="sample", filter=f"{both} and {major} >= {lo:.6g} and {major} < {upper:.6g}",
                      x_label=name, annotate=False, show_n=False, **ratio_lines(natural, "x")), ""),
    ]
