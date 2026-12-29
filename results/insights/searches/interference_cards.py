"""The findings about interferences, written from the flags of the search."""

from __future__ import annotations

from results.insights.figures.interference import WITH_IT
from results.insights.isotope_names import mass_symbol
from results.insights.searches.common import say
from results.insights.searches.interference import (
    INTERFERENCE_MIN_SHARE_PARTIAL,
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


def _checked(f: dict) -> str:
    """Whether the real element was checked on an isotope that the other element cannot reach."""
    parent, child = f["parent"], f["child"]
    other, element = mass_symbol(parent)[1], mass_symbol(child)[1]
    if f["status"] not in ("interference", "partial"):
        return ""
    if f.get("sibling", 0) is None:
        single = len(isotope_abundances().get(element, {})) <= 1
        return (f"{element} has only this isotope" if single else f"{other} can make every isotope of {element}") + ", so it may also be real."
    if "sibling_share" not in f:
        return f"Measure {f['sibling']} to know whether there is real {element}."
    return f"There is no {f['sibling']} in them, so it is not real {element}."


def _interference_card(parent_symbol: str, child_symbol: str, flags: list[dict]):
    """One card for every mass of an element that another element may make.

    Args:
        parent_symbol: Element making the interference, such as ``"Ce"``.
        child_symbol: Element it is mistaken for, such as ``"Gd"``.
        flags: Flags from :func:`~results.insights.searches.interference.interference_flags`, strongest first. The
            figure is about the first one.
    """
    f0 = flags[0]
    parent, child, species, st = f0["parent"], f0["child"], f0["species"], f0["stats"]
    partial = f0["status"] == "partial"
    title = (f"{st['n']:,} of the {child} particles may be {species} from {parent}" if partial
             else f"{child} particles may be {species} from {parent}")
    more = ""
    if len(flags) > 1:
        title = f"{_join([f['child'] for f in flags])} particles may be made by {parent_symbol}"
        more = "Also " + _join([f"{f['child']} ({f['species']} from {f['parent']})" for f in flags[1:]]) + "."
    alone = f"The other {st['alone']:,} come without it and look real." if partial else ""
    unseen = f"{parent} was not selected, it was read from the run: select it to see the figure." if f0.get("from_run") else ""
    note = " ".join(filter(None, (alone, _checked(f0), unseen)))
    reasoning = (f"{st['share']:.0%} of the {st['n'] + st['alone']:,} particles with {child} also have {parent}, with about the same ratio each "
                 f"time ({st['ratio'] * 100:.2g}%). {note} {more}")
    return Suggestion(
        title=title, reasoning=" ".join(reasoning.split()), category="interference", explain_key="interference",
        confidence=min(max(f["stats"]["score"] for f in flags), 0.95),
        details=[("Suspect mass", child), ("Parent", parent), ("Likely species", species), ("Kind", f0["kind"]),
                 ("Particles with both", f"{st['n']:,}"), ("Particles without the parent", f"{st['alone']:,}"),
                 ("Median suspect/parent", f"{st['ratio'] * 100:.3g} %"),
                 (f"{parent} counts that give a false {child}", f"≈ {st['trigger']:,.0f}")],
        node_type="correlation_plot", config={"x_element": parent, "y_element": child, "log_x": True, "log_y": True},
        elements=tuple(dict.fromkeys(name for f in flags for name in (f["parent"], f["child"]))),
        facts={"title": title, "species": species, "note": note, "more": more,
               "least": INTERFERENCE_MIN_SHARE_PARTIAL if partial else WITH_IT})


def _excess_card(child_symbol: str, flags: list[dict]):
    """Card for suspect masses that carry an interference and a real element as well."""
    f0 = flags[0]
    parent, child, species, st = f0["parent"], f0["child"], f0["species"], f0["stats"]
    rate = f0.get("element_rate") or st["ratio"]
    title = f"{_join([f['child'] for f in flags])} particles hold real {child_symbol} as well as {species}"
    note = (f"{species} explains {rate * 100:.2g}% of {parent}; the rest is real {child_symbol}. Subtract it before {child_symbol} is quantified.")
    return Suggestion(
        title=title, reasoning=f"{child} is {st['ratio'] * 100:.2g}% of {parent} in the same particles. {note}", category="interference",
        confidence=min(st["score"] * 0.9, 0.9), explain_key="interference",
        details=[("Suspect mass", child), ("Parent", parent), ("Likely species", species), ("Particles with both", f"{st['n']:,}"),
                 ("Median suspect/parent", f"{st['ratio'] * 100:.3g} %"), ("Rate on other isotopes", f"{rate * 100:.3g} %")],
        node_type="correlation_plot", config={"x_element": parent, "y_element": child, "log_x": True, "log_y": True},
        elements=tuple(dict.fromkeys(name for f in flags for name in (f["parent"], f["child"]))),
        facts={"title": title, "species": species, "note": note, "more": "", "least": INTERFERENCE_MIN_SHARE_PARTIAL})
