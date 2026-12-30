"""Figures of the app beside those of the AI, as panels of the Figure Builder that draw the particles themselves.

The check of :mod:`results.ai.check` knows what each series of a plot shows: the quantity, the isotope, the sample and the
condition. Here that becomes the settings of a usual panel, so that the user can change the isotopes, the samples or the
bins. Only what the Figure Builder draws with the same numbers is used, see :func:`same_as_checked`; everything else
stays a finished drawing.
"""
from __future__ import annotations

import logging

import numpy as np
from matplotlib.colors import LogNorm, to_hex
from matplotlib.figure import Figure

from results.ai.check_named import COUNTED
from results.ai.check_tools import with_isotope
from results.ai.check_values import (
    EXPRESSION,
    PREFIXES,
    START,
    TOTAL,
    is_ratio,
    isotopes_of,
    named,
)
from results.ai.figures import PALETTE

_itk_log = logging.getLogger("IsotopeTrack.results.ai.live_panels")

CLOSE = 1e-6
"""How far a number of the Figure Builder may be from that of the check, as a share of it."""

BAR_STATISTICS = {'median': 'median', 'mean': 'mean', 'sum': 'sum', 'number': 'detect', 'percent': 'detect_pct', 'per ml': 'detect'}
MAP_STATISTICS = {'median': 'median', 'mean': 'mean', 'geometric mean': 'gmean', 'sum': 'sum', 'number': 'count', 'percent': 'detect'}
PAIR_STATISTICS = {'number': 'count', 'percent': 'joint', 'of row': 'conditional'}
ERROR_BARS = {'': 'none', 'standard deviation': 'sd', 'standard error': 'sem'}
OF_ALL = {'mass_pct': ('mass', 'Element Mass (fg)'), 'mole_pct': ('moles', 'Element Moles (fmol)')}
"""Shares of the whole particle: the quantity, and what ``total`` has to be made of."""

MOST_NUMBERS = 4000
MOST_WITH_NUMBER = 5
"""With more boxes than this the number of particles does not fit under each name."""

HEADING = 0.35
"""Room for a title over several plots, in inches."""


class NoPanel(Exception):
    """The Figure Builder has no panel that shows the same."""


def live_panel(plot, found):
    """The panel for a plot.

    Args:
        plot (results.ai.check_plot.Plot): The plot, after it was checked.
        found (list[Found]): What was found for its series.

    Returns:
        dict | None: ``panel`` with the settings, ``numbers`` with what it has to show, ``rect`` with its place among the
        plots and ``heading`` with the title over all of them; None when it cannot be done.
    """
    pieces = [(one, piece) for one in found for piece in one.draw]
    try:
        if not pieces or plot.more or any(not one.draw and one.note != " " for one in found):
            raise NoPanel("something was not checked")
        return _Reader(plot, pieces).panel()
    except NoPanel as problem:
        _itk_log.debug("A plot stays a drawing: %s", problem)
    except Exception:
        _itk_log.exception("A plot could not be described for the Figure Builder")
    return None


