"""Checks a figure of the AI: what is drawn on it is worked out again from the particles, by a script of the app.

The code of the model is not trusted and not run again. What is drawn is read from the finished figure, see
:mod:`results.ai.check_marks`, and compared with values that come straight from the particles, see
:mod:`results.ai.check_values`. The code is only searched for the names of the isotopes and quantities, so that the check
knows where to look first; with ``shows()`` the model can also tell a formula or a filter. What the app cannot work out
again is called not checked, never right.
"""
from __future__ import annotations

import logging
import textwrap
from dataclasses import dataclass, field

from results.ai.check_draw import drawable, own_figure
from results.ai.check_plot import Plot
from results.ai.check_records import Records
from results.ai.check_shows import HELP
from results.ai.check_tools import (
    DIFFERENT,
    FILTERED,
    NOTHING,
    PART,
    SAME,
    UNKNOWN,
    count,
    with_isotope,
)
from results.ai.check_values import Values, columns_in
from results.ai.figures import render_png
from results.ai.live_panels import live_panel

_itk_log = logging.getLogger("IsotopeTrack.results.ai.check")

MOST_MARKS = 3_000_000
PLOTS = 'rectilinear', 'ternary'

LONGEST_FILTER = 200

CANNOT = "IsotopeTrack cannot work out this figure again. Look at the code before you use it."


@dataclass
class Check:
    """What the check of a figure found.

    Attributes:
        state (str): :data:`SAME`, :data:`PART`, :data:`DIFFERENT` or :data:`UNKNOWN`.
        words (str): What it means, for the user; plain text.
        figure (matplotlib.figure.Figure | None): The same figure made by the app.
        problem (str): What the model told with ``shows()`` and the app does not understand.
        live (list[dict | None]): For each plot, how the Figure Builder draws it from the particles, see
            :func:`results.ai.live_panels.live_panel`.
    """

    state: str
    words: str
    figure: object = None
    problem: str = ''
    live: list = field(default_factory=list)


def _wrong_words(wrong):
    """What is not the same, in at most two sentences and a count."""
    texts = list(dict.fromkeys(found.words for found in wrong))
    if len(texts) == 1:
        return texts[0]
    if all(FILTERED in text for text in texts):
        return f"{texts[0].replace(FILTERED, '').strip()} {len(texts) - 1} more are like this. {FILTERED}"
    return f"{texts[0]} And {len(texts) - 1} more."


def _who(names, values):
    """How many samples or groups were compared, for the beginning of a sentence."""
    groups = [name for name in names if len(values.groups.get(name, ())) > 1]
    if len(names) < 2:
        return f"{names[0]} ({count(len(values.groups[names[0]]), 'sample')}), " if groups else ''
    return f"{count(len(names), 'group')} of samples, " if len(groups) == len(names) else f"{count(len(names), 'sample')}, "


def _right_words(right, values):
    """What was found right."""
    counted, parts = [found for found in right if found.particles], []
    if counted:
        columns, kinds = list(dict.fromkeys(found.column for found in counted)), {found.words for found in counted}
        what = (next(iter(kinds)) or with_isotope(columns[0])) if len(kinds) == 1 and len(columns) == 1 else ''
        number = sum(found.particles for found in counted)
        parts.append(_who(list(dict.fromkeys(found.group for found in counted if found.group)), values)
                     + f"{count(number, 'particle' if len(columns) == 1 else 'value')}{what}, all the same")
        outside = sum(found.outside for found in counted)
        if outside:
            parts.append(f"{outside:,} more are outside the axis of the figure")
    parts += [f"it shows {found.words}, all the same" if not found.words.startswith('the ') else f"{found.words}, the same"
              for found in right if not found.particles and found.words]
    return "; ".join(dict.fromkeys(parts))


def _summary(every, unknown, told, values):
    """What all plots of a figure say together.

    Args:
        every (list[Found]): For every series.
        unknown (int): Plots of which something could not be checked.
        told (list[str]): The filters that the model told.
        values (Values): The data.

    Returns:
        tuple[str, str]: The state and the words.
    """
    wrong, right = ([found for found in every if found.state == state] for state in (DIFFERENT, SAME))
    filters = textwrap.shorten(' or '.join(told), LONGEST_FILTER, placeholder=' …')
    filters = f" The AI shows only the particles with {filters}." if filters else ''
    if wrong:
        return DIFFERENT, _wrong_words(wrong) + filters
    if not right:
        return UNKNOWN, CANNOT
    notes = "".join(f" {note}" for note in dict.fromkeys(found.note for found in right if found.note))
    words = f"IsotopeTrack worked it out again with its own script: {_right_words(right, values)}.{notes}{filters}"
    return (PART, words + " Another part of the figure could not be checked.") if unknown else (SAME, words)


