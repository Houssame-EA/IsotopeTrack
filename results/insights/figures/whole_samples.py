"""Short figures about whole samples: which are alike, enough particles or not, number and mass, and two samples compared."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from results.figure_builder.core import whole_samples as W
from results.figure_builder.core.ordering import natural_key
from results.insights.figures.context import FigureContext
from results.insights.figures.difference import raised
from results.insights.figures.pairs import Said, _text, number, percent
from results.insights.figures.short import (
    BLUE,
    GREY,
    PLAIN,
    WITH_LEGEND,
    listed,
    short_page,
)
from results.insights.figures.view import View, view_of_table

MOST_SHOWN = 12
"""How many isotopes the heatmap shows."""

MOST_IN_TEXT = 4
"""How many samples a sentence names."""

SMALLEST_GAP = 15.0
"""Points between the share of the particles and the share of the mass from which a card says so."""

GAP_TIMES = 1.5
"""The same as a factor."""

MOST_SAMPLES = 0.75
"""Share of the samples in which the gap must go the same way."""

MOST_TIMES = 20
"""Above this factor the text says "more than", because one of the two samples has almost no such particles."""

ORANGE = "#eb6834"
"""The colour of the first of two samples that are compared."""


@dataclass(frozen=True)
class Whole(Said):
    """A finding about whole samples.

    Attributes:
        isotopes (tuple[str]): The isotopes it is mostly about, the most important first.
        order (tuple[str]): The samples in the order of the figure.
        pair (tuple[str, str]): The two samples that are compared.
        short_of (tuple[str]): The samples that have too few particles.
        numbers (tuple[tuple[str, str]]): Lines for the details of the card.
    """

    isotopes: tuple = ()
    order: tuple = ()
    pair: tuple = ()
    short_of: tuple = ()
    numbers: tuple = ()


def _names(names) -> str:
    """Names in a sentence, all of them up to :data:`MOST_IN_TEXT`."""
    names = list(names)
    if len(names) > MOST_IN_TEXT:
        return f"{', '.join(names[:3])} and {len(names) - 3} more"
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1])))


def _elements(view: View) -> list:
    """The most frequent isotope of each element."""
    return W.one_per_element(view.isotopes, [int(view.has(name).sum()) for name in view.isotopes])


def _present(view: View, isotopes, rows) -> np.ndarray:
    """Which of some particles have each isotope."""
    return np.column_stack([view.has(name)[rows] for name in isotopes])


def _shares(view, isotopes):
    """The percentage of the particles of each sample that have each isotope, for samples with enough particles."""
    names = sorted((name for name, mine in view.samples.items() if mine.sum() >= W.FEWEST), key=natural_key)
    return names, np.array([[100.0 * view.has(isotope)[view.samples[name]].mean() for isotope in isotopes] for name in names])


def _runs_together(view, isotopes) -> list | None:
    """The samples whose runs are not together in the tree, or None when no sample has two runs."""
    rows, samples = [], []
    for name, runs in view.runs.items():
        for run in runs:
            if run.sum() >= W.FEWEST:
                rows.append([100.0 * view.has(isotope)[run].mean() for isotope in isotopes])
                samples.append(name)
    if len(set(samples)) == len(samples) or len(samples) > W.MOST_LEAVES:
        return None
    tree = W.tree_of(rows, samples, samples)
    return tree.broken if tree else None


def which_alike(view: View) -> Whole | None:
    """Whether one sample, or a group of them, is apart from the others by what its particles are made of.

    Args:
        view: The particles.

    Returns:
        None with fewer than three samples, or when they are all about as far from each other.
    """
    isotopes = _elements(view)
    if not isotopes:
        return None
    names, shares = _shares(view, isotopes)
    if len(names) < 3:
        return None
    keep = W.compared_elements(shares)
    if not keep.size:
        return None
    isotopes, shares = [isotopes[at] for at in keep], shares[:, keep]
    split = W.split_of(shares)
    if split is None or split.times < W.APART:
        return None
    small, large = ([names[at] for at in part] for part in (split.small, split.large))
    here, there = shares[list(split.small)].mean(axis=0), shares[list(split.large)].mean(axis=0)
    at = int(np.argmax(np.abs(np.sqrt(here) - np.sqrt(there))))
    if len(small) == 1:
        headline = f"{small[0]} is apart from the other samples"
        where = "its particles", "of the others"
    else:
        headline = "The samples are in two groups"
        where = f"the particles of {_names(small)}", f"of {_names(large)}"
    measured = f"Mostly because of {isotopes[at]}: it is in {percent(here[at])}% of {where[0]} and in {percent(there[at])}% {where[1]}."
    if split.alike != split.far:
        measured += f" {names[split.alike[0]]} and {names[split.alike[1]]} are the most alike."
    broken = _runs_together(view, isotopes)
    if broken is not None:
        measured += (" All runs of a sample are together." if not broken else f" The runs of {broken[0]} are not together." if len(broken) == 1 else
                     f" The runs of {_names(broken)} are mixed, so these samples are not clearly different.")
    spread = np.argsort(-np.ptp(np.sqrt(shares), axis=0), kind="stable")
    return Whole(headline, measured, tuple(small), isotopes=tuple(isotopes[one] for one in spread), numbers=(
        ("Distance between the two parts, compared with inside them", f"{split.times:.2f} times"),
        ("Most different", f"{names[split.far[0]]} and {names[split.far[1]]}")))


def enough_particles(view: View) -> Whole | None:
    """Whether every sample has enough particles to know which kinds of particles it has.

    Args:
        view: The particles.
    """
    isotopes = _elements(view)
    rows = {}
    for name in sorted(view.samples, key=natural_key) if isotopes else ():
        counts = W.kinds_of(_present(view, isotopes, np.flatnonzero(view.samples[name])))
        if counts.sum() >= W.FEWEST:
            rows[name] = W.known_share(counts), W.particles_needed(counts), int(counts.sum())
    if not rows:
        return None
    few = tuple(name for name, (_share, needed, _total) in rows.items() if needed is None)
    numbers = tuple((name, f"{share:.0f}% known, " + (f"{needed:,} of {total:,} particles needed" if needed else f"{total:,} particles are too few"))
                    for name, (share, needed, total) in list(rows.items())[:8])
    if few:
        worst = min(few, key=lambda name: rows[name][0])
        verb = "has" if len(few) == 1 else "have"
        headline = f"{listed(few)} {verb} too few particles to know all kinds in {'it' if len(few) == 1 else 'them'}"
        measured = (f"In {worst}, only {percent(rows[worst][0])}% of the next particles would be of a kind that was already seen; {W.ENOUGH:g}% is "
                    "enough. The common kinds can be compared, the rare ones not.")
    else:
        headline = "Every sample has enough particles" if len(rows) > 1 else "There are enough particles"
        most, least = (choose(rows, key=lambda name: rows[name][1]) for choose in (max, min))
        after = (f"after {rows[most][1]:,} particles" if len(rows) == 1 else
                 f"after {rows[least][1]:,} ({least}) to {rows[most][1]:,} ({most}) particles")
        measured = f"{W.ENOUGH:g}% of the next particles are of a kind that was already seen {after}, and more were measured."
    return Whole(headline, measured, few, short_of=few, numbers=numbers)


def number_or_mass(view: View) -> Whole | None:
    """The element of which the share of the particles and the share of the mass are farthest apart.

    Args:
        view: The particles.

    Returns:
        None without masses, or when no element has a large gap in most samples.
    """
    if view.prefix != "mass":
        return None
    isotopes = [name for name in _elements(view) if view.amount(name).any()]
    if len(isotopes) < 2 or not view.samples:
        return None

    def both(rows):
        return W.number_and_mass(_present(view, isotopes, rows), np.column_stack([view.amount(name)[rows] for name in isotopes]))
    whole = both(np.logical_or.reduce(list(view.samples.values())))
    if whole is None:
        return None
    each = [found for mine in view.samples.values() if mine.sum() >= W.FEWEST and (found := both(mine))]
    share, mass = whole
    for at in np.argsort(-np.abs(mass - share), kind="stable"):
        gap = mass[at] - share[at]
        low, high = sorted((mass[at], share[at]))
        if abs(gap) < SMALLEST_GAP:
            return None
        same = sum((one[1][at] - one[0][at]) * gap > 0 for one in each)
        if high < GAP_TIMES * low or same < MOST_SAMPLES * len(each):
            continue
        name = isotopes[at]
        other = int(np.argmin((mass - share) * np.sign(gap)))
        measured = f"{isotopes[other]} is in {percent(share[other])}% and is {percent(mass[other])}% of the mass." if other != at else ""
        measured += " The number of particles and the mass answer different questions, so say which one is shown."
        return Whole(f"{name} is in {percent(share[at])}% of the particles but is {'' if gap > 0 else 'only '}{percent(mass[at])}% of the mass",
                     measured.strip(), isotopes=(name, isotopes[other]),
                     numbers=tuple((isotopes[one], f"{share[one]:.1f}% of the particles, {mass[one]:.1f}% of the mass")
                                   for one in np.argsort(-(share + mass), kind="stable")[:8]))
    return None


def _found_in_runs(view, name, isotopes):
    """How many particles of each run of a sample have each isotope, and how many particles the runs have."""
    runs = [run for run in view.runs[name] if run.sum() >= W.FEWEST] or [view.samples[name]]
    return [_present(view, isotopes, np.flatnonzero(run)).sum(axis=0) for run in runs], [int(run.sum()) for run in runs]


def two_compared(view: View) -> Whole | None:
    """In which elements the two most different samples differ.

    Args:
        view: The particles.
    """
    isotopes = _elements(view)
    if not isotopes:
        return None
    names, shares = _shares(view, isotopes)
    if len(names) < 2:
        return None
    first, second = (0, 1) if len(names) == 2 else W.split_of(shares).far if W.split_of(shares) else (0, 1)
    first, second = names[first], names[second]
    found = W.changes(_found_in_runs(view, first, isotopes), _found_in_runs(view, second, isotopes))
    if not found:
        return None
    strongest = sorted(found, key=lambda one: -one.least)
    more = [one for one in strongest if one.clear and one.fold > 0]
    fewer = [one for one in strongest if one.clear and one.fold < 0]
    clear = len(more) + len(fewer)
    if not clear and len(names) > 2:
        return None

    def called(changes):
        return _names([isotopes[one.at] for one in changes[:3]])
    if not clear:
        headline = f"{first} and {second} are the same in every element"
        measured = f"None of {len(found)} elements is clearly in more particles of one of them."
    else:
        headline = f"{second} has " + " and ".join(filter(None, (
            f"more particles with {called(more)}" if more else "", f"fewer with {called(fewer)}" if fewer and more else
            f"fewer particles with {called(fewer)}" if fewer else ""))) + f" than {first}"
        largest = strongest[0]
        times = f"{number(largest.times)} times" if largest.times <= MOST_TIMES else f"more than {MOST_TIMES} times"
        measured = (f"The largest difference is {isotopes[largest.at]}: {percent(largest.first)}% of the particles in {first}, "
                    f"{percent(largest.second)}% in {second} ({times} {'more' if largest.fold > 0 else 'fewer'}). ")
        measured += (f"All {len(found)} elements are clearly different." if clear == len(found) else
                     f"{clear} of {len(found)} elements are clearly different.")
    if len(names) > 2:
        measured += " They are the two most different samples."
    return Whole(headline, measured, isotopes=tuple(isotopes[one.at] for one in strongest), pair=(first, second), numbers=tuple(
        (isotopes[one.at], f"{one.first:.1f}% to {one.second:.1f}%{'' if one.clear else ', not clear'}") for one in strongest[:8]))


def _look(names, blue) -> dict:
    """Samples in blue or grey, without names when there are too many of them."""
    return {"group_by": "sample", "group_colors": {name: BLUE if name in blue else GREY for name in names}}


def alike_figure(s, ctx: FigureContext) -> dict | None:
    """The tree of the runs, and how many particles of each sample have the elements that make the difference."""
    view = ctx.table is not None and view_of_table(ctx)
    said = view and which_alike(view)
    if not said:
        return None
    names = [name for name, mine in view.samples.items() if mine.sum() >= W.FEWEST]
    isotopes = _elements(view)
    order = _tree_order(view, names, isotopes)
    shown = said.isotopes[:MOST_SHOWN]
    tree = {"kind": "sample_tree", "title": "Which samples are alike?", "tree_runs": True, "line_width": 1.3, **_look(names, said.blue), **PLAIN}
    why = {"kind": "heatmap", "title": "Because of what?", "isotopes": ", ".join(shown), "heat_rows": "groups", "group_by": "sample",
           "group_order": order, "heat_value": "detect", "annotate": False, "xtick_rotation": 90, "colormap": "Blues",
           "cbar_label": "% of the particles with it", "frame": "open", "minor_ticks": False, "heat_col_order": "list",
           "item_labels": {name: raised(name) for name in shown}}
    return short_page([tree, why], _text(said), ctx, (1.0, 1.35))


def _tree_order(view, names, isotopes) -> list:
    """The samples in the order in which the tree of the figure shows them."""
    rows, samples = [], []
    several = max(len(view.runs[name]) for name in names) > 1
    for name in names:
        runs = [run for run in view.runs[name] if run.sum() >= W.FEWEST] if several else []
        for mine in runs or [view.samples[name]]:
            rows.append([100.0 * view.has(isotope)[mine].mean() for isotope in isotopes])
            samples.append(name)
    keep = W.compared_elements([[100.0 * view.has(isotope)[view.samples[name]].mean() for isotope in isotopes] for name in names])
    tree = W.tree_of(np.array(rows)[:, keep], samples, samples)
    return list(dict.fromkeys(tree.samples[leaf] for leaf in tree.order))


def enough_figure(s, ctx: FigureContext) -> dict | None:
    """How the share of known kinds grows with the particles, and how many are needed."""
    view = ctx.table is not None and view_of_table(ctx)
    said = view and enough_particles(view)
    if not said:
        return None
    names = sorted(view.samples, key=natural_key)
    few = len(names) <= 6
    look = {"group_by": "sample", "group_order": names, **(WITH_LEGEND if few else PLAIN)}
    if not few:
        look["group_colors"] = _look(names, said.short_of)["group_colors"]
    curve = {"kind": "enough", "title": "Did we measure enough particles?", **look, "legend_cols": 3}
    dots = {"kind": "enough", "cover_mode": "needed", "title": "How many are needed?", "color": BLUE, "group_by": "sample", "group_order": names, **WITH_LEGEND}
    return short_page([curve, dots], _text(said), ctx)


def number_mass_figure(s, ctx: FigureContext) -> dict | None:
    """The share of the particles and of the mass for every element, and for the most uneven one in every sample."""
    view = ctx.table is not None and view_of_table(ctx)
    said = view and number_or_mass(view)
    if not said:
        return None
    names = sorted(view.samples, key=natural_key)
    grouped = {"group_by": "sample", "group_order": names, "color": BLUE, **WITH_LEGEND, "legend_cols": 1}
    isotopes = ", ".join(name for name in _elements(view) if view.amount(name).any())
    panels = [{"kind": "number_mass", "title": "Number and mass", "isotopes": isotopes, "top_n": MOST_SHOWN, **grouped}]
    if len(names) > 1:
        panels.append({"kind": "number_mass", "title": f"{said.isotopes[0]} in each sample", "isotopes": isotopes, "nm_rows": "groups", "value": said.isotopes[0], **grouped})
    return short_page(panels, _text(said), ctx)


def two_figure(s, ctx: FigureContext) -> dict | None:
    """Every element in the two samples, as a ratio with its range and as two bars for the strongest ones."""
    view = ctx.table is not None and view_of_table(ctx)
    said = view and two_compared(view)
    if not said:
        return None
    first, second = said.pair
    both = {"group_by": "sample", "group_order": [first, second], "hidden_groups": [name for name in ctx.table.samples() if name not in said.pair],
            "group_colors": {first: ORANGE, second: BLUE}, **WITH_LEGEND}
    shown = said.isotopes[:6]
    ratio = {"kind": "change", "title": "What is different?", **both, "legend_cols": 3}
    bars = {"kind": "bar", "title": "The largest differences", "value": ", ".join(shown), "item_labels": {name: raised(name) for name in shown}, "agg": "detect_pct",
            "error": "none", "bar_swap": True, "edge_width": 0, "y_label": "% of the particles", **both}
    return short_page([ratio, bars], _text(said), ctx, (1.25, 1.0))