class _Reader:
    """Describes one plot.

    Args:
        plot (results.ai.check_plot.Plot): The plot.
        pieces (list[tuple]): Each answer with a part of what the app draws for it.
    """

    def __init__(self, plot, pieces):
        self.plot, self.v, self.pieces = plot, plot.v, pieces
        self.ax = plot.ax
        self.settings = {}

    def panel(self):
        """The settings and the numbers."""
        kinds = {piece[0] for _, piece in self.pieces}
        lines = [piece for one, piece in self.pieces if piece[0] == 'curve' and one.note.startswith("The line is the fit")]
        if lines and 'points' in kinds:
            self.pieces = [(one, piece) for one, piece in self.pieces if piece[0] != 'curve' or not any(piece is line for line in lines)]
            kinds = {piece[0] for _, piece in self.pieces}
            self.settings['show_fit'] = True
        if len(kinds) != 1:
            raise NoPanel("several kinds in one plot")
        kind = kinds.pop()
        looks = {'histogram': self._histogram, 'box': self._box, 'points': self._points, 'grid': self._points, 'ternary': self._ternary,
                 'curve': self._curves, 'bar': self._bars, 'map': self._map, 'pie': self._pie}
        numbers = looks[kind]()
        if self._told_filter():
            self._add_filter(self._told_filter())
        return {'panel': {'title': self.plot.title or '', **self.settings}, 'numbers': numbers, 'rect': _tile(self.ax), 'heading': self.plot.heading or ''}

    def _told_filter(self):
        """The condition that the AI told and the app used, in the names of the Figure Builder."""
        told = self.plot.told
        if told.each:
            raise NoPanel("a condition for each isotope")
        return self.v.translated(told.where) if told.where else ''

    def _add_filter(self, text):
        before = self.settings.get('filter')
        self.settings['filter'] = f"({before}) and ({text})" if before else text

    def _value(self, column):
        """A column as an expression."""
        quantity, label = column
        if quantity == EXPRESSION:
            return self.v.translated(label)
        if quantity == TOTAL:
            self._of('Element Mass (fg)')
            return 'total'
        if quantity == START:
            return 'time'
        if quantity in OF_ALL and not is_ratio(column):
            prefix, data_type = OF_ALL[quantity]
            self._of(data_type)
            return f"100 * {prefix}:{label} / total"
        if quantity not in PREFIXES or not label:
            raise NoPanel(f"no expression for {column}")
        parts = [self.v.translated(f"{PREFIXES[quantity]}:{one}") for one in isotopes_of(column)]
        if not is_ratio(column):
            return parts[0]
        return f"{parts[0]} / ({parts[0]} + {parts[-1]})" if '+' in label else f"{parts[0]} / {parts[1]}"

    def _of(self, data_type):
        """What ``total`` is made of; it can be only one quantity in a panel."""
        if self.settings.setdefault('data_type', data_type) != data_type:
            raise NoPanel("two totals")

    @staticmethod
    def _only(values, what):
        """The one value that all series share."""
        values = list(dict.fromkeys(values))
        if len(values) != 1:
            raise NoPanel(f"several {what}")
        return values[0]

    def _color(self, color, number):
        """A colour of the figure; white and transparent ones become one of ours."""
        try:
            found = to_hex(color)
        except (TypeError, ValueError):
            found = ''
        return found if found and found != '#ffffff' else PALETTE[number % len(PALETTE)]

    def _when(self, group):
        """The condition for the particles of a sample, a run or a group of samples."""
        if group in self.v.groups:
            return f"sample in [{', '.join(_quoted(name) for name in self.v.groups[group])}]"
        return f"{'sample' if group in self.v.samples else 'replicate'} == {_quoted(group)}"

    def _group(self, groups, colors=()):
        """Split the particles into the samples or groups of the figure."""
        colors = [self._color(color, number) for number, color in enumerate([*colors, *[None] * (len(groups) - len(colors))])]
        if len(groups) != len(set(groups)):
            raise NoPanel("a group twice")
        if list(groups) == [None]:
            self.settings.update(group_by='none', color=colors[0])
        elif None in groups:
            raise NoPanel("all particles beside groups")
        elif all(group in self.v.samples for group in groups):
            self.settings.update(group_by='sample', group_colors=dict(zip(groups, colors)), group_order=list(groups),
                                 hidden_groups=[name for name in self.v.samples if name not in groups])
        else:
            self.settings.update(group_by='rules', show_other=False,
                                 rules=[{'name': group, 'when': self._when(group), 'color': color} for group, color in zip(groups, colors)])

    def _chosen(self):
        """The usual part of the particles that was found, such as those with only one isotope, as a condition."""
        words = self._only([one.words if one.state == 'same' else '' for one, _ in self.pieces], "conditions")
        if words and words in self.plot.conditions:
            self._add_filter(self.plot.conditions[words])
            return words
        if words and words != with_isotope(self.pieces[0][0].column):
            raise NoPanel(f"unknown particles: {words}")
        return ''

    def _values(self, column, group, words):
        """The values of a series, from the particles."""
        rows, own = self.plot.taken(column, group)
        if words:
            own = own[self.v.expression(self.plot.conditions[words], as_mask=True)[rows]]
        return own

    def _along(self, column, log, scale):
        """Whether an axis is logarithmic in the Figure Builder."""
        return bool(log) or scale == 'log'

    def _distribution(self):
        """What histograms, boxes and cumulative curves share."""
        marks, columns, groups, logs = zip(*((piece[1], piece[4], piece[5], piece[6]) for _, piece in self.pieces))
        column, log, words = self._only(columns, "quantities"), self._only(logs, "logarithms"), self._chosen()
        self.settings['value'] = self._value(column)
        if column[0] == START and column[1]:
            self._add_filter(f"counts:{column[1]} > 0")
        self._group(groups, [mark.color for mark in marks])
        return marks, column, log, [_look(self._values(column, group, words)) for group in groups]

    def _histogram(self):
        """Settings for bars of values."""
        marks, column, log, numbers = self._distribution()
        if any(mark.sideways for mark in marks):
            raise NoPanel("a histogram on its side")
        steps = {len(mark.x) - 1 for mark in marks}
        self.settings.update(kind='histogram', bins=int(max(steps)), log_x=self._along(column, log, self.ax.get_xscale()), log_y=self.ax.get_yscale() == 'log',
                             hist_style='filled' if len(marks) == 1 else 'step', **self._height(log))
        if all(mark.fit is not None for mark in marks):
            self.settings['fit_dist'] = 'lognormal'
        if any(one.outside for one, _ in self.pieces) and not log and self.plot.factor(column, self.plot.x_text) == 1.0:
            low, high = min(float(mark.x[0]) for mark in marks), max(float(mark.x[-1]) for mark in marks)
            self.settings.update(x_min=f"{low:.6g}", x_max=f"{high:.6g}")
        return numbers

    def _height(self, log):
        """What the bars of a histogram are high for: particles, a share of them, or a density."""
        found = set()
        for one, piece in self.pieces:
            edges, heights, there = piece[2], np.asarray(piece[3], dtype=float), max(one.particles, 1)
            worth = heights.sum() / there * (there + one.outside)
            if np.allclose(heights, np.round(heights), atol=1e-6) and abs(heights.sum() - there) < 0.5 or one.state != 'same':
                found.add('')
            elif abs(worth - 100) < 1e-3 or abs(worth - 1) < 1e-5:
                found.add('hist_percent')
            elif abs((heights * np.diff(edges)).sum() - 1) < 1e-6 and not log:
                found.add('density')
            else:
                raise NoPanel(f"another height for {piece[5]}")
        height = self._only(found, "heights")
        return {height: True} if height else {}

    def _box(self):
        """Settings for boxes or violins. The Figure Builder has them upright only: those on their side stand from left to right, from the top."""
        self.pieces = sorted(self.pieces, key=lambda one: one[1][1].place * (-1 if one[1][1].sideways else 1))
        marks, column, log, numbers = self._distribution()
        self.settings.update(kind='violin' if marks[0].names else 'box', show_outliers=False, show_n=len(marks) <= MOST_WITH_NUMBER, log_y=self._along(column, log, self.ax.get_xscale() if marks[0].sideways else self.ax.get_yscale()))
        return numbers

    def _points(self):
        """Settings for two quantities of each particle, as points or as a map of their number."""
        grid = self.pieces[0][1][0] == 'grid'
        marks, columns, groups, logs = zip(*((piece[1], piece[4], piece[5], piece[6]) for _, piece in self.pieces))
        (x_column, y_column), (x_log, y_log) = self._only(columns, "quantities"), self._only(logs, "logarithms")
        self.settings.update(kind='density' if grid else 'scatter', x=self._value(x_column), y=self._value(y_column),
                             log_x=self._along(x_column, x_log, self.ax.get_xscale()), log_y=self._along(y_column, y_log, self.ax.get_yscale()))
        self._group(groups, [None if grid else mark.color for mark in marks])
        if grid:
            self.settings['bins'] = int(max(len(marks[0].x), len(marks[0].low)) - 1)
        else:
            self.settings.update(marker_size=12.0, edge_width=0.0)
        numbers = []
        for group in groups:
            (x_rows, x_own), (y_rows, y_own) = self.plot.taken(x_column, group), self.plot.taken(y_column, group)
            _, mine, other = np.intersect1d(x_rows, y_rows, assume_unique=True, return_indices=True)
            numbers.append(_look(x_own[mine], y_own[other]))
        return numbers

    def _ternary(self):
        """Settings for the shares of three isotopes."""
        marks, columns, groups = zip(*((piece[1], piece[4], piece[5]) for _, piece in self.pieces))
        quantity, triple = self._only(columns, "quantities")
        whole = self._only([one.words.startswith(' with any of') for one, _ in self.pieces], "filters")
        self.settings.update(kind='ternary', tern_filter='any' if whole else 'all', marker_size=12.0, edge_width=0.0,
                             **{corner: self._value((quantity, label)) for corner, label in zip('abc', triple)},
                             **{f'{corner}_label': named(label) for corner, label in zip('abc', triple)})
        self._group(groups, [mark.color for mark in marks])
        return [_look(piece[2][:, 0], piece[2][:, 1]) for _, piece in self.pieces]

    def _curves(self):
        """Settings for cumulative curves; other curves stay as they are."""
        if all(piece[4][0] == START and one.particles for one, piece in self.pieces):
            return self._over_time()
        if not all(one.note == "The curves are cumulative." for one, _ in self.pieces):
            raise NoPanel("a curve")
        marks, column, log, numbers = self._distribution()
        if any(mark.y[0] > mark.y[-1] for mark in marks):
            raise NoPanel("a falling curve")
        self.settings.update(kind='ecdf', log_x=self._along(column, log, self.ax.get_xscale()))
        return numbers

    def _over_time(self):
        """Settings for particles counted over time; the Figure Builder shows them per second."""
        marks, column, _, numbers = self._distribution()
        self.settings.pop('filter', None)
        self.settings.update(kind='timeline', time_mode='rate', value=f"counts:{column[1]}" if column[1] else '', bins=max(len(mark.x) for mark in marks))
        return numbers

    def _named(self):
        """What is known of numbers with names: their statistic, and the marks with our numbers."""
        one, piece = self.pieces[0]
        if len(self.pieces) != 1 or one.made is None:
            raise NoPanel("numbers of another kind")
        statistic, over, cells = one.made
        if over:
            raise NoPanel("statistics of the runs")
        own = np.asarray(piece[3], dtype=float)
        return statistic, one.column, cells, piece[1], own[np.isfinite(own)]

    def _items(self, column, cells, statistic):
        """The expression for each cell; numbers of particles do not need a quantity."""
        def one(cell):
            """The expression of a cell."""
            if len(cell.isotopes) > 1 or cell.chosen is not None:
                raise NoPanel("a cell about several isotopes")
            if cell.isotopes and column[0] != EXPRESSION and not is_ratio(column):
                return self._value((column[0], cell.isotopes[0]))
            return self._value(column) if column[1] or column[0] == TOTAL else ''
        found = [one(cell) for cell in cells]
        if '' in found and (any(found) or statistic not in ('number', 'per ml')):
            raise NoPanel("no quantity")
        return found

    def _bars(self):
        """Settings for bars, or points over names."""
        statistic, column, cells, marks, own = self._named()
        combos = [cell.chosen is not None for cell in cells]
        if all(combos):
            return self._combinations(statistic, cells, marks, own)
        items, groups = self._items(column, cells, statistic), [cell.group for cell in cells]
        names, series = list(dict.fromkeys(items)), list(dict.fromkeys(groups))
        if statistic == 'median' and len(names) == 1 and self._quartiles():
            return self._as_boxes(marks, column, cells, series)
        error = self._ends(marks)
        if statistic not in BAR_STATISTICS or len(names) * len(series) != len(cells):
            raise NoPanel(f"bars of {statistic}")
        by_isotope = len(names) > 1 and (len(series) == 1 or groups[0] == groups[1])
        starts = {round(float(place), 6) for mark in marks for place in mark.x}
        names, series = (self._downwards(marks[0], names), series) if by_isotope else (names, self._downwards(marks[0], series))
        colors = [mark.color for mark in marks] if by_isotope and len(marks) == len(series) else [marks[0].color] * len(series) if len(marks) == 1 else []
        self._group(series, colors)
        self.settings.update(kind='bar', value=', '.join(names) or 'n_elements', agg=BAR_STATISTICS[statistic] if names[0] else 'count', error=error,
                             bar_swap=by_isotope, horizontal=marks[0].sideways, per_ml=statistic == 'per ml',
                             stacked=len(marks) > 1 and len(starts) < sum(len(mark.x) for mark in marks) and not marks[0].dots,
                             log_y=(self.ax.get_xscale() if marks[0].sideways else self.ax.get_yscale()) == 'log', show_n=False)
        if statistic in COUNTED:
            self.settings['item_labels'] = {item: named(cell.isotopes[0]) for item, cell in zip(items, cells) if cell.isotopes}
        if marks[0].dots and by_isotope and error == 'none' and statistic in ('median', 'mean'):
            self.settings.update(kind='lollipop', isotopes=self.settings.pop('value'), lolli_stat=statistic, lolli_sort=False, lolli_vertical=not marks[0].sideways)
        return [_numbers(own)]

    def _downwards(self, mark, names):
        """Names in the order of the Figure Builder, whose lying bars begin at the top."""
        from_below = mark.sideways and len(mark.x) > 1 and (mark.x[0] > mark.x[-1]) == self.ax.yaxis_inverted()
        return list(names)[::-1] if from_below else list(names)

    def _quartiles(self):
        """Whether the error bars are quartiles."""
        return self.pieces[0][0].note == "The error bars are right: quartiles."

    def _as_boxes(self, marks, column, cells, groups):
        """Settings for medians with their quartiles: that is what a box shows."""
        label = cells[0].isotopes[0] if cells[0].isotopes and not is_ratio(column) and column[0] != EXPRESSION else column[1]
        self._group(groups)
        self.settings.update(kind='box', value=self._value((column[0], label)), show_outliers=False, show_n=len(groups) <= MOST_WITH_NUMBER,
                             log_y=(self.ax.get_xscale() if marks[0].sideways else self.ax.get_yscale()) == 'log')
        return [_look(self.plot.taken((column[0], label), group)[1]) for group in groups]

    def _ends(self, marks):
        """The kind of error bars."""
        if not any(mark.low is not None for mark in marks):
            return 'none'
        note = self.pieces[0][0].note
        kind = note.removeprefix("The error bars are right: ").rstrip('.')
        if kind not in ERROR_BARS:
            raise NoPanel(f"error bars: {kind}")
        return ERROR_BARS[kind]

    def _combinations(self, statistic, cells, marks, own):
        """Settings for how often isotopes come together."""
        groups = list(dict.fromkeys(cell.group for cell in cells))
        if statistic not in ('number', 'percent') or any('+' not in ''.join(cell.names) and not cell.names[0].strip()[:1].isdigit() for cell in cells):
            raise NoPanel("other groups of particles")
        self._group(groups, [mark.color for mark in marks] if len(marks) == len(groups) else [])
        self.settings.update(kind='combinations', top_n=len(cells) // len(groups), as_percent=statistic == 'percent', horizontal=marks[0].sideways,
                             combo_filter='all' if any('+' not in ''.join(cell.names) for cell in cells) else 'multi')
        if groups != [None] or statistic != 'number' or same_as_checked({'panel': self.settings, 'numbers': [_numbers(own)]}, self.v.table()):
            return [_numbers(own)]
        made = [self.v.combination_in(cell.chosen) for cell in cells]
        if None in made:
            raise NoPanel("particles of several combinations")
        rules = [{'name': ' + '.join(isotopes), 'color': self.settings['color'],
                  'when': ' and '.join([*(f"counts:{isotope} > 0" for isotope in isotopes), f"n_elements == {len(isotopes)}"])} for isotopes in made]
        rules = self._downwards(marks[0], rules)
        self.settings = {'kind': 'bar', 'value': 'n_elements', 'agg': 'count', 'error': 'none', 'horizontal': marks[0].sideways,
                         'group_by': 'rules',
                         'rules': rules, 'show_other': False, 'show_n': False}
        return [_numbers(own)]

    def _map(self):
        """Settings for a grid of numbers: samples and isotopes, or pairs of isotopes."""
        statistic, column, cells, marks, own = self._named()
        mark = marks[0]
        if all(len(cell.isotopes) == 2 for cell in cells):
            return self._pairs(statistic, column, cells, own, mark.names)
        items, groups = self._items(column, cells, statistic), [cell.group for cell in cells]
        names, series = list(dict.fromkeys(items)), list(dict.fromkeys(groups))
        if statistic not in MAP_STATISTICS or not names[0]:
            raise NoPanel(f"a map of {statistic}")
        self._group(series)
        source = next((one for one in (*self.ax.images, *self.ax.collections) if one.get_array() is not None), None)
        self.settings.update(kind='heatmap', heat_rows='groups', heat_value=MAP_STATISTICS[statistic], isotopes=', '.join(names), heat_col_order='list',
                             transpose=groups[0] != groups[-1] and len(mark.names) > 1 and cells[0].group != cells[1].group,
                             annotate=bool(self.ax.texts), colormap=source.get_cmap().name if source is not None else 'viridis',
                             log_color=source is not None and isinstance(source.norm, LogNorm))
        return [_numbers(own)]

    def _pairs(self, statistic, column, cells, own, names):
        """Settings for a map with isotopes on both sides."""
        there = {isotope for cell in cells for isotope in cell.isotopes}
        isotopes = [isotope for isotope in dict.fromkeys(one for name in names for one in self.v.isotopes_in(name)) if isotope in there]
        isotopes += sorted(there - set(isotopes))
        self._group([self._only([cell.group for cell in cells], "groups")])
        if statistic in PAIR_STATISTICS:
            items = [f"counts:{isotope}" for isotope in isotopes]
            self.settings.update(kind='cooccurrence', cooc_mode=PAIR_STATISTICS[statistic])
        elif statistic in ('spearman', 'pearson', 'pearson log'):
            items = [self._value((column[0], isotope)) for isotope in isotopes]
            self.settings.update(kind='corr_matrix', corr_method=statistic.split()[0], log_values=statistic.endswith('log'), zero_handling='both', min_n=3)
        else:
            raise NoPanel(f"pairs: {statistic}")
        self.settings.update(isotopes=', '.join(items), annotate=bool(self.ax.texts))
        both = {(cell.isotopes, cell.names[0] == cell.names[1]) for cell in cells}
        if len(both) != len(isotopes) * (len(isotopes) - 1):
            self.settings['triangle'] = 'lower'
        return [_numbers(own)]

    def _pie(self):
        """Settings for a pie."""
        statistic, column, cells, marks, own = self._named()
        if any(name for name in marks[0].names if name and len(cells) != len(marks[0].names)):
            raise NoPanel("a slice for the rest")
        if all(cell.chosen is not None for cell in cells):
            raise NoPanel("slices of combinations")
        if all(cell.group is not None and not cell.isotopes for cell in cells) and statistic == 'number' and not column[1]:
            self._group([cell.group for cell in cells], marks[0].color)
            self.settings.update(kind='pie', pie_mode='groups')
        else:
            items = self._items(column, cells, statistic)
            self._group([self._only([cell.group for cell in cells], "groups")])
            self.settings.update({'kind': 'pie', 'pie_mode': 'detect', 'isotopes': ', '.join(items)} if statistic == 'number' else
                                 {'kind': 'pie', 'pie_mode': 'values', 'value': ', '.join(items)})
            self.settings['item_colors'] = {item: self._color(color, number) for number, (item, color) in enumerate(zip(items, marks[0].color))}
        return [_numbers(own / own.sum())]