def check_figure(figure, code, values, records=(), groups=None):
    """Check a figure of the AI.

    Args:
        figure (matplotlib.figure.Figure): The finished figure. It is not changed.
        code (str): The code that drew it.
        values (Values): The data.
        records (Iterable[Record]): What the functions of the app gave to the code.
        groups (dict[str, tuple[str, ...]]): Groups of samples that the code made.

    Returns:
        Check: The answer, with the figure of the app when something could be checked.
    """
    values.groups = dict(groups or {})
    axes = [ax for ax in figure.axes if getattr(ax, '_colorbar', None) is None and ax.get_visible() and (ax.has_data() or ax.name == 'ternary')]
    columns, kept = columns_in(code, values), Records(records, values)
    every, plots, told, problems, live, unknown = [], [], [], [], [], 0
    for ax in axes:
        plot = Plot(ax, values, columns, code, kept)
        if sum(len(mark.y) for mark in plot.marks) > MOST_MARKS:
            return Check(UNKNOWN, "The figure has too many points to check it.")
        found = plot.check() if ax.name in PLOTS else []
        unknown += plot.more or not found or any(one.state == UNKNOWN for one in found)
        every += [one for one in found if one.state != NOTHING]
        told += [plot.told.filters] if plot.told.filters and not plot.problem else []
        problems += [plot.problem] if plot.problem else []
        title = plot.group if plot.group and len(values.samples) > 1 else ''
        live.append(live_panel(plot, found))
        plots.append((ax, title, drawable([piece for one in found for piece in one.draw])))
    state, words = _summary(every, unknown, list(dict.fromkeys(told)), values)
    return Check(state, words, own_figure(figure, plots) if state != UNKNOWN else None, '; '.join(dict.fromkeys(problems)), live)


def check_result(code, result, ds):
    """Check every figure that a code drew, and keep the answer with it as ``check``.

    Args:
        code (str): The code.
        result (ExecResult): What it gave; its figures are completed in place.
        ds (Dataset): The data that the code had. What is read of it is kept there for the next figure.
    """
    from results.ai.live_code import fingerprint
    from results.ai.saved_chats import pack_figure
    data = fingerprint(getattr(ds, '_source', ds).data_context) if result.figures else ''
    for number, figure in enumerate(result.figures):
        try:
            if ds.check_values is None:
                ds.check_values = Values(ds)
            check = check_figure(figure['figure'], code, ds.check_values, result.records, result.groups)
            found = {'state': check.state, 'words': check.words, 'figure': check.figure, 'problem': check.problem, 'live': check.live}
            if check.figure is not None:
                found.update(png=render_png(check.figure), packed=pack_figure(check.figure))
        except Exception:
            _itk_log.exception("A figure could not be checked")
            found = {'state': UNKNOWN, 'words': "The check did not work for this figure.", 'figure': None}
        figure['check'] = {**found, 'code': code, 'number': number, 'data': data}


def request(figures):
    """What the model is asked when a figure is not the same or could not be checked.

    Args:
        figures (list[dict]): Those of a result, with their checks.

    Returns:
        str: The request; empty when there is nothing to ask.
    """
    asked = []
    for number, figure in enumerate(figures, start=1):
        check = figure.get('check') or {}
        if check.get('state') == DIFFERENT:
            asked.append(f"- Figure {number} is NOT THE SAME as what the app works out: {check['words']}")
        elif check.get('state') == UNKNOWN:
            asked.append(f"- Figure {number} could not be checked{': ' + check['problem'] if check.get('problem') else ''}.")
    if not asked:
        return ''
    return ("[FIGURE CHECK] The app worked out your figures again from the particles:\n" + "\n".join(asked)
            + "\n\nCorrect what is wrong. When the user asked for a part of the particles or for a formula, keep it and tell the app.\n" + HELP
            + "\n\nRewrite the full code.")
