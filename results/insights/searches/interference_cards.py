"""The findings about interferences, written from the flags of the search."""

from __future__ import annotations

from results.insights.isotope_names import mass_symbol
from results.insights.searches.common import say
from results.insights.searches.interference import (
    interference_flags,
    isotope_abundances,
)
from results.insights.suggestion import Suggestion


def analyse_interference(ctx, progress=None) -> list:
    """Flag masses whose particles may be an interference from another element.

    See :func:`~results.insights.searches.interference.interference_flags` for the tests. Suspects of one element
    explained by one parent element share a card. Partial interferences say
    how many of the suspect's particles arrive with the parent; masses that
    hold a real element on top of the interference get their own card; masses
    found to be a real element get none.

    Args:
        ctx: Analysis context for one replicate group.
        progress: Optional callable receiving status strings.

    Returns:
        Up to four correlation-plot suggestions, parent on x and suspect on y.
    """
    say(progress, "Checking for oxide, hydride, peak tail and doubly charged interferences…")
    flags = [f for f in interference_flags(ctx) if f["status"] != "real"]
    groups: dict[tuple, list[dict]] = {}
    for f in sorted(flags, key=lambda f: -f["stats"]["score"]):
        kind = "excess" if f["status"] == "excess" else "flag"
        groups.setdefault((mass_symbol(f["parent"])[1], mass_symbol(f["child"])[1], kind), []).append(f)
    out = []
    for (parent_symbol, child_symbol, kind), items in groups.items():
        if len(out) >= ctx.cap(4):
            break
        if kind == "excess":
            out.append(_excess_card(child_symbol, items))
        else:
            out.append(_interference_card(parent_symbol, child_symbol, items))
    return out