def with_live(drawn, live, table):
    """The panels for the Figure Builder: those that draw the particles where that shows the same, else the finished drawings.

    Args:
        drawn (list[dict]): The finished drawings, one for each plot, or one for the whole figure.
        live (list[dict | None]): From :func:`live_panel`, for the plots.
        table (ParticleTable): The particles of the Figure Builder.

    Returns:
        tuple[list[dict], int, str]: The panels, how many of them draw the particles, and the title over all plots.
    """
    good = [own if own and len(table) and same_as_checked(own, table) else None for own in live]
    count = sum(own is not None for own in good)
    if not count or (len(drawn) != len(live) and count < len(live)):
        return drawn, 0, ''
    stored = drawn[0].get('drawn') or drawn[0]['image']
    heading = next(own['heading'] for own in good if own) if len(live) > 1 else ''
    above = HEADING / stored['size'][1] if heading else 0.0
    tiles = [own and own['rect'] for own in good]
    panels = []
    for number, own in enumerate(good):
        panel = dict(own['panel']) if own else drawn[number]
        if all(tiles) and len(live) > 1:
            left, top, wide, high = tiles[number]
            panel['rect'] = [left, above + top * (1 - above), wide, high * (1 - above)]
        elif len(live) > 1 and len(drawn) == len(live) and 'rect' in drawn[number]:
            panel['rect'] = drawn[number]['rect']
        panels.append(panel)
    if len(live) > 1 and not all('rect' in panel for panel in panels):
        return drawn, 0, ''
    return panels, count, heading if all(tiles) else stored.get('heading') or ''


