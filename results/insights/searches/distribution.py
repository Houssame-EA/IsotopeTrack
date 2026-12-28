"""Elements with two groups of particle sizes, and the quantities worth a histogram."""

from __future__ import annotations

from results.insights.context import AnalysisContext
from results.insights.quantities import DATA_KEY_LABELS, DATA_KEY_NOUNS, shown_text
from results.insights.searches.common import say
from results.insights.statistics import detect_bimodality
from results.insights.suggestion import Suggestion
from utils.unit import units

BIMODALITY_SCAN_ORDER = (
    "element_diameter_nm",
    "particle_diameter_nm",
    "element_mass_fg",
    "particle_mass_fg",
    "elements",
)
"""Units searched for split distributions, most physically meaningful first.

Size leads because two size populations is the clearest result to act on, then
mass, then raw counts as a fallback when nothing has been calibrated.
"""

MAX_BIMODALITY_CARDS = 3
"""Most split-distribution cards to surface from one scan."""


def _scan_bimodality(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Look for elements whose measurements fall into two separate populations.

    Units are searched in :data:`BIMODALITY_SCAN_ORDER`, so a split in particle
    size is reported ahead of the same split expressed as mass or raw counts.
    Once an element has been reported in one unit it is not reported again in
    another, since that would be the same finding worded differently.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        Up to :data:`MAX_BIMODALITY_CARDS` histogram suggestions, each
        configured to open on the unit the split was found in.
    """
    out: list[Suggestion] = []
    available = set(ctx.available_data_keys())
    if not available:
        return out

    reported: set[str] = set()
    for data_key in BIMODALITY_SCAN_ORDER:
        if data_key not in available or len(out) >= ctx.cap(MAX_BIMODALITY_CARDS):
            continue

        noun = DATA_KEY_NOUNS.get(data_key, "value")
        say(progress, f"Checking {noun} distributions…")
        matrix, det_mask = ctx.matrix_for(data_key)
        if not matrix:
            continue

        findings = []
        for el in sorted(matrix, key=lambda e: -int(det_mask[e].sum())):
            if el in reported or not ctx.involves(el):
                continue
            split = detect_bimodality(matrix[el][det_mask[el]])
            if split is not None:
                findings.append((el, split))

        findings.sort(key=lambda f: -(f[1]["valley_depth"] * f[1]["minor_share"]))
        label = DATA_KEY_LABELS.get(data_key, "Counts")

        for el, split in findings:
            if len(out) >= ctx.cap(MAX_BIMODALITY_CARDS):
                break
            reported.add(el)
            low, high = (units.convert_for(v, data_key) for v in split["modes"])
            split = dict(split, split=units.convert_for(split["split"], data_key))
            out.append(Suggestion(
                title=f"Two {noun} populations: {el}",
                reasoning=(
                    f"{el} splits at about {shown_text(split['split'], data_key)} into groups "
                    f"near {shown_text(low, data_key)} and {shown_text(high, data_key)}. The smaller holds "
                    f"{split['minor_share'] * 100:.0f}% of "
                    f"{split['n']:,} particles."
                ),
                category="distribution",
                confidence=min(0.55 + split["valley_depth"] * 0.4, 0.94),
                explain_key="distribution_two",
                details=[("Measured as", noun), ("Lower group near", f"{shown_text(low, data_key)}"),
                         ("Upper group near", f"{shown_text(high, data_key)}"),
                         ("Split at", f"{shown_text(split['split'], data_key)}"),
                         ("Smaller group", f"{split['minor_share']:.0%}"),
                         ("Particles", f"{split['n']:,}")],
                node_type="histogram_plot",
                config={"element": el, "data_type_display": label},
                elements=(el,),
            ))
    return out


def analyse_distribution(ctx: AnalysisContext, progress=None) -> list[Suggestion]:
    """Describe the shape and spread of individual element distributions.

    Two things are looked for: elements that split into two populations, which
    is the more interesting finding and is searched across size, mass and count
    units, and elements whose values simply vary very widely, which is worth
    seeing as a distribution rather than read as an average.

    Args:
        ctx: The shared analysis context.
        progress: Optional callable receiving status strings.

    Returns:
        Any split-distribution suggestions, plus a box plot across the most
        variable elements and a histogram for the single most variable one.
    """
    out: list[Suggestion] = _scan_bimodality(ctx, progress)
    els = [el for el in ctx.frequent_elements() if ctx.involves(el)]
    if not els:
        return out

    say(progress, "Ranking element variability…")
    spreads: list[tuple[float, str]] = []
    for el in els:
        values = ctx.matrix[el][ctx.det_mask[el]]
        if len(values) >= 5:
            spreads.append((float(values.std() / (values.mean() + 1e-30)), el))
    if not spreads:
        return out

    spreads.sort(key=lambda x: -x[0])
    top = [el for _, el in spreads[:4]]
    cv = spreads[0][0]
    confidence = min(cv / 3.0, 0.85)

    out.append(Suggestion(
        title=f"Wide spread: {', '.join(top[:3])}",
        reasoning=(
            f"Coefficient of variation up to {cv:.1f}×, so concentrations "
            "differ enormously from particle to particle."
        ),
        category="distribution",
        confidence=confidence,
        explain_key="distribution_spread",
        details=[(el, f"CV {v:.1f}×") for v, el in spreads[:4]],
        node_type="box_plot",
        config={"elements": top},
        elements=tuple(top),
    ))
    out.append(Suggestion(
        title=f"Histogram: {top[0]}",
        reasoning=(
            f"{top[0]} varies most (CV = {cv:.1f}×). A histogram shows whether "
            "that is one broad population or several."
        ),
        category="distribution",
        confidence=confidence * 0.85,
        explain_key="distribution_spread",
        details=[("Element", top[0]), ("Coefficient of variation", f"{cv:.1f}×")],
        node_type="histogram_plot",
        config={"element": top[0]},
        elements=(top[0],),
    ))
    return out