def _join(items: list[str]) -> str:
    """Join words as ``"a"``, ``"a and b"`` or ``"a, b and c"``."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _flag_notes(f: dict, said: set) -> str:
    """Sentences about how one flag was reached, each said once per card.

    Covers a parent read from the run, a saturating parent, and whether a real
    suspect element could be ruled out on an isotope the parent cannot reach.

    Args:
        f: One flag from :func:`~results.insights.searches.interference.interference_flags`.
        said: Sentences already on the card; updated in place.
    """
    parent, child = f["parent"], f["child"]
    psym, csym = mass_symbol(parent)[1], mass_symbol(child)[1]
    notes = []
    if f.get("from_run"):
        notes.append(f"{parent} was not selected: it was read from the run for this check.")
    if f.get("saturated"):
        notes.append(f"{parent} is under-counted in the largest particles (detector saturation), "
                     f"so the trend was checked on {f['saturated']} instead.")
    if f["status"] in ("interference", "partial"):
        if f.get("sibling", 0) is None:
            single = len(isotope_abundances().get(csym, {})) <= 1
            notes.append((f"{csym} has a single isotope" if single else
                          f"Every {csym} isotope can also be reached by {psym}")
                         + f", so real {csym} cannot be ruled out: it may also be real.")
        elif "sibling_share" not in f:
            notes.append(f"{f['sibling']} was not measured, so real {csym} was not checked; "
                         f"select {f['sibling']} to check it.")
        else:
            notes.append(("In the shared particles no" if f["status"] == "partial" else "No")
                         + f" real {csym} shows on {f['sibling']}, which {psym} cannot reach.")
    out = [n for n in notes if n not in said]
    said.update(out)
    return "".join(" " + n for n in out)


def _interference_card(parent_symbol: str, child_symbol: str, flags: list[dict]):
    """Build one card for every mass of *child_symbol* explained by *parent_symbol*.

    Args:
        rr: The engine module.
        parent_symbol: Element making the interference, such as ``"Ce"``.
        child_symbol: Element it is mistaken for, such as ``"Gd"``.
        flags: Flags from :func:`~results.insights.searches.interference.interference_flags`, strongest first. The first
            one is plotted.

    Returns:
        The suggestion.
    """
    f0 = flags[0]
    parent, child, kind, species, st = f0["parent"], f0["child"], f0["kind"], f0["species"], f0["stats"]
    children = [f["child"] for f in flags]
    partial = f0["status"] == "partial"
    slope = f", slope {st['slope']:.2f} on log axes" if st["slope"] is not None else ""
    said: set = set()
    if len(flags) == 1:
        title = (f"{st['n']:,} of the {child} particles may be {species} from {parent}" if partial
                 else f"{child} particles may be {species} from {parent}")
    else:
        title = f"{_join(children)} particles may be {parent_symbol} interferences"
    if partial:
        lead = (f"{st['n']:,} of {st['n'] + st['alone']:,} {child} detections arrive inside "
                f"{parent} particles; the other {st['alone']:,} arrive on their own and look like "
                f"real {child_symbol}. In the shared particles {child}/{parent} stays near ")
    else:
        alone = st["alone"]
        without = "none of them on their own" if alone == 0 else f"only {alone:,} without it"
        lead = (f"{st['share']:.0%} of {child} detections ({st['n']:,} particles) arrive inside "
                f"{parent} particles, {without}, at a near-constant {child}/{parent} of ")
    reasoning = (
        lead + f"{st['ratio'] * 100:.2g}% (spread ×{10 ** st['spread']:.2f}{slope}). That is the "
        f"pattern of {'an' if kind[0] in 'aeiou' else 'a'} {kind} rather than {child_symbol}: "
        f"any {parent} particle above about {st['trigger']:,.0f} counts makes enough "
        f"{species} to pass the {child} threshold." + _flag_notes(f0, said)
    )
    for f in flags[1:]:
        s2 = f["stats"]
        reasoning += (f" {f['child']}: {f['species']} from {f['parent']} ({s2['ratio'] * 100:.2g}%, "
                      f"false above about {s2['trigger']:,.0f} counts)."
                      + (" Partly: some arrive on their own." if f["status"] == "partial" else "")
                      + _flag_notes(f, said))
    reasoning += (f" These {_join(children)} particles may be interferences, not {child_symbol}."
                  if not partial or len(flags) > 1 else
                  f" Those {st['n']:,} particles may be interferences, not {child_symbol}.")
    details = [("Suspect mass", child), ("Parent", parent), ("Likely species", species),
               ("Particles with both", f"{st['n']:,}"),
               ("Share of suspect detections with parent", f"{st['share']:.0%}"),
               ("Suspect detections without parent", f"{st['alone']:,}"),
               ("Median suspect/parent", f"{st['ratio'] * 100:.3g} %"),
               ("Spread of the ratio", f"×{10 ** st['spread']:.2f}"),
               ("Slope on log axes", "n/a" if st["slope"] is None else f"{st['slope']:.2f}"),
               (f"{parent} counts that give a false {child}", f"≈ {st['trigger']:,.0f}")]
    if f0.get("sibling"):
        details.append(("Free isotope checked", f0["sibling"]))
    for f in flags[1:]:
        s2 = f["stats"]
        details.append((f"{f['child']} as {f['species']}",
                        f"{s2['n']:,} particles, {s2['ratio'] * 100:.3g} %, "
                        f"false above ≈ {s2['trigger']:,.0f} {f['parent']} counts"))
    return Suggestion(
        title=title,
        reasoning=reasoning,
        category="interference",
        confidence=min(max(f["stats"]["score"] for f in flags), 0.95),
        explain_key="interference",
        details=details,
        node_type="correlation_plot",
        config={"x_element": parent, "y_element": child, "log_x": True, "log_y": True},
        elements=tuple(dict.fromkeys(lab for f in flags for lab in (f["parent"], f["child"]))),
    )


def _excess_card(child_symbol: str, flags: list[dict]):
    """Card for suspect masses that carry an interference and a real element as well."""
    f0 = flags[0]
    parent, child, species, st = f0["parent"], f0["child"], f0["species"], f0["stats"]
    psym = mass_symbol(parent)[1]
    rate = f0.get("element_rate") or st["ratio"]
    children = [f["child"] for f in flags]
    reasoning = (
        f"{child} arrives inside {parent} particles at {st['ratio'] * 100:.2g}% of {parent}, "
        f"{st['ratio'] / rate:.1f}× the {species.split(' ')[0]} rate {psym} shows on its other "
        f"isotopes ({rate * 100:.2g}%). {species} explains only part of the {child} signal; the "
        f"rest is real {child_symbol} in the same particles. Subtract about "
        f"{rate * 100:.2g}% of {parent} from {child} before quantifying {child_symbol}."
    )
    for f in flags[1:]:
        reasoning += f" {f['child']} shows the same excess over {f['species']}."
    return Suggestion(
        title=f"{_join(children)} particles hold real {child_symbol} as well as {species}",
        reasoning=reasoning,
        category="interference",
        confidence=min(st["score"] * 0.9, 0.9),
        explain_key="interference",
        details=[("Suspect mass", child), ("Parent", parent), ("Likely species", species),
                 ("Particles with both", f"{st['n']:,}"),
                 ("Median suspect/parent", f"{st['ratio'] * 100:.3g} %"),
                 (f"{psym} rate on its other isotopes", f"{rate * 100:.3g} %"),
                 ("Spread of the ratio", f"×{10 ** st['spread']:.2f}"),
                 ("Slope on log axes", "n/a" if st["slope"] is None else f"{st['slope']:.2f}")],
        node_type="correlation_plot",
        config={"x_element": parent, "y_element": child, "log_x": True, "log_y": True},
        elements=tuple(dict.fromkeys(lab for f in flags for lab in (f["parent"], f["child"]))),
    )