def _tile(ax):
    """The place of a plot in the grid of its figure, with room for its labels, as left, top, width and height."""
    spec = ax.get_subplotspec()
    if spec is None:
        return None
    grid = spec.get_topmost_subplotspec().get_gridspec()
    if grid is not spec.get_gridspec():
        return None
    rows, columns = (np.asarray(one if one is not None else [1] * count, dtype=float)
                     for one, count in ((grid.get_height_ratios(), grid.nrows), (grid.get_width_ratios(), grid.ncols)))
    down, across = (np.concatenate([[0.0], np.cumsum(one / one.sum())]) for one in (rows, columns))
    left, right, top, bottom = across[spec.colspan.start], across[spec.colspan.stop], down[spec.rowspan.start], down[spec.rowspan.stop]
    return [round(float(value), 4) for value in (left, top, right - left, bottom - top)]


def _quoted(name):
    """A name inside an expression."""
    name = str(name)
    return f"'{name}'" if '"' in name else f'"{name}"'


def _look(*values):
    """What tells one series from another: how many values, and the middle of each quantity."""
    return [len(values[0]), *(float(np.median(one)) if len(one) else 0.0 for one in values)]


def _numbers(values):
    """All numbers of a plot but the empty ones, from small to large."""
    values = np.asarray(values, dtype=float).ravel()
    if len(values) > MOST_NUMBERS:
        raise NoPanel("too many numbers")
    return sorted(float(value) for value in values if np.isfinite(value) and value != 0)


