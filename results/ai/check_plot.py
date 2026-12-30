"""Checks one plot of a figure: what each series shows, worked out again from the particles."""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from results.ai.check_curves import Curves, per_second
from results.ai.check_marks import bar_text, marks_of, texts_of
from results.ai.check_named import NamedNumbers
from results.ai.check_shows import TOLD, Told, plain_column
from results.ai.check_tools import (
    DIFFERENT,
    FILTERED,
    LOGS,
    NOTHING,
    SAME,
    UNKNOWN,
    Found,
    are_in,
    binned,
    count,
    log_of,
    same_bars,
    same_values,
    sorted_pairs,
    with_isotope,
)
from results.ai.check_values import (
    EXPRESSION,
    SINGLE,
    START,
    TOTAL,
    factor_in,
    families_in,
    family_of,
    flat,
    is_ratio,
    isotopes_of,
    pretty,
)

MOST_RATIO_ISOTOPES = 8
"""Between how many isotopes ratios are tried."""

MOST_OPTIONS = 40
"""With more columns than this only all particles are tried, not the usual parts of them."""


class Plot:
    """The check of one plot.

    Args:
        ax (matplotlib.axes.Axes): The plot of the AI.
        values (Values): The data.
        columns (list): From :func:`results.ai.check_values.columns_in`.
        code (str): The code of the AI.
        records (Records): What the functions of the app gave to the code.

    Attributes:
        more (bool): Whether the plot shows something that cannot be read.
        problem (str): Why what the AI told with ``shows()`` cannot be used.
        conditions (dict[str, str]): Parts of the particles that were tried, as words and as a formula.
    """

    def __init__(self, ax, values, columns, code, records):
        self.ax, self.v, self.code, self.records = ax, values, code, records
        self.marks, self.curves, self.more = marks_of(ax)
        self.x_text, self.y_text, self.title, self.heading = texts_of(ax)
        self.bar_text = bar_text(ax)
        self.told = TOLD.get(ax) or Told()
        self.problem = ''
        self.conditions = {}
        self._where = self._condition(self.told.where)
        self._each = {label: self._condition(text) for label, text in self.told.each}
        names = (mark.name for mark in (*self.marks, *self.curves))
        named_here = values.isotopes_in(" ".join((self.x_text, self.y_text, self.title, self.heading, self.bar_text, *names)))
        quantities = list(dict.fromkeys(quantity for quantity, _ in columns if quantity not in SINGLE))
        self.columns = list(dict.fromkeys([*self._formulas(), *columns, *((quantity, label) for quantity in quantities for label in named_here)]))
        self.columns += self._ratios(quantities, named_here)
        self.group = values.name_in(self.title) or (values.samples[0] if len(values.samples) == 1 else None)
        self.logs = [log for log in LOGS if not log or 'log' in code]
        self.found = []

    def _condition(self, text):
        """The particles of a condition that the AI told, or None for all."""
        if not text:
            return None
        try:
            return self.v.expression(text, as_mask=True)
        except ValueError as problem:
            self.problem = f"where: {problem}"
            return None

    def _formulas(self):
        """The columns that the AI described with a formula."""
        made = []
        for text in filter(None, (self.told.x, self.told.y)):
            try:
                self.v.of((EXPRESSION, text))
                made.append(plain_column(text, self.v) or (EXPRESSION, text))
            except ValueError as problem:
                self.problem = str(problem)
        return made

    def _ratios(self, quantities, named_here):
        """The ratios that the code can have worked out."""
        if '/' not in self.code:
            return []
        isotopes = list(dict.fromkeys([*named_here, *(label for quantity, label in self.columns if quantity not in SINGLE and quantity != EXPRESSION)]))
        if len(isotopes) > MOST_RATIO_ISOTOPES:
            isotopes = named_here[:MOST_RATIO_ISOTOPES]
        pairs = [(quantity, above, below) for quantity in quantities for above in isotopes for below in isotopes if above != below]
        made = [(quantity, f"{above}/{below}") for quantity, above, below in pairs]
        return made + ([(quantity, f"{above}/({above}+{below})") for quantity, above, below in pairs] if '+' in self.code else [])

    def check(self):
        """Check every series.

        Returns:
            list[Found]: One for each, or one for all numbers with names.
        """
        named = NamedNumbers(self)
        self.found = []
        bars = [mark for mark in self.marks if mark.kind == 'bar']
        for mine in ([mark for mark in bars if not mark.dots], [mark for mark in bars if mark.dots]):
            self.found += self._named(named, mine) if mine else []
        for kind in ('map', 'pie'):
            mine = [mark for mark in self.marks if mark.kind == kind]
            self.found += [named.check(mine)] if mine else []
        self.found += [self._grid(mark) for mark in self.marks if mark.kind == 'grid']
        for kind, look in (('histogram', self._histogram), ('box', self._box), ('points', self._points)):
            mine = [mark for mark in self.marks if mark.kind == kind]
            if not mine:
                continue
            first = [look(mark) for mark in mine]
            if kind == 'points' and len(mine) > 1 and all(found.state == UNKNOWN for found in first):
                together = replace(mine[0], name='', x=np.concatenate([mark.x for mark in mine]), y=np.concatenate([mark.y for mark in mine]))
                mine, first = [together], [look(together)]
            sure = {found.column for found in first if found.state == SAME}
            self.found += [look(mark, sure) if found.state == UNKNOWN and len(sure) == 1 else found for mark, found in zip(mine, first)]
        curves = Curves(self)
        self.found += [found for found in map(curves.check, self.curves) if found.note != " "]
        return self.found

    @staticmethod
    def _named(named, marks):
        """Check numbers with names together, and each series alone when that finds nothing."""
        found = named.check(marks)
        return [found] if found.state != UNKNOWN or len(marks) == 1 else [named.check([mark]) for mark in marks]

    def mask(self, group, isotope=''):
        """The particles of a sample or group, of those that the plot is said to show.

        Args:
            group (str | None): The sample or group; None for all.
            isotope (str): The isotope that is looked at, which can have a condition of its own.
        """
        mine = self.v.group(group)
        for chosen in (self._where, self._each.get(isotope) if isotope in self._each else self._each.get(isotope.lstrip('0123456789'))):
            mine = mine if chosen is None else mine & chosen
        return mine

    def taken(self, column, group):
        """The rows and values of a column in a sample or group."""
        rows, found = self.v.of(column)
        mine = self.mask(group, column[1])[rows]
        return rows[mine], found[mine]

    @staticmethod
    def factor(column, text):
        """What values are multiplied with for the unit of an axis; a formula or a ratio has its own."""
        return 1.0 if is_ratio(column) or column[0] == EXPRESSION else factor_in(text)

    def _pairs_of(self, x_column, y_column, group, logs):
        """Two quantities of the particles that have both."""
        (x_rows, x_own), (y_rows, y_own) = self.taken(x_column, group), self.taken(y_column, group)
        _, mine, other = np.intersect1d(x_rows, y_rows, assume_unique=True, return_indices=True)
        return LOGS[logs[0]](x_own[mine] * self.factor(x_column, self.x_text)), LOGS[logs[1]](y_own[other] * self.factor(y_column, self.y_text))

    def _group_of(self, mark):
        """The sample, run or group of a series, by its name or the title of the plot."""
        return self.v.name_in(mark.name) or self.group

    def groups_of(self, mark):
        """The samples and groups that a series can be, with its own first."""
        own = self._group_of(mark)
        return [own] if own is not None else [None, *self.v.groups, *self.v.samples]

    def options_of(self, text, name='', sure=()):
        """The columns that a text can mean, the most likely ones first.

        Args:
            text (str): Of an axis or a title.
            name (str): Of the series; an isotope in it leaves only its columns.
            sure (Iterable[tuple]): Columns of the other series, whose quantity this one has too.
        """
        isotopes, kinds = self.v.isotopes_in(name), {quantity for quantity, _ in sure}
        options = [column for column in self.columns if not isotopes or column[0] == EXPRESSION or set(isotopes_of(column)) & set(isotopes)]
        options = [column for column in options if column[0] in kinds] if kinds else options
        told, families = self.v.isotopes_in(text), families_in(text)
        ratio = 'ratio' in text.lower() or ('/' in flat(text) and len(told) > 1)
        return sorted(options, key=lambda column: (column[0] != EXPRESSION, is_ratio(column) != ratio, bool(told) and not set(isotopes_of(column)) <= set(told),
                                                   bool(families) and family_of(column) not in families))

    def claimed(self, name, text, options):
        """The one column that a series is said to show, or None when it is not clear.

        Args:
            name (str): Of the series.
            text (str): Of the axis.
            options (list[tuple]): The columns to choose from.
        """
        formulas = [column for column in self._formulas() if column in options]
        if formulas:
            return formulas[0] if len(formulas) == 1 else None
        told = next((found for found in map(self.v.isotopes_in, (name, text, self.title, self.heading)) if found), [])
        families = families_in(text)
        if len(told) == 2 and ('/' in flat(text) or 'ratio' in text.lower()):
            left = [column for column in options if is_ratio(column) and '+' not in column[1] and isotopes_of(column) == self._as_told(told, text)]
        else:
            left = [column for column in options if not is_ratio(column) and (not told or column[1] in told or column[0] in SINGLE)
                    and (not families or family_of(column) in families)]
        for mine in (left, [column for column in left if not column[0].startswith('particle_')]):
            if len(mine) == 1:
                return mine[0]
        return None

    @staticmethod
    def _as_told(told, text):
        """Isotopes in the order of a text such as "Si/Al"."""
        text = flat(text)

        def place(label):
            """Where the isotope or its element is."""
            return min((found for found in (text.find(label), text.find(label.lstrip('0123456789'))) if found >= 0), default=0)
        return sorted(told, key=place)

    def wrong_text(self, column, text, name='', checked=()):
        """What the figure says about a column when that is not what it shows, else an empty text.

        Args:
            column (tuple[str, str]): What it shows.
            text (str): Of the axis.
            name (str): Of the series.
            checked (Iterable[str]): Isotopes that were found by their own names already.
        """
        if column[0] == EXPRESSION:
            return ''
        told, families, shown = self.v.isotopes_in(name) or self.v.isotopes_in(text), families_in(text), isotopes_of(column)
        if is_ratio(column):
            if len(told) == 2 and '/' in flat(text) and set(told) == set(shown) and self._as_told(told, text) != shown[:2]:
                return f"The figure says {'/'.join(self._as_told(told, text))}, but it shows {column[1]}."
            return ''
        if told and shown and not checked and not set(shown) & set(told):
            return f"The figure says {told[0]}, but it shows {shown[0]}."
        if families and family_of(column) not in families and not (families == {'counts'} and family_of(column) == 'share'):
            return f"The figure says \"{flat(text).strip()}\", but it shows the {pretty(column).replace('$^{', '').replace('}$', '')}."
        return ''

    def _selections(self, column, rows):
        """Usual ways to choose particles, as ``(words, which of the rows)``; the formulas go to ``conditions``."""
        if self._where is not None:
            return
        label = column[1] if not is_ratio(column) and column[0] != EXPRESSION else ''
        if label:
            self.conditions.update({f" with only {label}": "n_elements == 1", f" with {label} and other isotopes": "n_elements > 1"})
            yield f" with only {label}", self.v.number[rows] == 1
            yield f" with {label} and other isotopes", self.v.number[rows] > 1
        for other in list(dict.fromkeys(isotope for one in self.columns for isotope in isotopes_of(one) if isotope != label))[:12]:
            there = self.v.with_isotope(other)[rows]
            self.conditions.update({f"{with_isotope(column)} and {other}": f"counts:{other} > 0",
                                    f"{with_isotope(column)} and without {other}": f"counts:{other} == 0"})
            yield f"{with_isotope(column)} and {other}", there
            yield f"{with_isotope(column)} and without {other}", ~there

    def _is_whole(self, group):
        """Whether it is clear which particles a series is about."""
        return group is not None or len(self.marks) == 1 or not any(self.v.name_in(mark.name) for mark in self.marks)

    def _histogram(self, mark, sure=()):
        """Check the bars of one histogram."""
        edges, heights = mark.x, np.nan_to_num(mark.y)
        text = self.y_text if mark.sideways else self.x_text
        options = self.options_of(text, mark.name, sure)
        if 'time' in text.lower() or 't_start' in self.code:
            times = [(START, label) for label in dict.fromkeys(['', *(column[1] for column in options if column[0] not in SINGLE and not is_ratio(column) and column[0] != EXPRESSION)])]
            options = times + options if 'time' in text.lower() else options + times
        if 'cumulative' in self.code or ('stacked' in self.code and 'step' in self.code) or not options:
            return Found(UNKNOWN)
        if not heights.any():
            there = len(self.taken(options[0], self._group_of(mark))[1])
            return Found(UNKNOWN if there else NOTHING)

        def right(column, group, places, scale, log, words=''):
            """The answer for bars that are the same."""
            own = binned(places, edges)
            found = Found(SAME, words, int(own.sum()), column, group, len(places) - int(own.sum()), [('histogram', mark, edges, own * scale, column, group, log)])
            if column[0] == START:
                return per_second(found, self.x_text if mark.sideways else self.y_text, float(edges[1] - edges[0]), scale)
            return self._with_text(found, column, text, mark.name)
        for column in options:
            for group in self.groups_of(mark):
                _, own = self.taken(column, group)
                for log in self.logs if len(own) else ():
                    places = LOGS[log](own * self.factor(column, text))
                    scale = same_bars(places, edges, heights)
                    if scale is not None:
                        return right(column, group, places, scale, log)
        for column in options if len(options) <= MOST_OPTIONS else ():
            group = self.groups_of(mark)[0]
            rows, own = self.taken(column, group)
            for words, chosen in self._selections(column, rows) if len(own) else ():
                for log in self.logs if chosen.any() else ():
                    places = LOGS[log](own[chosen] * self.factor(column, text))
                    scale = same_bars(places, edges, heights)
                    if scale is not None:
                        return right(column, group, places, scale, log, words)
        column = next(iter(sure)) if sure and not self.v.isotopes_in(mark.name) else self.claimed(mark.name, text, options)
        group = self._group_of(mark)
        if column is None or not self._is_whole(group):
            return Found(UNKNOWN)
        _, own = self.taken(column, group)
        if not len(own):
            return Found(UNKNOWN)
        log = log_of(self.logs, text, edges, own * self.factor(column, text))

        def places_of(values):
            """Where values are along the axis."""
            return LOGS[log](values * self.factor(column, text))
        places = places_of(own)
        ours = binned(places, edges)
        draw = [('histogram', mark, edges, ours, column, group, log)]
        other = self._other_sample(lambda each: len(each) and same_bars(places_of(each), edges, heights) is not None, column, group)
        if other is not None:
            return Found(DIFFERENT, f"The figure says {group}, but it shows the particles of {other}.", len(own), column, group, 0, draw)
        if not np.allclose(heights, np.round(heights), atol=1e-6):
            return Found(UNKNOWN)
        return self._other_number(int(round(heights.sum())), int(ours.sum()), len(own), column, group, draw, _cut_of(edges, ours, heights))

    def _with_text(self, found, column, text, name=''):
        """An answer, or that the figure says something else about it."""
        wrong = self.wrong_text(column, text, name)
        if wrong:
            found.state, found.words = DIFFERENT, wrong
        return found

    def _other_sample(self, fits, column, group):
        """The sample whose particles a series has, when it is not the one that the figure names."""
        if group is None:
            return None
        return next((other for other in (self.v.groups if group in self.v.groups else self.v.samples) if other != group and fits(self.taken(column, other)[1])), None)

    def _other_number(self, shown, there, every, column, group, draw, cut=''):
        """The answer when a figure has other particles than the data."""
        where = f"{group}: the" if group is not None and len(self.v.samples) > 1 else "The"
        words = f"{where} figure of the AI has {count(shown)}{with_isotope(column)}, IsotopeTrack finds {there:,}."
        if shown < there:
            words += f" {there - shown:,} {cut or 'are not in it'}. {FILTERED}"
        elif shown == there:
            words = f"{where} figure of the AI has as many particles{with_isotope(column)} as IsotopeTrack finds ({there:,}), but not with the same values."
        return Found(DIFFERENT, words, there, column, group, every - there, draw)

    def _box(self, mark, sure=()):
        """Check the values that a box or violin was made from."""
        shown = np.sort(mark.y)
        text = self.x_text if mark.sideways else self.y_text
        options = self.options_of(text, mark.name, sure)

        def right(column, group, own, log, words=''):
            """The answer for values that are the same."""
            return self._with_text(Found(SAME, words, len(own), column, group, 0, [('box', mark, None, own, column, group, log)]), column, text, mark.name)
        for column in options:
            groups = self.groups_of(mark)
            for group in groups:
                rows, own = self.taken(column, group)
                own = own * self.factor(column, text)
                for log in self.logs:
                    mine = np.sort(LOGS[log](own))
                    if same_values(mine, shown):
                        return right(column, group, mine, log)
                if len(options) > MOST_OPTIONS or group is not groups[0]:
                    continue
                for words, chosen in self._selections(column, rows) if len(own) else ():
                    for log in self.logs if chosen.sum() == len(shown) else ():
                        mine = np.sort(LOGS[log](own[chosen]))
                        if same_values(mine, shown):
                            return right(column, group, mine, log, words)
        column = next(iter(sure)) if sure and not self.v.isotopes_in(mark.name) else self.claimed(mark.name, text, options)
        group = self._group_of(mark)
        if column is None or not self._is_whole(group):
            return Found(UNKNOWN)
        _, own = self.taken(column, group)
        if not len(own):
            return Found(UNKNOWN)
        log = log_of(self.logs, text, shown, own * self.factor(column, text))
        mine = np.sort(LOGS[log](own * self.factor(column, text)))
        draw = [('box', mark, None, mine, column, group, log)]
        other = self._other_sample(lambda each: same_values(np.sort(LOGS[log](each * self.factor(column, text))), shown), column, group)
        if other is not None:
            return Found(DIFFERENT, f"The figure says {group}, but it shows the particles of {other}.", len(mine), column, group, 0, draw)
        cut = f"below {shown[0]:.3g} are not in it" if 0 < len(shown) < len(mine) and same_values(mine[-len(shown):], shown) else ''
        return self._other_number(len(shown), len(mine), len(mine), column, group, draw, cut)

    def _points(self, mark, sure=()):
        """Check the points of one series."""
        if self.ax.name == 'ternary':
            return self._ternary(mark)
        seen = np.isfinite(mark.x) & np.isfinite(mark.y)
        x, y = mark.x[seen], mark.y[seen]
        if len(x) < 3:
            return Found(UNKNOWN)
        formulas = self._formulas()
        if len(formulas) == 2:
            first, second = ([(formula, log) for log in self.logs] for formula in formulas)
        else:
            across = list(dict.fromkeys([*self.columns, (START, ''), (TOTAL, '')]))
            first, second = [self._column_of(x, across, self.x_text)], [self._column_of(y, across, self.y_text)]
        if None in (*first, *second) or first == second:
            return self._over_counts(mark, x, y)
        shown, groups = sorted_pairs(x, y), self.groups_of(mark)
        for x_column, x_log in first:
            for y_column, y_log in second:
                for group in groups:
                    own = self._pairs_of(x_column, y_column, group, (x_log, y_log))
                    if len(own[0]) == len(x) and np.allclose(sorted_pairs(*own), shown, rtol=1e-9, atol=1e-12):
                        found = Found(SAME, '', len(x), y_column if y_column[1] else x_column, group, 0,
                                      [('points', mark, *own, (x_column, y_column), group, (x_log, y_log))])
                        found = self._with_text(found, x_column, self.x_text)
                        return found if found.state == DIFFERENT else self._with_text(found, y_column, self.y_text)
        if self._group_of(mark) is None and len(self.marks) > 1:
            return Found(UNKNOWN)
        (x_column, x_log), (y_column, y_log) = first[0], second[0]
        own = self._pairs_of(x_column, y_column, groups[0], (x_log, y_log))
        draw = [('points', mark, *own, (x_column, y_column), groups[0], (x_log, y_log))]
        known = set(map(tuple, np.round(sorted_pairs(*own), 9)))
        if len(x) < len(own[0]) and all(tuple(pair) in known for pair in np.round(shown, 9)):
            where = f"{groups[0]}: the" if groups[0] is not None and len(self.v.samples) > 1 else "The"
            return Found(DIFFERENT, f"{where} figure of the AI has {len(x):,} of the {count(len(own[0]))}. Those shown are right. {FILTERED}",
                         len(own[0]), y_column, groups[0], 0, draw)
        return Found(UNKNOWN)

    def _over_counts(self, mark, x, y):
        """Points that are no particles, such as counts for each second: checked as a curve."""
        return Curves(self).check(replace(mark, kind='curve', x=x, y=y))

    def _column_of(self, shown, columns, text):
        """The column that holds all the values, and whether their logarithm is shown."""
        told, families = self.v.isotopes_in(text), families_in(text)
        ratio = 'ratio' in text.lower() or ('/' in flat(text) and len(told) > 1)
        ordered = sorted(columns, key=lambda one: (is_ratio(one) != ratio, bool(told) and not set(isotopes_of(one)) <= set(told), bool(families) and family_of(one) not in families))
        look = np.unique(shown[:: max(1, len(shown) // 400)])
        for log in self.logs:
            for column in ordered:
                own = self.v.of(column)[1]
                if len(own) and are_in(look, np.sort(LOGS[log](own * self.factor(column, text)))):
                    return column, log
        return None

    def _ternary(self, mark):
        """Check the points of a plot of three parts."""
        seen = np.isfinite(mark.x) & np.isfinite(mark.y)
        top = mark.y[seen]
        left = (1 - top - np.sqrt(3) * mark.x[seen]) / 2
        shown = np.column_stack((top, left, 1 - top - left))
        if len(shown) < 3:
            return Found(UNKNOWN)
        labels = [next(iter(self.v.isotopes_in(text)), '') for text in _corners(self.ax)]
        isotopes = list(dict.fromkeys(column[1] for column in self.columns if column[0] not in SINGLE and column[0] != EXPRESSION and not is_ratio(column)))[:7]
        triples = [tuple(labels)] if all(labels) and len(set(labels)) == 3 else []
        triples += [(a, b, c) for a in isotopes for b in isotopes for c in isotopes if len({a, b, c}) == 3 and (a, b, c) not in triples]
        for quantity in dict.fromkeys(column[0] for column in self.columns if column[0] not in SINGLE and column[0] != EXPRESSION):
            for triple in triples:
                for group in self.groups_of(mark):
                    for whole in (True, False):
                        own = self._parts((quantity, triple), group, whole)
                        if len(own) == len(shown) and np.allclose(_ordered(own), _ordered(shown), atol=1e-6):
                            found = Found(SAME, f" with {', '.join(triple)}" if whole else f" with any of {', '.join(triple)}", len(own), (quantity, triple[0]), group, 0,
                                          [('ternary', mark, own, own, (quantity, triple), group, '')])
                            if all(labels) and tuple(labels) != triple:
                                found.state, found.words = DIFFERENT, f"The corners are named {', '.join(labels)}, but the points show {', '.join(triple)}."
                            return found
        return Found(UNKNOWN)

    def _parts(self, what, group, whole):
        """The shares of three isotopes in each particle that has all of them, or any."""
        quantity, triple = what
        table = np.zeros((len(self.v), 3))
        for place, label in enumerate(triple):
            rows, own = self.taken((quantity, label), group)
            table[rows, place] = own
        there = (table > 0).all(axis=1) if whole else (table > 0).any(axis=1)
        return table[there] / table[there].sum(axis=1, keepdims=True)

    def _grid(self, mark):
        """Check a histogram of two quantities."""
        across, up = mark.x, mark.low
        for x_column in self.options_of(self.x_text)[:MOST_OPTIONS]:
            for y_column in self.options_of(self.y_text)[:MOST_OPTIONS] if len(self.v.of(x_column)[0]) else ():
                for log in self.logs if x_column != y_column else ():
                    x, y = self._pairs_of(x_column, y_column, self.group, (log, log))
                    if len(x) and np.array_equal(np.histogram2d(x, y, bins=(across, up))[0].T.ravel(), mark.y):
                        inside = int(mark.y.sum())
                        return Found(SAME, '', inside, y_column, self.group, len(x) - inside, [('grid', mark, x, y, (x_column, y_column), self.group, (log, log))])
        return Found(UNKNOWN)


def _cut_of(edges, ours, heights):
    """Words for particles that are missing only on one side, as when a code leaves out small ones."""
    other = np.flatnonzero(np.abs(ours - heights) > 1e-6)
    if not len(other):
        return ''
    first, last = other[0], other[-1]
    if not heights[:last].any() and last < len(ours) - 1:
        return f"below about {edges[last + 1]:.2g} are not in it"
    if not heights[first + 1:].any() and first > 0:
        return f"above about {edges[first]:.2g} are not in it"
    return ''


def _corners(ax):
    """The texts at the corners of a plot of three parts: top, left and right."""
    return [getattr(ax, f'get_{name}label')() for name in ('t', 'l', 'r')]


def _ordered(parts):
    """Rows in an order that does not depend on how they were drawn."""
    rounded = np.round(parts, 5)
    return parts[np.lexsort((rounded[:, 1], rounded[:, 0]))]