def shown_numbers(panel, table):
    """What the Figure Builder shows with these settings, in the form of the ``numbers`` of :func:`live_panel`.

    Args:
        panel (dict): A complete panel, from :func:`results.figure_builder.core.spec.make_panel`.
        table (ParticleTable): The particles of the Figure Builder.

    Returns:
        list[list[float]]: A list for each series, or one with all numbers.
    """
    from results.figure_builder.core.expressions import evaluate
    from results.figure_builder.core.groups import resolve_groups, value_groups
    from results.figure_builder.core.values import finite_mask, nonzero_mask
    table, kind = table.view(panel.get('data_type')), panel['kind']
    if kind in ('histogram', 'box', 'violin', 'ecdf'):
        return [_look(own) for _, own in value_groups(panel, table)]
    if kind in ('scatter', 'density'):
        x, y = evaluate(panel['x'], table), evaluate(panel['y'], table)
        there = nonzero_mask(panel, x, y) & finite_mask(x, y, log_flags=(panel.get('log_x'), panel.get('log_y')))
        return [_look(x[group.mask & there], y[group.mask & there]) for group in resolve_groups(panel, table)]
    if kind == 'timeline':
        times = evaluate('time', table)
        there = np.isfinite(times) & (evaluate(panel['value'], table) > 0 if panel['value'] else True)
        return [_look(times[group.mask & there]) for group in resolve_groups(panel, table)]
    if kind == 'ternary':
        parts = np.array([np.nan_to_num(evaluate(panel[corner], table)) for corner in 'abc'])
        there = (parts > 0).all(axis=0) if panel['tern_filter'] == 'all' else (parts > 0).any(axis=0)
        parts = parts / np.where(there, parts.sum(axis=0), 1.0)
        return [_look(parts[0][group.mask & there], parts[1][group.mask & there]) for group in resolve_groups(panel, table)]
    return [_numbers(_drawn_numbers(panel, table))]


def _drawn_numbers(panel, table):
    """The numbers of bars, maps and pies, from the panel as it is drawn."""
    from results.figure_builder.core.engine import render
    from results.figure_builder.core.spec import default_spec
    figure = Figure(figsize=(6, 4))
    spec = default_spec()
    spec['panels'] = [{**panel, 'rect': [0.0, 0.0, 1.0, 1.0]}]
    report = render(figure, spec, table)
    kept = next(iter(report.artists.values()), {})
    if panel['kind'] in ('heatmap', 'cooccurrence', 'corr_matrix'):
        grid = np.array(kept['matrix']['values'], dtype=float)
        if panel['kind'] != 'heatmap':
            np.fill_diagonal(grid, np.nan)
        return grid
    if panel['kind'] == 'pie':
        sizes = np.array([wedge[2] for wedge in kept['wedges']], dtype=float)
        return sizes / sizes.sum()
    axes = figure.axes[0]
    if panel['kind'] == 'lollipop':
        return np.concatenate([np.ma.getdata(dots.get_offsets())[:, 1 if panel['lolli_vertical'] else 0] for dots in axes.collections])
    return np.array([part.get_width() if panel['horizontal'] else part.get_height() for bars in axes.containers for part in getattr(bars, 'patches', ())], dtype=float)


def same_as_checked(live, table):
    """Whether the Figure Builder shows the numbers of the check with a panel.

    Args:
        live (dict): From :func:`live_panel`.
        table (ParticleTable): The particles of the Figure Builder.

    Returns:
        bool: False too when it has other samples, or when the panel cannot be drawn. A unit that the user chose, such as
        ag in place of fg, makes no difference.
    """
    from results.figure_builder.core.spec import make_panel
    try:
        ours = sorted(live['numbers'])
        shown = sorted(one for one in shown_numbers(make_panel(**live['panel']), table) if live['panel']['kind'] in WITH_EMPTY or one[0])
    except Exception:
        _itk_log.info("A checked figure cannot be drawn from the particles", exc_info=True)
        return False
    ours = [one for one in ours if live['panel']['kind'] in WITH_EMPTY or one[0]]
    if len(ours) != len(shown) or any(len(one) != len(other) for one, other in zip(ours, shown)):
        return False
    counted = live['panel']['kind'] not in WITH_EMPTY
    if counted and any(one[0] != other[0] for one, other in zip(ours, shown)):
        return False
    places = zip(*(zip(one[counted:], other[counted:]) for one, other in zip(ours, shown))) if counted else [[pair for one, other in zip(ours, shown) for pair in zip(one, other)]]
    return all(_same_but_for_unit(list(pairs)) for pairs in places)


WITH_EMPTY = ('bar', 'lollipop', 'combinations', 'heatmap', 'cooccurrence', 'corr_matrix', 'pie')
"""Kinds whose numbers are compared one by one; the others are told by their number of particles."""


def _same_but_for_unit(pairs):
    """Whether pairs of numbers are the same, or all differ by the same power of ten."""
    if not pairs:
        return True
    ours, shown = np.array(pairs, dtype=float).T
    whole = np.abs(ours).sum()
    if not whole:
        return not np.abs(shown).sum()
    factor = np.abs(shown).sum() / whole
    power = 10.0 ** round(np.log10(factor)) if factor > 0 else 1.0
    return bool(np.allclose(ours * power, shown, rtol=CLOSE, atol=1e-12))
